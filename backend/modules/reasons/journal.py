"""Katalogfassungen, ihre Freigaben und die Begründungen getroffener Entscheidungen. Alle Einträge bleiben erhalten."""
import json

from .templates import fields, outcomes
from ...database.clock import business_day

STATES = {"proposed": "Vorschlag", "released": "Freigegeben", "superseded": "Abgelöst", "rejected": "Abgelehnt", "retired": "Außer Kraft"}
ERASED = "gelöscht"  # Inhalt gelöschter Freitexte, siehe Personenbezugskatalog
# Es gilt die zuletzt freigegebene Fassung, solange sie niemand außer Kraft setzt.
_ROWS = """
    SELECT r.*, s.state AS own_state, s.note, s.recorded_by AS decided_by, s.recorded_at AS decided_at,
           (SELECT MAX(o.id) FROM decision_reason_states o JOIN decision_reasons n ON n.id = o.reason_id
            WHERE n.code = r.code AND o.state = 'released') AS last_release,
           (SELECT MAX(o.id) FROM decision_reason_states o WHERE o.reason_id = r.id AND o.state = 'released') AS own_release
    FROM decision_reasons r LEFT JOIN decision_reason_states s ON s.id = (SELECT MAX(id) FROM decision_reason_states WHERE reason_id = r.id)
"""


def _entry(actor, recorded):
    return {"recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}


def _insert(db, table, values):
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


def _described(row):
    item = dict(row)
    state = item.pop("own_state") or "proposed"
    if state == "released" and item["own_release"] != item["last_release"]:
        state = "superseded"
    kept = ("id", "code", "version", "event_code", "outcome", "title", "text", "provisions", "condition", "origin", "recorded_by", "recorded_at",
            "note", "decided_by", "decided_at")
    return {key: item[key] for key in kept} | {"state": state, "state_label": STATES[state], "outcome_label": outcomes(item["event_code"])[item["outcome"]][0],
                                               "fields": fields(item["text"])}


def add(db, values, actor, recorded, *, origin="proposal", ruleset=None):
    version = db.execute("SELECT COALESCE(MAX(version), 0) + 1 FROM decision_reasons WHERE code = ?", (values["code"],)).fetchone()[0]
    return _insert(db, "decision_reasons", {**values, "version": version, "origin": origin, "ruleset": ruleset, **_entry(actor, recorded)})


def set_state(db, reason_id, state, note, actor, recorded):
    return _insert(db, "decision_reason_states", {"reason_id": reason_id, "state": state, "note": note, **_entry(actor, recorded)})


def listed(db):
    return [_described(row) for row in db.execute(f"{_ROWS} ORDER BY r.event_code, r.outcome, r.code, r.version DESC")]


def find(db, reason_id):
    row = db.execute(f"{_ROWS} WHERE r.id = ?", (reason_id,)).fetchone()
    return row and _described(row)


def versions(db, code):
    return [_described(row) for row in db.execute(f"{_ROWS} WHERE r.code = ? ORDER BY r.version", (code,))]


def released(db, event_codes):
    marks = ", ".join("?" for _ in event_codes)
    return [item for item in map(_described, db.execute(f"{_ROWS} WHERE r.event_code IN ({marks}) ORDER BY r.id", tuple(event_codes)))
            if item["state"] == "released"]


def prepare(db, case, actor, recorded):
    """Hält die Aufbereitung fest, die der entscheidenden Person vorlag."""
    return _insert(db, "case_preparations", {
        "claim_id": case["claim_id"], "policy_id": case["policy_id"], "ruleset": case["ruleset"], "origin": "rules", "fingerprint": case["fingerprint"],
        "facts": _encoded({key: case[key] for key in ("facts", "deadlines", "questions")} | {
            "targets": [{key: target[key] for key in ("key", "label", "facts", "questions")} for target in case["targets"]]}),
        "suggestions": _encoded([dict(entry, target=target["key"]) for target in case["targets"] for entry in target["suggestions"]]),
        **_entry(actor, recorded)})


def _encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def record(db, preparation_id, chosen, link, actor, recorded):
    """``link`` nennt die Entscheidung, zu der diese Begründung gehört."""
    return _insert(db, "case_reasons", {
        "preparation_id": preparation_id, "reason_id": chosen["reason_id"], "event_code": chosen["event_code"], "outcome": chosen["outcome"],
        "suggested": int(chosen["suggested"]), "fields": _encoded(chosen["fields"]), "text": chosen["text"], "missing": chosen["missing"],
        **link, **_entry(actor, recorded)})


def of_claim(db, claim_id):
    """Herkunft der Begründung je Entscheidung über einen Teilschaden."""
    return {row["claim_decision_id"]: {key: row[key] for key in ("code", "version", "title", "suggested")} for row in db.execute("""
        SELECT c.claim_decision_id, c.suggested, r.code, r.version, r.title FROM case_reasons c
        JOIN case_preparations p ON p.id = c.preparation_id LEFT JOIN decision_reasons r ON r.id = c.reason_id
        WHERE p.claim_id = ? AND c.claim_decision_id IS NOT NULL
    """, (claim_id,))}


def usage(db):
    """Je Katalogfassung, wie oft sie gewählt und wie oft sie dabei vorgeschlagen war."""
    return {row["reason_id"]: {"used": row["used"], "suggested": row["suggested"]} for row in db.execute(
        "SELECT reason_id, COUNT(*) AS used, SUM(suggested) AS suggested FROM case_reasons WHERE reason_id IS NOT NULL GROUP BY reason_id")}


def totals(db):
    row = db.execute("SELECT COUNT(*) AS used, COALESCE(SUM(suggested), 0) AS suggested, COALESCE(SUM(reason_id IS NULL), 0) AS free_text FROM case_reasons").fetchone()
    return dict(row)


_GAP_ROWS = """
    SELECT c.id, c.event_code, c.outcome, c.text, c.missing, c.recorded_by, c.recorded_at, p.claim_id, p.policy_id, l.number AS claim_number, w.outcome AS review
    FROM case_reasons c JOIN case_preparations p ON p.id = c.preparation_id LEFT JOIN claims l ON l.id = p.claim_id
    LEFT JOIN case_reason_reviews w ON w.case_reason_id = c.id WHERE c.reason_id IS NULL
"""


def open_gaps(db):
    """Freitexte, zu denen noch niemand entschieden hat, ob der Katalog einen Eintrag braucht. Der älteste zuerst.

    Nach der Löschung des Vertrags fehlt der Text. Solche Einträge kann niemand mehr beurteilen."""
    return [dict(row, outcome_label=outcomes(row["event_code"])[row["outcome"]][0]) for row in db.execute(
        f"{_GAP_ROWS} AND w.id IS NULL AND c.missing <> ? ORDER BY c.id", (ERASED,))]


def gap_states(db):
    return {row["id"]: row["review"] or "open" for row in db.execute(_GAP_ROWS)}


def review_gap(db, case_reason_id, outcome, reason_id, note, actor, recorded):
    return _insert(db, "case_reason_reviews", {"case_reason_id": case_reason_id, "outcome": outcome, "reason_id": reason_id, "note": note, **_entry(actor, recorded)})
