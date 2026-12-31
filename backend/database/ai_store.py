"""Schalter, Monatsbudget, Freigaben der Wege, Zuordnungen und Protokoll des Modellzugangs in ``ai.db``: jede Anfrage an ein Sprachmodell, auch die abgelehnte.

Gespeichert werden nur Prüfsumme, Weg, Modell, Aufwand und Ergebnis, nie der Text. Eingaben und Antworten führt die Anwendung mit ihren
eigenen Löschfristen. Die Ablage öffnet weder den Vertragsbestand noch die Rechtsdatenbank.
"""
from ..modules.ai import rules
from ..modules.billing.payments import text_input
from ..modules.ai.register import APPLICATIONS, PATHS, SWITCHES
from . import ai_releases
from .clock import business_day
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

_V3 = """
CREATE TABLE ai_path_reviews (
    id INTEGER PRIMARY KEY, path TEXT NOT NULL, data_class TEXT NOT NULL CHECK (data_class IN ('internal', 'customer')),
    outcome TEXT NOT NULL CHECK (outcome IN ('released', 'revoked')), region TEXT NOT NULL, contract TEXT NOT NULL DEFAULT '', retention TEXT NOT NULL DEFAULT '',
    no_training INTEGER NOT NULL DEFAULT 0 CHECK (no_training IN (0, 1)), valid_until TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL CHECK (trim(reason) <> ''),
    actor TEXT NOT NULL, recorded_at TEXT NOT NULL,
    CHECK (outcome = 'revoked' OR (trim(contract) <> '' AND trim(retention) <> '' AND no_training = 1 AND valid_until <> ''))
);
CREATE INDEX ai_path_reviews_path ON ai_path_reviews(path, data_class, id);
CREATE TABLE ai_assignments (
    id INTEGER PRIMARY KEY, application TEXT NOT NULL, path TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL CHECK (trim(reason) <> ''),
    actor TEXT NOT NULL, recorded_at TEXT NOT NULL, CHECK ((path = '') = (model = ''))
);
CREATE INDEX ai_assignments_application ON ai_assignments(application, id);
""" + immutable(("ai_path_reviews", "ai_assignments"), "Freigaben und Zuordnungen werden nur ergänzt.")

_DATABASE = OwnDatabase(ai_path, (_V1, _V2, _V3, ai_releases.SCHEMA), "Die Datenbank des Modellzugangs")
writing, reading = _DATABASE.writing, _DATABASE.reading


def _enabled(db, switch):
    row = db.execute("SELECT enabled FROM ai_switches WHERE switch = ? ORDER BY id DESC LIMIT 1", (switch,)).fetchone()
    return bool(row and row[0])


def _limit(db):
    row = db.execute("SELECT month_limit_usd FROM ai_budgets ORDER BY id DESC LIMIT 1").fetchone()
    return row[0] if row else rules.MONTHLY_LIMIT


def _costs(db, now):
    """Anfragen und Kosten des Monats je Anwendung und Weg. Vorgemerkte Beträge zählen wie in ``_spent``."""
    return [dict(row) for row in db.execute("""SELECT c.application, c.path, COUNT(*) AS calls, SUM(COALESCE(r.cost_usd, v.amount_usd)) AS cost_usd
        FROM ai_calls c LEFT JOIN ai_reservations v ON v.call_id = c.id LEFT JOIN ai_call_results r ON r.call_id = c.id
        WHERE c.allowed = 1 AND c.recorded_at >= ? GROUP BY c.application, c.path ORDER BY cost_usd DESC, calls DESC, c.application, c.path""", (now[:7],))]


def _spent(db, now):
    """Kosten des Monats. Ohne Ergebnis zählt der vorgemerkte Betrag, auch wenn der Prozess abbrach."""
    return db.execute("""SELECT COALESCE(SUM(COALESCE(r.cost_usd, v.amount_usd)), 0) FROM ai_calls c LEFT JOIN ai_reservations v ON v.call_id = c.id
        LEFT JOIN ai_call_results r ON r.call_id = c.id WHERE c.allowed = 1 AND c.recorded_at >= ?""", (now[:7],)).fetchone()[0]


def _review(db, path, data_class):
    return db.execute("SELECT * FROM ai_path_reviews WHERE path = ? AND data_class = ? ORDER BY id DESC LIMIT 1", (path, data_class)).fetchone() if db else None


def _assigned(db, application):
    """Weg und Modell der Anwendung, sonst ``None``."""
    row = db.execute("SELECT path, model FROM ai_assignments WHERE application = ? ORDER BY id DESC LIMIT 1", (application,)).fetchone() if db else None
    return (row["path"], row["model"]) if row and row["path"] else None


def _obstacle(db, application, data_class, path, model, now, *, switch, release, assigned, basis=None):
    """Grund, aus dem Schalter, Freigabe des Weges, Zuordnung oder Freigabe des Modells die Anfrage sperren, sonst leer.

    ``basis`` ist die heutige Grundlage der Messungen. Sie zählt wie die Zuordnung nur für Anwendungen, die arbeiten.
    """
    return (rules.switched_off(switch, db is not None and _enabled(db, switch))
            or (rules.unreleased(rules.path_state(_review(db, path, data_class), PATHS[path].region, business_day(now))) if release else "")
            or (rules.unassigned(_assigned(db, application), (path, model)) or ai_releases.obstacle(db, (application, path, model), basis) if assigned else ""))


def obstacle(application, data_class, path, model, now, **demands):
    with reading() as db:
        return _obstacle(db, application, data_class, path, model, now, **demands)


