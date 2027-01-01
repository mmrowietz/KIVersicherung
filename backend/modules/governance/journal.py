"""Gespeicherte Beschlüsse, Stimmen und Anzeigen. Stand und Besetzung folgen aus den Einträgen und werden nicht gespeichert."""
import hashlib
import json

from .register import APPOINTMENT, APPROVALS, FUNCTIONS, KINDS, STAFFING
from ...database.clock import business_day

STATES = {"open": "Offen", "adopted": "Beschlossen", "rejected": "Abgelehnt"}
OUTCOMES = {"approved": "Zugestimmt", "rejected": "Abgelehnt"}
TERMS = {"planned": "Beginnt noch", "active": "Im Amt", "ended": "Beendet"}


def insert(db, table, values, actor, recorded):
    values = {**values, "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


def digest(kind, title, content, details):
    return hashlib.sha256(json.dumps([kind, title, content, details], ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def resolutions(db):
    """Alle Beschlüsse, neueste zuerst. Zwei Zustimmungen gelten als Beschluss, eine Ablehnung beendet ihn."""
    votes, notices = {}, {}
    for row in db.execute("SELECT * FROM governance_votes ORDER BY id").fetchall():
        votes.setdefault(row["resolution_id"], []).append({key: row[key] for key in ("outcome", "reason", "recorded_by", "recorded_at")})
    for row in db.execute("SELECT * FROM governance_notices").fetchall():
        notices[row["resolution_id"]] = {key: row[key] for key in ("submitted_on", "reference", "recorded_by", "recorded_at")}
    result = []
    for row in db.execute("SELECT * FROM governance_resolutions ORDER BY id DESC").fetchall():
        item, cast = dict(row), votes.get(row["id"], [])
        outcomes = [vote["outcome"] for vote in cast]
        item["state"] = "rejected" if "rejected" in outcomes else "adopted" if outcomes.count("approved") >= APPROVALS else "open"
        item |= {"details": json.loads(row["details"]), "votes": cast, "notice": notices.get(row["id"]), "state_label": STATES[item["state"]],
                 "kind_label": KINDS[row["kind"]][0], "provisions": KINDS[row["kind"]][1],
                 "decided_at": cast[-1]["recorded_at"] if item["state"] != "open" else None}
        result.append(item)
    return result


def find(db, resolution_id):
    return next((item for item in resolutions(db) if item["id"] == resolution_id), None)


def _begins(item):
    """Ein Beschluss wirkt nie vor dem Tag, an dem die zweite Stimme fiel."""
    return max(item["details"]["starts_on"], business_day(item["decided_at"]))


def terms(items, today):
    """Besetzungen je Funktion, neueste zuerst. Die nächste Besetzung oder eine Abberufung beendet die vorige."""
    result = {code: [] for code in FUNCTIONS}
    adopted = sorted((item for item in items if item["state"] == "adopted" and item["kind"] in STAFFING), key=lambda item: (_begins(item), item["decided_at"], item["id"]))
    for item in adopted:
        entries, begins = result[item["details"]["function"]], _begins(item)
        if entries and entries[-1]["ends_on"] is None:
            entries[-1]["ends_on"] = begins
        if item["kind"] == APPOINTMENT:
            entries.append({"resolution_id": item["id"], "person": item["details"]["person"], "deputy": item["details"]["deputy"],
                            "starts_on": begins, "ends_on": None})
    for entries in result.values():
        for entry in entries:
            entry["state"] = "planned" if entry["starts_on"] > today else "ended" if entry["ends_on"] and entry["ends_on"] <= today else "active"
            entry["state_label"] = TERMS[entry["state"]]
        entries.reverse()
    return result


def holder(db, function, today):
    """Person im Amt oder ``None``."""
    return next((entry["person"] for entry in terms(resolutions(db), today)[function] if entry["state"] == "active"), None)


def unreported(items):
    """Beschlossene Wechsel, deren Anzeige an die Behörde noch nicht eingetragen ist."""
    return [item for item in items if item["state"] == "adopted" and item["kind"] in STAFFING and not item["notice"]]
