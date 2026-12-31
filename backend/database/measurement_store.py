"""Messungen von Modellen je Anwendung und ihre Freigabe in ``ai.db``. Alles wird nur ergänzt."""
import json

from ..modules.ai.measurement import STATES
from ..modules.billing.payments import text_input
from . import ai_releases
from .ai_store import reading, writing

_ANSWER = ("case_id", "expected", "careful", "unchecked", "result", "attempts", "invented", "prompt_tokens", "completion_tokens", "milliseconds")


def begin(application, path, model, basis, planned, max_cost, actor, now):
    """Beginnt eine Messung oder setzt die offene auf derselben Grundlage fort. So verschwindet kein schlechter Verlauf durch einen Neustart.

    Liefert die Kennung des Starts.
    """
    key = (application, path, model)
    with writing() as db:
        number = ai_releases.unfinished(db, key, basis) or db.execute(
            "INSERT INTO ai_measurements (application, path, model, ruleset, cases, rules, planned, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (*key, *basis.values, planned, now)).lastrowid
        return db.execute("INSERT INTO ai_measurement_starts (measurement_id, max_cost_usd, actor, recorded_at) VALUES (?, ?, ?, ?)", (number, max_cost, actor, now)).lastrowid


def details(start):
    """Messung zu einem Start mit seiner Kostengrenze und allen bisher gespeicherten Antworten."""
    with reading() as db:
        row = db.execute("SELECT m.*, s.max_cost_usd FROM ai_measurement_starts s JOIN ai_measurements m ON m.id = s.measurement_id WHERE s.id = ?", (start,)).fetchone() if db else None
        if row is None:
            raise LookupError("Messung nicht gefunden.")
        return dict(row) | {"answers": [dict(item) for item in db.execute("SELECT * FROM ai_measurement_answers WHERE measurement_id = ? ORDER BY rowid", (row["id"],))]}


def add_answer(number, answer, now):
    with writing() as db:
        db.execute(f"INSERT INTO ai_measurement_answers (measurement_id, {', '.join(_ANSWER)}, recorded_at) VALUES ({', '.join('?' * (len(_ANSWER) + 2))})",
                   (number, *(answer[name] for name in _ANSWER), now))


def finish(start, outcome, now, *, figures=None, detail=""):
    with writing() as db:
        db.execute("INSERT INTO ai_measurement_results (start_id, measurement_id, outcome, figures, detail, recorded_at) SELECT id, measurement_id, ?, ?, ?, ? FROM ai_measurement_starts WHERE id = ?",
                   (outcome, json.dumps(figures or {}, ensure_ascii=False), detail[:500], now, start))


def _measurement(row):
    return {name: row[name] for name in ("id", "start", "path", "model", "ruleset", "cases", "rules", "planned", "recorded_at", "answered")} | {
        "result": row["outcome"] or "running", "detail": row["detail"] or "", "figures": json.loads(row["figures"] or "{}")}


# Ohne Ergebnis zum letzten Start läuft die Messung, oder ihr Prozess wurde beendet.
_MEASUREMENTS = """SELECT m.*, s.id AS start, r.outcome, r.figures, r.detail, (SELECT COUNT(*) FROM ai_measurement_answers a WHERE a.measurement_id = m.id) AS answered
    FROM ai_measurements m JOIN ai_measurement_starts s ON s.id = (SELECT MAX(x.id) FROM ai_measurement_starts x WHERE x.measurement_id = m.id)
    LEFT JOIN ai_measurement_results r ON r.start_id = s.id WHERE m.application = ?"""


def measurements(application, basis):
    """Alle Messungen auf der heutigen Grundlage, neueste zuerst."""
    with reading() as db:
        return [_measurement(row) for row in db.execute(f"{_MEASUREMENTS} AND m.ruleset = ? AND m.cases = ? AND m.rules = ? ORDER BY m.id DESC", (application, *basis.values))] if db else []


def former(application, basis):
    """Zahl der Messungen auf einer früheren Grundlage."""
    with reading() as db:
        return db.execute("SELECT COUNT(*) FROM ai_measurements WHERE application = ? AND NOT (ruleset = ? AND cases = ? AND rules = ?)", (application, *basis.values)).fetchone()[0] if db else 0


def obstacle(application, path, model, basis):
    with reading() as db:
        return ai_releases.obstacle(db, (application, path, model), basis)


def releases(application, basis):
    """Zustand der Freigabe je (Weg, Modell), das gemessen oder freigegeben wurde."""
    with reading() as db:
        if db is None:
            return {}
        keys = db.execute("SELECT DISTINCT path, model FROM ai_measurements WHERE application = ?", (application,)).fetchall()
        return {tuple(key): {"id": found, "label": STATES[found]} for key in keys for found, _ in (ai_releases.state(db, (application, *key), basis),)}


def release_history(limit=50):
    with reading() as db:
        return [dict(row) for row in db.execute("SELECT * FROM ai_releases ORDER BY id DESC LIMIT ?", (limit,))] if db else []


def release(application, path, model, basis, number, reason, actor, now):
    """Gibt ein Modell für eine Anwendung frei. ``number`` ist die Messung, die der Person vorlag."""
    reason, key = text_input(reason, "Eine Begründung", required=True), (application, path, model)
    with writing() as db:
        last = ai_releases.measured(db, key, basis)
        if last is None or last["outcome"] != "passed":
            raise ValueError("Freigeben lässt sich nur ein Modell, dessen neueste Messung auf der heutigen Grundlage bestanden ist.")
        if ai_releases.unfinished(db, key, basis):
            raise ValueError("Eine weitere Messung dieses Modells ist noch nicht abgeschlossen. Erst ihr Ergebnis abwarten.")
        if last["id"] != number:
            raise ValueError("Inzwischen liegt eine neuere Messung vor. Bitte die Seite neu laden und erneut entscheiden.")
        if ai_releases.state(db, key, basis)[0] == "released":
            raise ValueError("Das Modell ist schon freigegeben.")
        _decide(db, key, "released", number, reason, actor, now)


def revoke(application, path, model, basis, reason, actor, now):
    reason, key = text_input(reason, "Eine Begründung", required=True), (application, path, model)
    with writing() as db:
        if ai_releases.state(db, key, basis)[0] != "released":
            raise ValueError("Das Modell ist nicht freigegeben.")
        _decide(db, key, "revoked", ai_releases.decision(db, key)["measurement_id"], reason, actor, now)


def _decide(db, key, outcome, number, reason, actor, now):
    db.execute("INSERT INTO ai_releases (application, path, model, outcome, measurement_id, reason, actor, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (*key, outcome, number, reason, actor, now))


def compared(application, basis, external):
    """Messungen für die Rangliste, neueste zuerst. ``external``: Kennungen der Wege externer Anbieter."""
    with reading() as db:
        entries = []
        for item in measurements(application, basis) if db else ():
            if item["result"] in ("passed", "failed"):
                answers = {row["case_id"]: row["result"] == row["expected"] for row in db.execute("SELECT case_id, result, expected FROM ai_measurement_answers WHERE measurement_id = ?", (item["id"],))}
                entries.append({"model": item["model"], "kind": "reference" if item["path"] in external else "candidate", "recorded_at": item["recorded_at"], "passed": item["result"] == "passed", "answers": answers}
                               | {name: item["figures"].get(name) for name in ("cases", "correct", "careful", "invented", "milliseconds", "cost_usd")})
        return entries
