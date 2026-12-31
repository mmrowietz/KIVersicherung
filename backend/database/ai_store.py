"""Schalter, Monatsbudget und Protokoll des Modellzugangs in ``ai.db``: jede Anfrage an ein Sprachmodell, auch die abgelehnte.

Gespeichert werden nur Prüfsumme, Weg, Modell, Aufwand und Ergebnis, nie der Text. Eingaben und Antworten führt die Anwendung mit ihren
eigenen Löschfristen. Die Ablage öffnet weder den Vertragsbestand noch die Rechtsdatenbank.
"""
from ..modules.ai import rules
from ..modules.billing.payments import text_input
from ..modules.ai.register import SWITCHES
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

_V2 = """
CREATE TABLE ai_switches (
    id INTEGER PRIMARY KEY, switch TEXT NOT NULL CHECK (switch IN ('external', 'own')), enabled INTEGER NOT NULL CHECK (enabled IN (0, 1)),
    reason TEXT NOT NULL CHECK (trim(reason) <> ''), actor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX ai_switches_switch ON ai_switches(switch, id);
CREATE TABLE ai_budgets (
    id INTEGER PRIMARY KEY, month_limit_usd REAL NOT NULL CHECK (month_limit_usd >= 0), reason TEXT NOT NULL CHECK (trim(reason) <> ''),
    actor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE TABLE ai_reservations (call_id INTEGER PRIMARY KEY REFERENCES ai_calls(id), amount_usd REAL NOT NULL CHECK (amount_usd > 0));
CREATE TRIGGER ai_reservations_allowed BEFORE INSERT ON ai_reservations
WHEN NOT EXISTS (SELECT 1 FROM ai_calls WHERE id = NEW.call_id AND allowed = 1)
BEGIN SELECT RAISE(ABORT, 'Eine abgelehnte Anfrage braucht kein Budget.'); END;
""" + immutable(("ai_switches", "ai_budgets", "ai_reservations"), "Schalter, Budget und Vormerkungen werden nur ergänzt.")

_DATABASE = OwnDatabase(ai_path, (_V1, _V2), "Die Datenbank des Modellzugangs")
writing, reading = _DATABASE.writing, _DATABASE.reading


def _enabled(db, switch):
    row = db.execute("SELECT enabled FROM ai_switches WHERE switch = ? ORDER BY id DESC LIMIT 1", (switch,)).fetchone()
    return bool(row and row[0])


def _limit(db):
    row = db.execute("SELECT month_limit_usd FROM ai_budgets ORDER BY id DESC LIMIT 1").fetchone()
    return row[0] if row else rules.MONTHLY_LIMIT


def _spent(db, now):
    """Kosten des Monats. Ohne Ergebnis zählt der vorgemerkte Betrag, auch wenn der Prozess abbrach."""
    return db.execute("""SELECT COALESCE(SUM(COALESCE(r.cost_usd, v.amount_usd)), 0) FROM ai_calls c LEFT JOIN ai_reservations v ON v.call_id = c.id
        LEFT JOIN ai_call_results r ON r.call_id = c.id WHERE c.allowed = 1 AND c.recorded_at >= ?""", (now[:7],)).fetchone()[0]


def enabled(switch):
    """Ob der Schalter an ist. Ohne Eintrag ist er aus."""
    with reading() as db:
        return db is not None and _enabled(db, switch)


def set_switch(switch, value, reason, actor, now):
    if switch not in SWITCHES or not isinstance(value, bool):
        raise ValueError("Bitte einen bekannten Schalter und an oder aus angeben.")
    reason = text_input(reason, "Eine Begründung", required=True)
    with writing() as db:
        if _enabled(db, switch) == value:
            raise ValueError(f"„{SWITCHES[switch].name}“ ist schon {'an' if value else 'aus'}.")
        db.execute("INSERT INTO ai_switches (switch, enabled, reason, actor, recorded_at) VALUES (?, ?, ?, ?, ?)", (switch, value, reason, actor, now))


def set_limit(value, reason, actor, now):
    value, reason = rules.check_limit(value), text_input(reason, "Eine Begründung", required=True)
    with writing() as db:
        if _limit(db) == value:
            raise ValueError("Diese Monatsgrenze gilt schon.")
        db.execute("INSERT INTO ai_budgets (month_limit_usd, reason, actor, recorded_at) VALUES (?, ?, ?, ?)", (value, reason, actor, now))


def settings(now):
    """Schalter und Budget mit ihrem Verlauf, neueste Änderung zuerst."""
    with reading() as db:
        history = lambda table: [dict(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY id DESC LIMIT 20")] if db else []
        return {"switches": {code: db is not None and _enabled(db, code) for code in SWITCHES}, "switch_changes": history("ai_switches"),
                "limit": _limit(db) if db else rules.MONTHLY_LIMIT, "spent": round(_spent(db, now), 4) if db else 0.0, "limit_changes": history("ai_budgets")}


def begin_call(application, data_class, path, model, ruleset, reason, input_hash, now, *, switch="", worst=0.0):
    """Hält eine Anfrage fest, bevor sie hinausgeht. Liefert Nummer und Grund einer Ablehnung.

    ``reason`` ist der Grund der Zugangsregel. Fehlt er, prüft dieselbe Transaktion Schalter und Monatsbudget und merkt ``worst`` vor, den
    ungünstigsten Betrag. So können gleichzeitige Anfragen das Budget nicht gemeinsam überschreiten.
    """
    with writing() as db:
        reason = reason or rules.switched_off(switch, _enabled(db, switch)) or (rules.over_budget(_limit(db), _spent(db, now), worst) if worst else "")
        call = db.execute("INSERT INTO ai_calls (application, data_class, path, model, ruleset, allowed, reason, input_hash, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                          (application, data_class, path, model, ruleset, not reason, reason, input_hash, now)).lastrowid
        if worst and not reason:
            db.execute("INSERT INTO ai_reservations VALUES (?, ?)", (call, worst))
        return call, reason


def finish_call(call_id, outcome, now, *, served="", usage=(0, 0, 0), cost=None, detail=""):
    """Ergebnis einer erlaubten Anfrage. ``cost`` ersetzt den vorgemerkten Betrag und ist beim eigenen Betrieb unbekannt."""
    with writing() as db:
        db.execute("INSERT INTO ai_call_results (call_id, outcome, served_model, prompt_tokens, completion_tokens, milliseconds, cost_usd, detail, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (call_id, outcome, served, *usage, cost, detail[:500], now))


def calls(limit=100):
    """Neueste Anfragen zuerst. Ohne Ergebnis ist eine erlaubte Anfrage noch offen oder der Prozess brach ab."""
    with reading() as db:
        return [dict(row) for row in db.execute("""SELECT c.*, r.outcome, r.served_model, r.prompt_tokens, r.completion_tokens, r.milliseconds, r.cost_usd, r.detail
            FROM ai_calls c LEFT JOIN ai_call_results r ON r.call_id = c.id ORDER BY c.id DESC LIMIT ?""", (limit,))] if db else []
