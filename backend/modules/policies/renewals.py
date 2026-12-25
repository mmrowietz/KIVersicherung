"""Vereinbartes Vertragsende und Entscheidungen über Verlängerungen."""
from . import change_reviews, holders

_END = "json_extract(v.snapshot, '$.effective_until')"
_RENEWED = "SELECT MAX(renewed_until) FROM policy_changes WHERE kind = 'renewal' AND policy_id = v.policy_id"
_ISSUE = "v.change_key = 'issue'"
# Abfrage je Vertrag, die Stelle für seine Kennung füllt der Aufrufer.
AGREED_END = f"SELECT COALESCE(({_RENEWED}), {_END}) FROM policy_versions v WHERE {_ISSUE} AND v.policy_id = {{}}"


def agreed_end(db, policy_id):
    """Zuletzt vereinbartes Ende, ausschließlich. ``None`` bei unbefristeten Verträgen. Kündigungen zählen nicht."""
    row = db.execute(AGREED_END.format("?"), (policy_id,)).fetchone()
    return row and row[0]


def cover_end(db, policy_id):
    """Erster Tag ohne Versicherungsschutz, ``None`` bei unbefristeter Laufzeit."""
    end, active = None, True
    for row in db.execute("""
        SELECT i.business_valid_from, i.business_valid_to, json_extract(v.snapshot, '$.status') AS status
        FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
        WHERE i.policy_id = ? AND i.technical_valid_to IS NULL ORDER BY i.business_valid_from
    """, (policy_id,)):
        if row["status"] == "active":
            end, active = row["business_valid_to"], True
        elif active:
            end, active = row["business_valid_from"], False
    return end


def _agreed_rules(db, policy_id):
    return db.execute(f"""SELECT json_extract(v.snapshot, '$.renewal_ruleset') FROM policy_versions v
                          WHERE {_ISSUE} AND v.policy_id = ?""", (policy_id,)).fetchone()[0]


def _rejected(db, policy_id, end):
    """Die Ablehnung gilt für den Kunden, für den geprüft wurde."""
    return any(holders.same(db, row[0], holders.holder_at(db, policy_id, end)) for row in db.execute(
        f"SELECT customer_id FROM {change_reviews.RENEWAL.rows} WHERE policy_id = ? AND effective_at = ? AND outcome = 'rejected'",
        (policy_id, end)).fetchall())


def renews(db, policy_id):
    """Verlängert sich der Vertrag zum vereinbarten Ende, wenn ihn niemand kündigt?"""
    end = agreed_end(db, policy_id)
    return bool(end and _agreed_rules(db, policy_id)) and not _rejected(db, policy_id, end)


def term_starts(db, policy_id):
    """Beginn jeder vereinbarten Laufzeit nach der ersten. Dort beginnt auch das Versicherungsjahr neu."""
    starts = [row[0] for row in db.execute(
        "SELECT effective_at FROM policy_changes WHERE policy_id = ? AND kind = 'renewal' ORDER BY 1", (policy_id,))]
    return starts + ([agreed_end(db, policy_id)] if renews(db, policy_id) else [])


def due(db, horizon, policy_id=None):
    """Verträge, die bis zum Ende laufen und deren Ende spätestens am ``horizon`` liegt."""
    return [row[0] for row in db.execute(f"""
        SELECT t.policy_id FROM (
            SELECT v.policy_id, COALESCE(({_RENEWED}), {_END}) AS term_end FROM policy_versions v
            WHERE {_ISSUE} AND json_extract(v.snapshot, '$.renewal_ruleset') IS NOT NULL AND (? IS NULL OR v.policy_id = ?)
        ) t WHERE t.term_end <= ? AND EXISTS (
            SELECT 1 FROM policy_time_intervals i JOIN policy_versions s ON s.id = i.version_id
            WHERE i.policy_id = t.policy_id AND i.technical_valid_to IS NULL AND i.business_valid_to = t.term_end
              AND json_extract(s.snapshot, '$.status') = 'active' AND json_extract(s.snapshot, '$.erased') IS NULL
        ) AND NOT EXISTS (
            SELECT 1 FROM policy_time_intervals i
            WHERE i.policy_id = t.policy_id AND i.technical_valid_to IS NULL AND i.business_valid_from >= t.term_end
        ) ORDER BY t.policy_id
    """, (policy_id, policy_id, horizon)).fetchall() if not _rejected(db, row[0], agreed_end(db, row[0]))]


def record(db, policy_id, customer_id, outcome, end, decision, recorded, change_id=None, renewed_until=None):
    change_reviews.record(
        db, "contract_renewal", outcome, decision["reason"], decision["ruleset"], recorded, end, policy_id=policy_id,
        customer_id=customer_id, change_id=change_id, acceptance_ruleset=decision["acceptance_ruleset"],
        details=decision["details"], renewed_until=renewed_until)
