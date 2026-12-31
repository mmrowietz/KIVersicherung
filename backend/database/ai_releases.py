"""Tabellen für Messungen und Freigaben in ``ai.db`` und der Zustand einer Freigabe innerhalb einer Transaktion."""
from ..modules.ai import measurement
from .own_files import immutable

SCHEMA = """
CREATE TABLE ai_measurements (
    id INTEGER PRIMARY KEY, application TEXT NOT NULL, path TEXT NOT NULL, model TEXT NOT NULL, ruleset TEXT NOT NULL, cases TEXT NOT NULL, rules TEXT NOT NULL,
    planned INTEGER NOT NULL CHECK (planned > 0), recorded_at TEXT NOT NULL
);
CREATE INDEX ai_measurements_model ON ai_measurements(application, path, model, id);
CREATE TABLE ai_measurement_starts (
    id INTEGER PRIMARY KEY, measurement_id INTEGER NOT NULL REFERENCES ai_measurements(id), max_cost_usd REAL NOT NULL CHECK (max_cost_usd >= 0),
    actor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX ai_measurement_starts_measurement ON ai_measurement_starts(measurement_id, id);
CREATE TABLE ai_measurement_answers (
    measurement_id INTEGER NOT NULL REFERENCES ai_measurements(id), case_id TEXT NOT NULL, expected TEXT NOT NULL, careful INTEGER NOT NULL CHECK (careful IN (0, 1)),
    unchecked INTEGER NOT NULL CHECK (unchecked IN (0, 1)), result TEXT, attempts INTEGER NOT NULL, invented INTEGER NOT NULL CHECK (invented >= 0),
    prompt_tokens INTEGER NOT NULL, completion_tokens INTEGER NOT NULL, milliseconds INTEGER NOT NULL, recorded_at TEXT NOT NULL, PRIMARY KEY (measurement_id, case_id)
);
CREATE TABLE ai_measurement_results (
    start_id INTEGER PRIMARY KEY REFERENCES ai_measurement_starts(id), measurement_id INTEGER NOT NULL REFERENCES ai_measurements(id),
    outcome TEXT NOT NULL CHECK (outcome IN ('passed', 'failed', 'interrupted')), figures TEXT NOT NULL CHECK (json_valid(figures)), detail TEXT NOT NULL DEFAULT '', recorded_at TEXT NOT NULL
);
CREATE INDEX ai_measurement_results_measurement ON ai_measurement_results(measurement_id, start_id);
CREATE UNIQUE INDEX ai_measurement_results_final ON ai_measurement_results(measurement_id) WHERE outcome <> 'interrupted';
CREATE TABLE ai_releases (
    id INTEGER PRIMARY KEY, application TEXT NOT NULL, path TEXT NOT NULL, model TEXT NOT NULL, outcome TEXT NOT NULL CHECK (outcome IN ('released', 'revoked')),
    measurement_id INTEGER NOT NULL REFERENCES ai_measurements(id), reason TEXT NOT NULL CHECK (trim(reason) <> ''), actor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX ai_releases_model ON ai_releases(application, path, model, id);
CREATE TRIGGER ai_releases_measured BEFORE INSERT ON ai_releases
WHEN NOT EXISTS (SELECT 1 FROM ai_measurements m JOIN ai_measurement_results r ON r.measurement_id = m.id WHERE m.id = NEW.measurement_id AND r.outcome = 'passed'
                 AND m.application = NEW.application AND m.path = NEW.path AND m.model = NEW.model)
BEGIN SELECT RAISE(ABORT, 'Eine Freigabe braucht eine bestandene Messung desselben Modells.'); END;
""" + immutable(("ai_measurements", "ai_measurement_starts", "ai_measurement_answers", "ai_measurement_results", "ai_releases"), "Messungen und Freigaben werden nur ergänzt.")

_KEY = "m.application = ? AND m.path = ? AND m.model = ?"
_BASIS = "m.ruleset = ? AND m.cases = ? AND m.rules = ?"


def decision(db, key):
    """Neueste Entscheidung zu (Anwendung, Weg, Modell) mit der Grundlage ihrer Messung."""
    return db.execute(f"SELECT e.*, m.ruleset, m.cases, m.rules FROM ai_releases e JOIN ai_measurements m ON m.id = e.measurement_id WHERE {_KEY} ORDER BY e.id DESC LIMIT 1", key).fetchone()


def measured(db, key, basis):
    """Neueste abgeschlossene Messung auf dieser Grundlage."""
    return db.execute(f"SELECT m.id, r.outcome FROM ai_measurements m JOIN ai_measurement_results r ON r.measurement_id = m.id WHERE {_KEY} AND {_BASIS} AND r.outcome <> 'interrupted' "
                      "ORDER BY m.id DESC LIMIT 1", (*key, *basis.values)).fetchone()


def unfinished(db, key, basis):
    """Kennung einer Messung auf dieser Grundlage, die noch kein Ergebnis hat, sonst ``None``."""
    row = db.execute(f"SELECT m.id FROM ai_measurements m WHERE {_KEY} AND {_BASIS} AND NOT EXISTS (SELECT 1 FROM ai_measurement_results r WHERE r.measurement_id = m.id "
                     "AND r.outcome <> 'interrupted') ORDER BY m.id DESC LIMIT 1", (*key, *basis.values)).fetchone()
    return row and row["id"]


def state(db, key, basis):
    """Zustand der Freigabe und Ergebnis der neuesten Messung auf der heutigen Grundlage."""
    found, last = decision(db, key), measured(db, key, basis)
    failed = found is not None and db.execute(f"SELECT 1 FROM ai_measurements m JOIN ai_measurement_results r ON r.measurement_id = m.id WHERE {_KEY} AND {_BASIS} AND r.outcome = 'failed' "
                                              "AND m.id > ? LIMIT 1", (*key, *basis.values, found["measurement_id"])).fetchone() is not None
    return measurement.release_state(found, basis, failed), last and last["outcome"]


def obstacle(db, key, basis):
    """Grund, aus dem das Modell nicht für die Anwendung arbeiten darf, sonst leer."""
    if basis is None:
        return measurement.NO_CASES
    return measurement.unreleased(*(state(db, key, basis) if db else ("none", None)))