def path_reviews(data_class, now):
    """Zustand und neueste Prüfung je Weg, der für die Datenklasse eine Freigabe braucht."""
    with reading() as db:
        found = {path.id: _review(db, path.id, data_class) for path in PATHS.values() if (data_class, path.place) in rules.RELEASABLE}
    return {path: {"state": rules.path_state(row, PATHS[path].region, business_day(now)), "review": dict(row) if row else None} for path, row in found.items()}


def path_history(limit=50):
    with reading() as db:
        return [dict(row) for row in db.execute("SELECT * FROM ai_path_reviews ORDER BY id DESC LIMIT ?", (limit,))] if db else []


def _releasable(path, data_class):
    if path not in PATHS:
        raise LookupError("Dieser Weg ist nicht bekannt.")
    if (data_class, PATHS[path].place) not in rules.RELEASABLE:
        raise ValueError("Für diese Datenklasse lässt sich der Weg nicht freigeben.")


def release_path(path, data_class, *, contract, retention, no_training, valid_until, reason, actor, now):
    """Gibt einen Weg befristet frei. Eine neue Prüfung ersetzt die vorige."""
    _releasable(path, data_class)
    if no_training is not True:
        raise ValueError("Ein Zugang, der mit unseren Daten trainiert, kann nicht freigegeben werden.")
    contract, retention = text_input(contract, "Der Vertrag", required=True), text_input(retention, "Die Aufbewahrung", required=True)
    reason, valid_until = text_input(reason, "Eine Begründung", required=True), rules.check_validity(valid_until, business_day(now))
    with writing() as db:
        db.execute("INSERT INTO ai_path_reviews (path, data_class, outcome, region, contract, retention, no_training, valid_until, reason, actor, recorded_at) "
                   "VALUES (?, ?, 'released', ?, ?, ?, 1, ?, ?, ?, ?)", (path, data_class, PATHS[path].region, contract, retention, valid_until, reason, actor, now))


def revoke_path(path, data_class, *, reason, actor, now):
    _releasable(path, data_class)
    reason = text_input(reason, "Eine Begründung", required=True)
    with writing() as db:
        if rules.path_state(_review(db, path, data_class), PATHS[path].region, business_day(now)) != "released":
            raise ValueError("Der Weg ist nicht freigegeben.")
        db.execute("INSERT INTO ai_path_reviews (path, data_class, outcome, region, reason, actor, recorded_at) VALUES (?, ?, 'revoked', ?, ?, ?, ?)",
                   (path, data_class, PATHS[path].region, reason, actor, now))


def assignments():
    """Zugeordneter Weg und Modell je Anwendung, die arbeitet."""
    with reading() as db:
        return {item.id: _assigned(db, item.id) for item in APPLICATIONS.values() if not item.measuring}


def assign(application, path, model, reason, actor, now):
    """Ordnet ein Modell zu, ohne Weg und Modell endet die Zuordnung. Ob das Modell wählbar ist, prüft vorher ``model_choices``."""
    if application not in APPLICATIONS or APPLICATIONS[application].measuring:
        raise LookupError("Dieser Anwendung wird kein Modell zugeordnet.")
    reason = text_input(reason, "Eine Begründung", required=True)
    with writing() as db:
        if _assigned(db, application) == ((path, model) if path else None):
            raise ValueError("Diese Zuordnung gilt schon.")
        db.execute("INSERT INTO ai_assignments (application, path, model, reason, actor, recorded_at) VALUES (?, ?, ?, ?, ?, ?)", (application, path, model, reason, actor, now))


def failures(applications, since):
    """Anfragen der Anwendungen seit ``since``, die ohne Antwort blieben."""
    with reading() as db:
        return db.execute(f"""SELECT COUNT(*) FROM ai_calls c JOIN ai_call_results r ON r.call_id = c.id WHERE r.outcome = 'unavailable' AND c.recorded_at >= ?
            AND c.application IN ({', '.join('?' * len(applications))})""", (since, *applications)).fetchone()[0] if db else 0


def budget_hold(application, path, model, now):
    """Grund, wenn das Monatsbudget die letzte Anfrage dieses Modells sperrte und seither weder Monat noch Grenze gewechselt haben. Sonst leer.

    So wartet ein Auftrag, statt bei jedem Durchgang erneut zu scheitern.
    """
    with reading() as db:
        last = db.execute("SELECT * FROM ai_calls WHERE application = ? ORDER BY id DESC LIMIT 1", (application,)).fetchone() if db else None
        if not last or (last["path"], last["model"]) != (path, model) or not last["reason"].startswith(rules.OVER_BUDGET) or last["recorded_at"][:7] != now[:7]:
            return ""
        changed = db.execute("SELECT MAX(recorded_at) FROM ai_budgets").fetchone()[0]
        return "" if changed and changed >= last["recorded_at"] else last["reason"]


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
                "assignment_changes": history("ai_assignments"), "costs": _costs(db, now) if db else [], "limit": _limit(db) if db else rules.MONTHLY_LIMIT, "spent": round(_spent(db, now), 4) if db else 0.0, "limit_changes": history("ai_budgets")}


def begin_call(application, data_class, path, model, ruleset, reason, input_hash, now, *, worst=0.0, **demands):
    """Hält eine Anfrage fest, bevor sie hinausgeht. Liefert Nummer und Grund einer Ablehnung.

    ``reason`` ist der Grund der Zugangsregel. Fehlt er, prüft dieselbe Transaktion Schalter, Freigaben,
    Zuordnung (``demands``) und Monatsbudget und merkt ``worst`` vor, den
    ungünstigsten Betrag. So können gleichzeitige Anfragen das Budget nicht gemeinsam überschreiten.
    """
    with writing() as db:
        reason = reason or _obstacle(db, application, data_class, path, model, now, **demands) or (rules.over_budget(_limit(db), _spent(db, now), worst) if worst else "")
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
