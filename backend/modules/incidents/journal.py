"""Gespeicherte Vorfälle und ihre Einträge. Der Stand folgt aus den Einträgen und wird nicht gespeichert."""
import json

from . import rules
from ...database.clock import business_day

STATES = {"reported": "Nicht eingestuft", "assessed": "In Arbeit", "closed": "Abgeschlossen"}
RULE = "Anmelderegel"  # Erfasser eines Vorfalls, den die Regel erkannt hat


def insert(db, table, values, actor, recorded):
    values = {**values, "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


def _rows(db, table, incident_id):
    return [dict(row) for row in db.execute(f"SELECT * FROM {table} WHERE incident_id = ? ORDER BY rowid", (incident_id,))]


def _complete(db, row):
    item, key = dict(row), row["id"]
    item["assessments"] = [entry | {"criteria": json.loads(entry["criteria"]), "major": bool(entry["major"]), "proposed": bool(entry["proposed"])}
                           for entry in _rows(db, "incident_assessments", key)]
    item["measures"], item["submissions"], item["reminders"] = (_rows(db, table, key) for table in ("incident_measures", "incident_submissions", "incident_reminders"))
    item["notices"] = [entry | {"content": json.loads(entry["content"])} for entry in _rows(db, "incident_notices", key)]
    item["recipients"] = db.execute("SELECT COUNT(*) FROM incident_recipients WHERE incident_id = ?", (key,)).fetchone()[0]
    item["closure"] = next(iter(_rows(db, "incident_closures", key)), None)
    item["state"] = "closed" if item["closure"] else "assessed" if item["assessments"] else "reported"
    item["state_label"] = STATES[item["state"]]
    return item


def find(db, incident_id):
    row = db.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
    return row and _complete(db, row)


def open_ones(db):
    return [_complete(db, row) for row in db.execute(
        "SELECT * FROM incidents i WHERE NOT EXISTS (SELECT 1 FROM incident_closures c WHERE c.incident_id = i.id) ORDER BY known_at, id").fetchall()]


def closed_ones(db, limit):
    return [_complete(db, row) for row in db.execute(
        "SELECT i.* FROM incidents i JOIN incident_closures c ON c.incident_id = i.id ORDER BY c.recorded_at DESC, i.id LIMIT ?", (limit,)).fetchall()]


def letters_done(item):
    """Ob die Unterrichtung der Kunden erledigt ist. Eine Ausnahme zählt nur, solange sie nach der letzten Einstufung zulässig ist."""
    return any(entry["waiver"] is None or rules.waiver_allowed(item["assessments"][-1]) for entry in item["notices"])


def duties(item):
    return [] if item["state"] == "closed" else rules.duties(item["known_at"], item["assessments"], item["submissions"], letters_done(item))
