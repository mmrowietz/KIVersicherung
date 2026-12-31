"""Protokoll des Modellzugangs in ``ai.db``: jede Anfrage an ein Sprachmodell, auch die abgelehnte.

Gespeichert werden nur Prüfsumme, Weg, Modell, Aufwand und Ergebnis, nie der Text. Eingaben und Antworten führt die Anwendung mit ihren
eigenen Löschfristen. Die Ablage öffnet weder den Vertragsbestand noch die Rechtsdatenbank.
"""
from .own_files import OwnDatabase, immutable
from .paths import ai_path

TABLES = ("ai_calls", "ai_call_results")
OUTCOMES = {"answered": "Beantwortet", "unusable": "Nicht verwertbar", "unavailable": "Keine Antwort", "not_sent": "Nicht gesendet"}
_V1 = """
CREATE TABLE ai_calls (
    id INTEGER PRIMARY KEY, application TEXT NOT NULL, data_class TEXT NOT NULL CHECK (data_class IN ('public', 'internal', 'customer', 'health')),
    path TEXT NOT NULL, model TEXT NOT NULL, ruleset TEXT NOT NULL, allowed INTEGER NOT NULL CHECK (allowed IN (0, 1)), reason TEXT NOT NULL DEFAULT '',
    input_hash TEXT NOT NULL CHECK (length(input_hash) = 64), recorded_at TEXT NOT NULL, CHECK (allowed = (reason = ''))
);
CREATE INDEX ai_calls_application ON ai_calls(application, id);
CREATE INDEX ai_calls_time ON ai_calls(recorded_at);
CREATE TABLE ai_call_results (
    call_id INTEGER PRIMARY KEY REFERENCES ai_calls(id), outcome TEXT NOT NULL CHECK (outcome IN ('answered', 'unusable', 'unavailable', 'not_sent')),
    served_model TEXT NOT NULL DEFAULT '', prompt_tokens INTEGER NOT NULL DEFAULT 0, completion_tokens INTEGER NOT NULL DEFAULT 0,
    milliseconds INTEGER NOT NULL DEFAULT 0, cost_usd REAL, detail TEXT NOT NULL DEFAULT '', recorded_at TEXT NOT NULL
);
CREATE TRIGGER ai_call_results_allowed BEFORE INSERT ON ai_call_results
WHEN NOT EXISTS (SELECT 1 FROM ai_calls WHERE id = NEW.call_id AND allowed = 1)
BEGIN SELECT RAISE(ABORT, 'Eine abgelehnte Anfrage hat kein Ergebnis.'); END;
""" + immutable(TABLES, "Das Protokoll des Modellzugangs wird nicht geändert.")

_DATABASE = OwnDatabase(ai_path, (_V1,), "Die Datenbank des Modellzugangs")
writing, reading = _DATABASE.writing, _DATABASE.reading


def begin_call(application, data_class, path, model, ruleset, reason, input_hash, now):
    """Hält eine Anfrage fest, bevor sie hinausgeht. ``reason`` nennt den Grund einer Ablehnung."""
    with writing() as db:
        return db.execute("INSERT INTO ai_calls (application, data_class, path, model, ruleset, allowed, reason, input_hash, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                          (application, data_class, path, model, ruleset, not reason, reason, input_hash, now)).lastrowid


def finish_call(call_id, outcome, now, *, served="", usage=(0, 0, 0), cost=None, detail=""):
    """Ergebnis einer gesendeten Anfrage. ``cost`` ist beim eigenen Betrieb unbekannt."""
    with writing() as db:
        db.execute("INSERT INTO ai_call_results (call_id, outcome, served_model, prompt_tokens, completion_tokens, milliseconds, cost_usd, detail, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (call_id, outcome, served, *usage, cost, detail[:500], now))


def calls(limit=100):
    """Neueste Anfragen zuerst. Ohne Ergebnis ist eine erlaubte Anfrage noch offen oder der Prozess brach ab."""
    with reading() as db:
        return [dict(row) for row in db.execute("""SELECT c.*, r.outcome, r.served_model, r.prompt_tokens, r.completion_tokens, r.milliseconds, r.cost_usd, r.detail
            FROM ai_calls c LEFT JOIN ai_call_results r ON r.call_id = c.id ORDER BY c.id DESC LIMIT ?""", (limit,))] if db else []
