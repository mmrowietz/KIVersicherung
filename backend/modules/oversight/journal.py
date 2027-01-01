"""Protokoll der Aufsicht: Zuständige, Schalter und Freigaben. Alle Einträge bleiben erhalten, der letzte gilt."""
from .register import PROCESSES
from ..data_protection import gate
from ...database.clock import business_day

STATES = {"running": "Läuft", "paused": "Angehalten", "unreleased": "Regel nicht freigegeben", "unassessed": "Folgenabschätzung fehlt"}


def entry(actor, recorded):
    return {"recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}


def insert(db, table, values):
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


def _last(db, table, code):
    row = db.execute(f"SELECT * FROM {table} WHERE process = ? ORDER BY id DESC LIMIT 1", (code,)).fetchone()
    return dict(row) if row else None


def last_switch(db, code):
    return _last(db, "automation_switches", code)


def last_owner(db, code):
    return _last(db, "automation_owners", code)


def last_release(db, code):
    return _last(db, "automation_releases", code)


def released(db, code, ruleset):
    return db.execute("SELECT 1 FROM automation_releases WHERE process = ? AND ruleset = ?", (code, ruleset)).fetchone() is not None


def standing(db, code, ruleset):
    """Ob der Ablauf mit dieser Regelversion arbeiten darf. Innerhalb einer Schreibtransaktion gelesen gilt die Antwort bis zu ihrem Ende."""
    if code not in PROCESSES:
        raise ValueError(f"Der Ablauf {code} steht nicht im Verzeichnis.")
    switch = last_switch(db, code)
    if switch and switch["state"] == "paused":
        return "paused"
    if gate.blocked(db, code, PROCESSES[code].decides):
        return "unassessed"
    return "running" if released(db, code, ruleset) else "unreleased"


def may_run(db, code, ruleset):
    return standing(db, code, ruleset) == "running"


def adopt(db, rulesets, recorded):
    """Übernimmt beim Einrichten die mitgelieferten Regeln, außer solchen, die erst mitrechnen. Spätere Regelversionen brauchen eine Freigabe durch eine Person."""
    for code, ruleset in rulesets.items():
        if last_release(db, code) is None and not PROCESSES[code].trial:
            insert(db, "automation_releases", {"process": code, "ruleset": ruleset, "origin": "initial",
                                               "test": "Regel war beim Einrichten der Aufsicht schon enthalten.", "impact": None, **entry("system", recorded)})
