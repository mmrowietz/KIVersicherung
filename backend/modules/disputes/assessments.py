"""Bewertungen und Entscheidungen über Einsprüche. Eine neue Bewertung ersetzt keine frühere, alle bleiben lesbar."""
from . import checkpoints
from .journal import OUTCOMES, RULES, _insert
from ...database.clock import business_day

PROSPECTS = {"good": "Gut", "open": "Offen", "poor": "Gering"}  # Aussichten des Kunden vor einer anderen Stelle


def record(db, item, points, values, actor, recorded):
    """``points`` enthält je Prüfpunkt Kennung, Ergebnis, Beleg und Fundstellen."""
    entry = {"recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    assessment_id = _insert(db, "dispute_assessments", {
        "dispute_id": item["id"], "statement_id": item["statement_id"], "checklist": checkpoints.VERSION, "point_count": len(points), **values, **entry})
    for point in points:
        _insert(db, "dispute_assessment_points", {"assessment_id": assessment_id, **point, **entry})
    return assessment_id


def of_dispute(db, dispute_id):
    """Alle Bewertungen eines Falls, die neueste zuerst."""
    result = []
    for row in db.execute("SELECT * FROM dispute_assessments WHERE dispute_id = ? ORDER BY id DESC", (dispute_id,)).fetchall():
        points = [dict(point) for point in db.execute(
            "SELECT code, label, result, evidence, sources FROM dispute_assessment_points WHERE assessment_id = ? ORDER BY id", (row["id"],))]
        result.append({**{key: row[key] for key in ("id", "statement_id", "checklist", "summary", "prospects", "amount", "recommendation",
                                                    "recorded_by", "recorded_at")},
                       "prospects_label": PROSPECTS[row["prospects"]], "recommendation_label": OUTCOMES[row["recommendation"]],
                       "points": [dict(point, result_label=checkpoints.RESULTS[point["result"]]) for point in points]})
    return result


def problem(item, assessment, outcome, actor):
    """Grund, aus dem auf dieser Bewertung keine Entscheidung mit diesem Ergebnis möglich ist, sonst ``None``."""
    if assessment is None or assessment["recorded_by"] != actor:
        return "Bitte bewerten Sie den Fall zuerst selbst."
    if assessment["statement_id"] != item["statement_id"]:
        return "Seit der Bewertung hat der Kunde neue Angaben gemacht. Bitte bewerten Sie den Fall erneut."
    if assessment["checklist"] != checkpoints.VERSION:
        return "Die Prüfpunkte haben sich geändert. Bitte bewerten Sie den Fall erneut."
    if any(point["result"] == "open" for point in assessment["points"]):
        return "Alle Prüfpunkte müssen geklärt sein. Fehlt ein nötiger Nachweis des Versicherers, ist der Punkt nicht erfüllt."
    if outcome == "rejected" and any(point["result"] == "not_met" for point in assessment["points"]):
        return "Ist ein Prüfpunkt nicht erfüllt, lässt sich der Einspruch nicht zurückweisen."
    return None


def decide(db, item, assessment, values, actor, recorded):
    return _insert(db, "dispute_decisions", {
        "dispute_id": item["id"], "assessment_id": assessment["id"], **values, "ruleset": RULES.version, "recorded_by": actor,
        "recorded_at": recorded, "effective_at": business_day(recorded)})


def decision_of(db, dispute_id):
    row = db.execute("SELECT * FROM dispute_decisions WHERE dispute_id = ?", (dispute_id,)).fetchone()
    return dict(row, outcome_label=OUTCOMES[row["outcome"]]) if row else None


def earlier_deciders(db, kind, decision_id):
    """Wer schon einmal über einen Einspruch gegen diese Entscheidung entschieden hat."""
    return {name for (name,) in db.execute("""
        SELECT r.recorded_by FROM dispute_decisions r JOIN disputes d ON d.id = r.dispute_id WHERE d.decision_kind = ? AND d.decision_id = ?
    """, (kind, decision_id))}
