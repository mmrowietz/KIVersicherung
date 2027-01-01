"""Protokoll der Läufe, in denen eine KI Post liest: Eingabe und Ergebnis je Lauf. Einträge kommen nur hinzu."""
import json

from ...database.clock import business_day

OUTCOMES = {"completed": "Vollständig", "rejected_output": "Keine verwertbare Antwort", "failed": "Gescheitert"}
_RUN = """SELECT r.*, e.outcome, e.model, e.milliseconds, e.detail, e.recorded_at AS finished_at
          FROM reading_runs r LEFT JOIN reading_results e ON e.run_id = r.id"""


def insert(db, table, values, actor, recorded):
    values = {**values, "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", tuple(values.values())).lastrowid


def content(run):
    """Gespeicherte Eingabe, ``None`` nach einem Löschlauf."""
    try:
        return json.loads(run["input"])
    except ValueError:
        return None


def runs(db, column, subject):
    """Läufe zu einem Anliegen (``conversation_id``) oder Schreiben (``letter_id``), der neueste zuerst."""
    return [dict(row) for row in db.execute(f"{_RUN} WHERE r.{column} = ? ORDER BY r.id DESC", (subject,))]


def find(db, run_id):
    return dict(db.execute(f"{_RUN} WHERE r.id = ?", (run_id,)).fetchone())


def waiting(db, application):
    """Läufe ohne Ergebnis, der älteste zuerst."""
    return [dict(row) for row in db.execute(f"{_RUN} WHERE e.run_id IS NULL AND r.application = ? ORDER BY r.id", (application,))]


def add_run(db, application, subject, ruleset, data, checksum, actor, recorded):
    """``subject``: Spalten, die sagen, wozu der Lauf gehört."""
    return insert(db, "reading_runs", {"application": application, **subject, "ruleset": ruleset, "input": json.dumps(data, ensure_ascii=False), "input_sha256": checksum, "invented": 1},
                  actor, recorded)


def add_result(db, run_id, outcome, model, milliseconds, detail, actor, recorded):
    insert(db, "reading_results", {"run_id": run_id, "outcome": outcome, "model": model, "milliseconds": milliseconds, "detail": detail or None}, actor, recorded)


def require_new(found, checksum, ruleset, model, limit):
    """Dieselbe Eingabe liest dasselbe Modell mit denselben Regeln nur einmal."""
    same = [run for run in found if (run["input_sha256"], run["ruleset"]) == (checksum, ruleset)]
    if any(run["outcome"] is None for run in same):
        raise ValueError("Die KI liest diesen Text schon.")
    same = [run for run in same if run["model"] == model]
    if any(run["outcome"] == "completed" for run in same):
        raise ValueError("Dieses Modell hat den Text schon gelesen.")
    if len(same) >= limit:
        raise ValueError(f"Nach {limit} Läufen ohne Ergebnis bitte selbst prüfen.")
