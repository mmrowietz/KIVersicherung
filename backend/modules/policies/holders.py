"""Versicherungsnehmer eines Vertrags im Zeitverlauf.

Der erste Kunde steht an der Police, jeder Wechsel im Änderungsjournal des Vertrags. Wer zu welchem Datum
Versicherungsnehmer ist, folgt daraus über den ``customer_id`` des jeweils geltenden Vertragsstands.
"""
from ..customers import identity
from ...database.clock import day_start

HOLDER = "COALESCE(json_extract(v.snapshot, '$.customer_id'), p.customer_id)"


def held_by(members):
    """Bedingung und Werte für Vertragsstände (``p`` Police, ``v`` Version) dieser Kunden."""
    marks = ", ".join("?" for _ in members)
    return (f"((p.customer_id IN ({marks}) OR p.id IN (SELECT policy_id FROM policy_changes WHERE customer_id IN ({marks})))"
            f" AND {HOLDER} IN ({marks}))", (*members, *members, *members))


def ever_held(db, members):
    """Verträge, denen einer dieser Kunden je zugeordnet wurde, auch für die Zukunft geplant."""
    marks = ", ".join("?" for _ in members)
    return [row[0] for row in db.execute(f"""
        SELECT id FROM issued_policies WHERE customer_id IN ({marks})
        UNION SELECT policy_id FROM policy_changes WHERE customer_id IN ({marks}) ORDER BY 1
    """, (*members, *members))]


def _append(spans, customer_id, start):
    if spans and spans[-1]["customer_id"] == customer_id:
        return
    if spans:
        spans[-1]["to"] = start
    spans.append({"customer_id": customer_id, "from": start, "to": None})


def tenures(db, policy_id):
    """Zeiträume je Versicherungsnehmer nach heutigem Kenntnisstand, Ende ausschließlich.

    Der letzte bleibt offen, auch wenn der Vertrag endet: Er ist weiterhin der Ansprechpartner.
    """
    spans = []
    for row in db.execute(f"""
        SELECT i.business_valid_from, {HOLDER} AS customer_id FROM policy_time_intervals i
        JOIN policy_versions v ON v.id = i.version_id JOIN issued_policies p ON p.id = i.policy_id
        WHERE i.policy_id = ? AND i.technical_valid_to IS NULL ORDER BY i.business_valid_from
    """, (policy_id,)):
        _append(spans, row["customer_id"], row["business_valid_from"])
    if not spans:
        raise ValueError("Police nicht gefunden.")
    return spans


def tenure_at(spans, day):
    """Zeitraum zum Datum. Vor Vertragsbeginn gilt der erste."""
    return next((span for span in reversed(spans) if span["from"] <= day), spans[0])


def holder_at(db, policy_id, day):
    return tenure_at(tenures(db, policy_id), day)["customer_id"]


def current(db, day):
    """Alle Verträge mit ihrem Versicherungsnehmer zum Datum. Nur Verträge mit Wechsel brauchen den Zeitverlauf."""
    changed = {row[0] for row in db.execute("SELECT DISTINCT policy_id FROM policy_changes WHERE kind = 'holder'")}
    return [(row["id"], holder_at(db, row["id"], day) if row["id"] in changed else row["customer_id"])
            for row in db.execute("SELECT id, customer_id FROM issued_policies ORDER BY id").fetchall()]


def recorded_spans(db, policy_id, start, end=None):
    """Erfasste Zuordnungen, auch wenn eine Kündigung einen Wechsel vorläufig unwirksam macht."""
    first = db.execute("SELECT customer_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]
    points = {start: first}
    for row in _transfers(db, policy_id):
        if not row["withdrawn_at"]:
            points[row["effective_at"]] = row["customer_id"]
    spans = []
    for day in sorted(points):
        if end is None or day < end or not spans:
            _append(spans, points[day], day)
    spans[-1]["to"] = end
    return spans


def _transfers(db, policy_id):
    return db.execute("""
        SELECT c.id, c.customer_id, c.recorded_at, c.effective_at, w.recorded_at AS withdrawn_at FROM policy_changes c
        LEFT JOIN policy_change_withdrawals w ON w.change_id = c.id
        WHERE c.policy_id = ? AND c.kind = 'holder' ORDER BY c.effective_at, c.recorded_at, c.rowid
    """, (policy_id,)).fetchall()


def change_owners(db, policy_id):
    """Kunde je Vertragsänderung: der bei ihrer Erfassung für ihr Wirksamkeitsdatum vorgesehene."""
    first = db.execute("SELECT customer_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]
    transfers = _transfers(db, policy_id)
    return {row["id"]: next((t["customer_id"] for t in reversed(transfers)
                             if t["effective_at"] <= row["effective_at"] and t["recorded_at"] <= row["recorded_at"]
                             and not (t["withdrawn_at"] and t["withdrawn_at"] <= row["recorded_at"])), first)
            for row in db.execute("SELECT id, recorded_at, effective_at FROM policy_changes WHERE policy_id = ?", (policy_id,))}


def owners_when_recorded(db, policy_id):
    """Wer bei der Erfassung eines Eintrags als Versicherungsnehmer galt, als Zeitpunkte statt Tage.

    Eine rückwirkend erfasste Übertragung ändert nicht, wen ein früher erfasster Eintrag betraf. Dasselbe gilt für
    Einträge während einer später zurückgenommenen Übertragung.
    """
    first = db.execute("SELECT customer_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]
    transfers = _transfers(db, policy_id)
    starts = {t["id"]: max(t["recorded_at"], day_start(t["effective_at"])) for t in transfers}
    spans = []
    for moment in sorted({"", *starts.values(), *(t["withdrawn_at"] for t in transfers if t["withdrawn_at"])}):
        _append(spans, next((t["customer_id"] for t in reversed(transfers) if starts[t["id"]] <= moment
                             and not (t["withdrawn_at"] and t["withdrawn_at"] <= moment)), first), moment)
    return spans


def same(db, first, second):
    """Derselbe Kunde, auch nach einer Zusammenführung?"""
    return first == second or identity.canonical(db, first) == identity.canonical(db, second)


def visible_tenures(db, policy_id, customer_id, today):
    """Bereits begonnene Zeiträume des Kunden. Der erste zählt schon vor Versicherungsbeginn."""
    spans = tenures(db, policy_id)
    return [span for n, span in enumerate(spans)
            if (n == 0 or span["from"] <= today) and same(db, span["customer_id"], customer_id)]


def parties(db, policy_id, today):
    """Heutiger Versicherungsnehmer zuerst, danach alle weiteren mit eigenen Rechnungen oder Zahlungen."""
    ids = [holder_at(db, policy_id, today)] + [row[0] for row in db.execute("""
        SELECT customer_id FROM (SELECT customer_id, recorded_at FROM invoices WHERE policy_id = ?
            UNION ALL SELECT customer_id, recorded_at FROM payments WHERE policy_id = ?)
        GROUP BY customer_id ORDER BY MIN(recorded_at)
    """, (policy_id, policy_id))]
    return list(dict.fromkeys(identity.canonical(db, customer_id) for customer_id in ids))
