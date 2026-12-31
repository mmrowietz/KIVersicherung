"""Gespeicherte Fassungen und Entscheidungen. Der Stand folgt aus den Einträgen und wird nicht gespeichert."""
import json

from ....database.clock import business_day

STATES = {"draft": "Entwurf", "approved": "Freigegeben", "returned": "Zurückgegeben", "superseded": "Abgelöst"}
OUTCOMES = ("approved", "returned")


def insert(db, table, values, actor, recorded):
    values = {**values, "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


def _states(versions):
    """Je Quartal gilt die letzte freigegebene Fassung. Jede andere, auf die eine neuere folgt, ist abgelöst."""
    latest, approved = {}, {}
    for item in versions:
        latest[item["quarter"]] = item["id"]
        if item["outcome"] == "approved":
            approved[item["quarter"]] = item["id"]
    for item in versions:
        current = item["id"] in (latest[item["quarter"]], approved.get(item["quarter"]))
        item["state"] = (item["outcome"] or "draft") if current else "superseded"
        item["state_label"], item["latest"] = STATES[item["state"]], item["id"] == latest[item["quarter"]]
    return versions


def listed(db):
    """Alle Fassungen ohne Inhalt, neueste Quartale zuerst."""
    rows = _states([dict(row) for row in db.execute("""
        SELECT r.id, r.quarter, r.version, r.known_at, r.ruleset, r.content_sha256, r.recorded_by, r.recorded_at,
               d.outcome, d.reason, d.recorded_by AS decided_by, d.recorded_at AS decided_at
        FROM supervisory_reports r LEFT JOIN supervisory_report_decisions d ON d.report_id = r.id ORDER BY r.quarter, r.version""")])
    return sorted(rows, key=lambda item: (item["quarter"], item["version"]), reverse=True)


def content(db, report_id):
    return json.loads(db.execute("SELECT content FROM supervisory_reports WHERE id = ?", (report_id,)).fetchone()[0])


def of_quarter(db, code):
    """Maßgebliche Fassung eines Quartals mit Inhalt: die freigegebene, sonst die neueste. ``None`` ohne Bericht."""
    versions = [item for item in listed(db) if item["quarter"] == code]
    found = next((item for item in versions if item["state"] == "approved"), versions[0] if versions else None)
    return found and found | {"content": content(db, found["id"])}


def waiting(db):
    """Neueste Fassungen, bei denen eine Person am Zug ist."""
    return [item for item in listed(db) if item["latest"] and item["state"] in ("draft", "returned")]
