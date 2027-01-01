"""Experimente in ``experiments.db``: Register, Zuweisungen und Ereignisse unter Pseudonym, getrennt vom Vertragsbestand.

Einträge werden nie geändert. Gelöscht werden nur Daten zu Personen: nach der Frist, bei Widerspruch und bei der Löschung eines Kunden.
"""
import json
import secrets
from contextlib import closing
from datetime import date, timedelta

from ..modules.customers import identity
from ..modules.customers.privacy import measures
from ..modules.experiments import assignment, elements, register, statistics
from . import clock
from .own_files import OwnDatabase, immutable
from .paths import experiments_path
from .store import open_store

RULES = register.RULES
_REGISTER = ("element_releases", "experiments", "experiment_log", "experiment_evaluations")
_KINDS = ("experiment_kinds", "experiment_kind_log", "experiment_kind_starts")
_PERSONAL = ("experiment_pseudonyms", "experiment_objections", "experiment_assignments", "experiment_observations")

_V1 = """
CREATE TABLE element_releases (id INTEGER PRIMARY KEY, version TEXT NOT NULL, checksum TEXT NOT NULL UNIQUE, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL);
CREATE TABLE experiments (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, hypothesis TEXT NOT NULL, element TEXT NOT NULL, standard TEXT NOT NULL, variants TEXT NOT NULL CHECK (json_valid(variants)),
    primary_metric TEXT NOT NULL, secondary_metrics TEXT NOT NULL CHECK (json_valid(secondary_metrics)), usual_share REAL NOT NULL, relevant_share REAL NOT NULL,
    min_group INTEGER NOT NULL CHECK (min_group > 0), days INTEGER NOT NULL CHECK (days > 0), stop_rule TEXT NOT NULL,
    release_id INTEGER NOT NULL REFERENCES element_releases(id), assignment_rule TEXT NOT NULL, evaluation_rule TEXT NOT NULL, ruleset TEXT NOT NULL,
    recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE TABLE experiment_log (
    id INTEGER PRIMARY KEY, experiment_id INTEGER NOT NULL REFERENCES experiments(id), kind TEXT NOT NULL CHECK (kind IN ('approval', 'start', 'end', 'shutdown', 'deletion')),
    legal INTEGER NOT NULL DEFAULT 0 CHECK (legal IN (0, 1)), reason TEXT NOT NULL, assessment TEXT, until TEXT, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL,
    CHECK ((kind = 'start') = (until IS NOT NULL) AND (kind = 'approval' AND legal = 1) = (assessment IS NOT NULL))
);
CREATE UNIQUE INDEX experiment_log_once ON experiment_log(experiment_id, kind) WHERE kind <> 'approval';
CREATE UNIQUE INDEX experiment_log_approver ON experiment_log(experiment_id, recorded_by) WHERE kind = 'approval';
CREATE TRIGGER experiment_start_needs_two BEFORE INSERT ON experiment_log WHEN NEW.kind = 'start' AND NOT (
    (SELECT COUNT(*) FROM experiment_log WHERE experiment_id = NEW.experiment_id AND kind = 'approval') = 2
    AND EXISTS (SELECT 1 FROM experiment_log WHERE experiment_id = NEW.experiment_id AND kind = 'approval' AND legal = 1)
    AND NOT EXISTS (SELECT 1 FROM experiment_log WHERE experiment_id = NEW.experiment_id AND kind = 'shutdown'))
BEGIN SELECT RAISE(ABORT, 'Ein Start braucht zwei Freigaben, eine davon mit der Rolle legal.'); END;
CREATE TABLE experiment_evaluations (
    id INTEGER PRIMARY KEY, experiment_id INTEGER NOT NULL REFERENCES experiments(id), rule TEXT NOT NULL, result TEXT NOT NULL CHECK (json_valid(result)),
    recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE TABLE experiment_pseudonyms (customer_id TEXT PRIMARY KEY, pseudonym TEXT NOT NULL UNIQUE, recorded_at TEXT NOT NULL);
CREATE TABLE experiment_objections (
    id INTEGER PRIMARY KEY, customer_id TEXT NOT NULL, objected INTEGER NOT NULL CHECK (objected IN (0, 1)), recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX experiment_objections_customer ON experiment_objections(customer_id, id);
CREATE TABLE experiment_assignments (
    id INTEGER PRIMARY KEY, experiment_id INTEGER NOT NULL REFERENCES experiments(id), pseudonym TEXT NOT NULL, variant TEXT NOT NULL, rule TEXT NOT NULL, recorded_at TEXT NOT NULL,
    UNIQUE (experiment_id, pseudonym)
);
CREATE INDEX experiment_assignments_pseudonym ON experiment_assignments(pseudonym);
CREATE TABLE experiment_observations (
    id INTEGER PRIMARY KEY, assignment_id INTEGER NOT NULL REFERENCES experiment_assignments(id) ON DELETE CASCADE,
    element TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('view', 'start', 'click', 'submit', 'abort')), visit TEXT NOT NULL, recorded_at TEXT NOT NULL,
    UNIQUE (assignment_id, visit, kind)
);
""" + immutable(_REGISTER, "Das Register der Experimente wird nicht geändert.") + "".join(f"""
CREATE TRIGGER {table}_no_update BEFORE UPDATE ON {table}
BEGIN SELECT RAISE(ABORT, 'Zuweisungen und Ereignisse werden nicht geändert.'); END;""" for table in _PERSONAL)

# Testarten (E42). Ein Start ohne eigene Freigaben braucht eine freigegebene, nicht zurückgenommene Art.
_V2 = """
CREATE TABLE experiment_kinds (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, elements TEXT NOT NULL CHECK (json_valid(elements)), max_days INTEGER NOT NULL CHECK (max_days > 0),
    metrics TEXT NOT NULL CHECK (json_valid(metrics)), abort_points INTEGER NOT NULL CHECK (abort_points BETWEEN 1 AND 50), stop_rule TEXT NOT NULL,
    release_id INTEGER NOT NULL REFERENCES element_releases(id), ruleset TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE TABLE experiment_kind_log (
    id INTEGER PRIMARY KEY, kind_id INTEGER NOT NULL REFERENCES experiment_kinds(id), kind TEXT NOT NULL CHECK (kind IN ('approval', 'revocation')),
    legal INTEGER NOT NULL CHECK (legal IN (0, 1)), reason TEXT NOT NULL, assessment TEXT, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL,
    UNIQUE (kind_id, kind, recorded_by)
);
CREATE TABLE experiment_kind_starts (experiment_id INTEGER PRIMARY KEY REFERENCES experiments(id), kind_id INTEGER NOT NULL REFERENCES experiment_kinds(id), recorded_at TEXT NOT NULL);
DROP TRIGGER experiment_start_needs_two;
CREATE TRIGGER experiment_start_needs_two BEFORE INSERT ON experiment_log WHEN NEW.kind = 'start' AND NOT (
    NOT EXISTS (SELECT 1 FROM experiment_log WHERE experiment_id = NEW.experiment_id AND kind = 'shutdown') AND (
    ((SELECT COUNT(*) FROM experiment_log WHERE experiment_id = NEW.experiment_id AND kind = 'approval') = 2
    AND EXISTS (SELECT 1 FROM experiment_log WHERE experiment_id = NEW.experiment_id AND kind = 'approval' AND legal = 1))
    OR EXISTS (SELECT 1 FROM experiment_kind_starts s WHERE s.experiment_id = NEW.experiment_id
        AND (SELECT COUNT(*) FROM experiment_kind_log l WHERE l.kind_id = s.kind_id AND l.kind = 'approval') >= 2
        AND EXISTS (SELECT 1 FROM experiment_kind_log l WHERE l.kind_id = s.kind_id AND l.kind = 'approval' AND l.legal = 1)
        AND NOT EXISTS (SELECT 1 FROM experiment_kind_log l WHERE l.kind_id = s.kind_id AND l.kind = 'revocation'))))
BEGIN SELECT RAISE(ABORT, 'Ein Start braucht zwei Freigaben, eine davon mit der Rolle legal.'); END;
""" + immutable(_KINDS, "Testarten werden nicht geändert.")

_DATABASE = OwnDatabase(experiments_path, (_V1, _V2), "Die Experimentdatenbank")
writing, reading = _DATABASE.writing, _DATABASE.reading


class UnknownExperiment(LookupError):
    pass


def _insert(db, table, values):
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", tuple(values.values())).lastrowid


def _release(db):
    """Gilt nur für die unveränderte Schutzliste."""
    return db.execute("SELECT * FROM element_releases WHERE checksum = ?", (elements.catalogue()["checksum"],)).fetchone()


def _log(db, experiment_id):
    return [dict(row) for row in db.execute("SELECT kind, legal, reason, assessment, until, recorded_by AS actor, recorded_at FROM experiment_log WHERE experiment_id = ? ORDER BY id", (experiment_id,))]


def _find(db, experiment_id):
    row = db.execute("SELECT * FROM experiments WHERE id = ?", (experiment_id,)).fetchone()
    if row is None:
        raise UnknownExperiment("Dieses Experiment ist nicht bekannt.")
    item = dict(row, variants=json.loads(row["variants"]), secondary_metrics=json.loads(row["secondary_metrics"]), log=_log(db, row["id"]))
    return item | {"state": register.state(item["log"], clock.today())}


def _all(db):
    return [_find(db, row["id"]) for row in db.execute("SELECT id FROM experiments ORDER BY id").fetchall()]


def _write_log(db, experiment_id, kind, reason, actor, **more):
    _insert(db, "experiment_log", {"experiment_id": experiment_id, "kind": kind, "reason": reason, "recorded_by": actor, "recorded_at": clock.utc_now(), **more})


# Register

def release_elements(actor):
    current = elements.catalogue()
    with writing() as db:
        if _release(db):
            raise ValueError("Die Schutzstufen sind bereits freigegeben.")
        return _insert(db, "element_releases", {"version": current["version"], "checksum": current["checksum"], "recorded_by": actor, "recorded_at": clock.utc_now()})


def add(data, actor):
    with writing() as db:
        release = _release(db)
        values = register.experiment(data, release is not None)
        return _insert(db, "experiments", {**values, "variants": json.dumps(values["variants"]), "secondary_metrics": json.dumps(values["secondary_metrics"]), "release_id": release["id"],
                                           "assignment_rule": assignment.VERSION, "evaluation_rule": statistics.VERSION, "ruleset": RULES.version, "recorded_by": actor, "recorded_at": clock.utc_now()})


def _require(db, experiment_id, *states):
    item = _find(db, experiment_id)
    if item["state"] not in states:
        raise ValueError(f"Das ist im Status „{register.STATES[item['state']]}“ nicht möglich.")
    return item


def approve(experiment_id, data, actor, legal):
    values = register.approval(data, legal)
    with writing() as db:
        item = _require(db, experiment_id, "draft")
        register.require_second_approval([entry for entry in item["log"] if entry["kind"] == "approval"], actor, legal)
        _write_log(db, experiment_id, "approval", values["reason"], actor, legal=int(legal), assessment=values["assessment"])


def start(experiment_id, reason, actor):
    reason = register.text(reason, "Eine Begründung", 1000)
    with writing() as db:
        item = _require(db, experiment_id, "approved")
        release = _release(db)
        if release is None or release["id"] != item["release_id"]:
            raise ValueError("Die Schutzstufen haben sich seit der Anlage geändert. Bitte ein neues Experiment anlegen.")
        if any(other["element"] == item["element"] and other["state"] == "running" for other in _all(db)):
            raise ValueError("An diesem Element läuft bereits ein Experiment.")
        _write_log(db, experiment_id, "start", reason, actor, until=register.last_day(date.fromisoformat(clock.today()), item["days"]))


def shut_down(experiment_id, reason, actor):
    """Schalter: Ab sofort zeigt das Portal die Standardvariante."""
    reason = register.text(reason, "Eine Begründung", 1000)
    with writing() as db:
        _require(db, experiment_id, "approved", "running")
        _write_log(db, experiment_id, "shutdown", reason, actor)


# Testarten

def _kind(db, row):
    log = [dict(entry) for entry in db.execute("SELECT kind, legal, reason, assessment, recorded_by AS actor, recorded_at FROM experiment_kind_log WHERE kind_id = ? ORDER BY id", (row["id"],))]
    approvals = [entry for entry in log if entry["kind"] == "approval"]
    state = "revoked" if any(entry["kind"] == "revocation" for entry in log) else "approved" if len(approvals) >= 2 else "draft"
    return dict(row, elements=json.loads(row["elements"]), metrics=json.loads(row["metrics"]), log=log, state=state)


def _kinds(db):
    return [_kind(db, row) for row in db.execute("SELECT * FROM experiment_kinds ORDER BY id").fetchall()]


def _find_kind(db, kind_id):
    row = db.execute("SELECT * FROM experiment_kinds WHERE id = ?", (kind_id,)).fetchone()
    if row is None:
        raise UnknownExperiment("Diese Testart ist nicht bekannt.")
    return _kind(db, row)


def add_kind(data, actor, legal):
    """Wer die Art einträgt, gibt sie zugleich als erste Person frei."""
    with writing() as db:
        release = _release(db)
        values = register.kind(data, release is not None)
        first = {"legal": int(legal), "reason": values.pop("reason"), "assessment": values.pop("assessment")}
        number = _insert(db, "experiment_kinds", {**values, "elements": json.dumps(values["elements"]), "metrics": json.dumps(values["metrics"]),
                                                  "release_id": release["id"], "ruleset": register.START_RULES.version, "recorded_by": actor, "recorded_at": clock.utc_now()})
        _insert(db, "experiment_kind_log", {"kind_id": number, "kind": "approval", **first, "recorded_by": actor, "recorded_at": clock.utc_now()})
        return number


def approve_kind(kind_id, data, actor, legal):
    values = register.approval(data, legal)
    with writing() as db:
        item = _find_kind(db, kind_id)
        if item["state"] != "draft":
            raise ValueError("Diese Testart wartet nicht auf eine Freigabe.")
        register.require_second_approval([entry for entry in item["log"] if entry["kind"] == "approval"], actor, legal)
        _insert(db, "experiment_kind_log", {"kind_id": kind_id, "kind": "approval", "legal": int(legal), "reason": values["reason"], "assessment": values["assessment"],
                                            "recorded_by": actor, "recorded_at": clock.utc_now()})


def revoke_kind(kind_id, reason, actor):
    """Zurücknehmen darf jede Person allein. Laufende Experimente der Art schaltet der Tageslauf oder die nächste Anfrage ab."""
    reason = register.text(reason, "Eine Begründung", 1000)
    with writing() as db:
        if _find_kind(db, kind_id)["state"] == "revoked":
            raise ValueError("Diese Testart ist schon zurückgenommen.")
        _insert(db, "experiment_kind_log", {"kind_id": kind_id, "kind": "revocation", "legal": 0, "reason": reason, "recorded_by": actor, "recorded_at": clock.utc_now()})
        for row in db.execute("SELECT experiment_id FROM experiment_kind_starts WHERE kind_id = ?", (kind_id,)).fetchall():
            if _find(db, row["experiment_id"])["state"] == "running":
                _write_log(db, row["experiment_id"], "shutdown", "Testart zurückgenommen", register.RULE_ACTOR)


def start_within_kinds(today=None):
    """Startet Entwürfe, die in eine freigegebene Art passen. Liefert geprüfte, gestartete und gescheiterte."""
    if not experiments_path().is_file():
        return 0, 0, 0
    checked = started = 0
    with writing() as db:
        release, known = _release(db), _kinds(db)
        approved = [item for item in known if item["state"] == "approved" and release is not None and item["release_id"] == release["id"]]
        if not approved:
            return 0, 0, 0
        stages = elements.catalogue()["elements"]
        for item in _all(db):
            if item["state"] != "draft" or item["release_id"] != release["id"]:
                continue
            checked += 1
            match = next((kind for kind in approved if not register.fits(item, kind, stages[item["element"]][0])), None)
            if match is None or any(other["element"] == item["element"] and other["state"] == "running" for other in _all(db)):
                continue
            _insert(db, "experiment_kind_starts", {"experiment_id": item["id"], "kind_id": match["id"], "recorded_at": clock.utc_now()})
            _write_log(db, item["id"], "start", f"Testart Nr. {match['id']}", register.RULE_ACTOR,
                       until=register.last_day(date.fromisoformat(today or clock.today()), item["days"]))
            started += 1
    return checked, started, 0


def abort_harmful():
    """Abbruchregel der Art: Bricht eine Variante deutlich mehr Eingaben ab als der Standard, schaltet die Regel ab. Ebenso bei geänderter Schutzliste."""
    if not experiments_path().is_file():
        return 0, 0, 0
    checked = stopped = 0
    with writing() as db:
        release = _release(db)
        for row in db.execute("SELECT experiment_id, kind_id FROM experiment_kind_starts").fetchall():
            item = _find(db, row["experiment_id"])
            if item["state"] != "running":
                continue
            checked += 1
            kind = _find_kind(db, row["kind_id"])
            groups = {r["variant"]: (r["size"], r["aborted"]) for r in db.execute(
                """SELECT a.variant, COUNT(DISTINCT a.id) AS size, COUNT(DISTINCT CASE WHEN o.kind = 'abort' THEN a.id END) AS aborted
                   FROM experiment_assignments a LEFT JOIN experiment_observations o ON o.assignment_id = a.id WHERE a.experiment_id = ? GROUP BY a.variant""", (item["id"],))}
            worse = register.harmful(groups, item["standard"], kind["abort_points"])
            if release is None or release["id"] != kind["release_id"]:
                _write_log(db, item["id"], "shutdown", "Die Schutzstufen haben sich geändert", register.RULE_ACTOR)
            elif worse:
                _write_log(db, item["id"], "shutdown", f"Abbruchregel: Variante „{worse}“ liegt mehr als {kind['abort_points']} Punkte schlechter", register.RULE_ACTOR)
            else:
                continue
            stopped += 1
    return checked, stopped, 0


# Kunden

def _person(customer_id):
    """Führender Kundensatz, oder ``None``, solange die Verarbeitung eingeschränkt ist."""
    with closing(open_store()) as db:
        root = identity.canonical(db, customer_id)
        return None if measures.active(db, root, "restriction") else root


def _objection(db, root):
    return db.execute("SELECT * FROM experiment_objections WHERE customer_id = ? ORDER BY id DESC LIMIT 1", (root,)).fetchone()


def _open_to(db, root):
    """Laufende Experimente, an denen der Kunde teilnehmen darf. Ein zurückgenommener Widerspruch wirkt erst für spätere Experimente."""
    objection = _objection(db, root)
    running = [item for item in _all(db) if item["state"] == "running"]
    if objection is None:
        return running
    return [] if objection["objected"] else [item for item in running if next(e["recorded_at"] for e in item["log"] if e["kind"] == "start") > objection["recorded_at"]]


def variants_for(customer_id):
    """Varianten je Element. Die erste Anfrage hält die Zuweisung fest, jede weitere liefert dieselbe."""
    with reading() as db:
        if db is None or not any(item["state"] == "running" for item in _all(db)):
            return {}
    root = _person(customer_id)
    if root is None:
        return {}
    with writing() as db:
        result, now = {}, clock.utc_now()
        for item in _open_to(db, root):
            row = db.execute("SELECT pseudonym FROM experiment_pseudonyms WHERE customer_id = ?", (root,)).fetchone()
            pseudonym = row["pseudonym"] if row else secrets.token_hex(16)
            if row is None:
                _insert(db, "experiment_pseudonyms", {"customer_id": root, "pseudonym": pseudonym, "recorded_at": now})
            known = db.execute("SELECT variant FROM experiment_assignments WHERE experiment_id = ? AND pseudonym = ?", (item["id"], pseudonym)).fetchone()
            variant = known["variant"] if known else assignment.variant_of(item["id"], pseudonym, item["variants"])
            if known is None:
                _insert(db, "experiment_assignments", {"experiment_id": item["id"], "pseudonym": pseudonym, "variant": variant, "rule": item["assignment_rule"], "recorded_at": now})
            result[item["element"]] = variant
        return result


def observe(customer_id, data):
    """Speichert Ereignisse zu laufenden Experimenten. Alles andere entfällt still, etwa nach einer Abschaltung. Liefert die Zahl der gespeicherten."""
    data = register.observations(data)
    root = _person(customer_id) if experiments_path().is_file() else None
    if root is None:
        return 0
    stored = 0
    with writing() as db:
        running, now = {item["element"]: item for item in _open_to(db, root)}, clock.utc_now()
        for event in data["events"]:
            item = running.get(event["element"])
            own = item and db.execute("""SELECT a.id, a.variant FROM experiment_assignments a JOIN experiment_pseudonyms p ON p.pseudonym = a.pseudonym
                                         WHERE p.customer_id = ? AND a.experiment_id = ?""", (root, item["id"])).fetchone()
            if not own or own["variant"] != event["variant"]:
                continue
            today = db.execute("SELECT COUNT(*) FROM experiment_observations WHERE assignment_id = ? AND recorded_at >= ?", (own["id"], clock.day_start(clock.today()))).fetchone()[0]
            if today < RULES.events_per_day:
                stored += db.execute("INSERT OR IGNORE INTO experiment_observations (assignment_id, element, kind, visit, recorded_at) VALUES (?, ?, ?, ?, ?)",
                                     (own["id"], event["element"], event["kind"], data["visit"], now)).rowcount
    return stored


def _forget(db, root):
    """Löscht Zuweisungen, Ereignisse und Pseudonym eines Kunden."""
    row = db.execute("SELECT pseudonym FROM experiment_pseudonyms WHERE customer_id = ?", (root,)).fetchone()
    if row:
        db.execute("DELETE FROM experiment_assignments WHERE pseudonym = ?", (row["pseudonym"],))
        db.execute("DELETE FROM experiment_pseudonyms WHERE customer_id = ?", (root,))


def participation(customer_id):
    root = _root(customer_id)
    with reading() as db:
        objection = db and _objection(db, root)
        return {"objected": bool(objection and objection["objected"]), "running": [item["title"] for item in _open_to(db, root)] if db else []}


def _root(customer_id):
    with closing(open_store()) as db:
        return identity.canonical(db, customer_id)


def object_to(customer_id, objected, actor):
    """Widerspruch nach Art. 21 DSGVO oder dessen Rücknahme. Der Widerspruch löscht die bisherigen Daten sofort."""
    if type(objected) is not bool:
        raise ValueError("Bitte angeben, ob Sie der Messung widersprechen.")
    root = _root(customer_id)
    with writing() as db:
        former = _objection(db, root)
        if bool(former and former["objected"]) != objected:
            _insert(db, "experiment_objections", {"customer_id": root, "objected": int(objected), "recorded_by": actor, "recorded_at": clock.utc_now()})
        if objected:
            _forget(db, root)
    return participation(root)


def disclose(customer_ids):
    """Angaben für die Auskunft, ohne das interne Pseudonym."""
    with reading() as db:
        if db is None:
            return {"objections": [], "assignments": [], "observations": []}
        wanted = (json.dumps(list(customer_ids)),)
        own = "FROM experiment_assignments a JOIN experiment_pseudonyms p ON p.pseudonym = a.pseudonym JOIN experiments e ON e.id = a.experiment_id"
        where = "WHERE p.customer_id IN (SELECT value FROM json_each(?))"
        rows = lambda sql: [dict(row) for row in db.execute(sql, wanted)]
        return {"objections": rows("SELECT objected, recorded_at FROM experiment_objections WHERE customer_id IN (SELECT value FROM json_each(?)) ORDER BY id"),
                "assignments": rows(f"SELECT e.title, e.element, a.variant, a.rule, a.recorded_at {own} {where} ORDER BY a.id"),
                "observations": rows(f"SELECT e.title, o.element, o.kind, o.recorded_at {own} JOIN experiment_observations o ON o.assignment_id = a.id {where} ORDER BY o.id")}


def erase_customers(customer_ids):
    """Folge eines freigegebenen Löschlaufs."""
    if not customer_ids or not experiments_path().is_file():
        return
    with writing() as db:
        for customer_id in customer_ids:
            _forget(db, customer_id)
            db.execute("DELETE FROM experiment_objections WHERE customer_id = ?", (customer_id,))


# Auswertung

_CONTRACT_METRICS = {
    "customer_message": """SELECT 1 FROM conversation_entries e JOIN conversations c ON c.id = e.conversation_id WHERE e.kind = 'message' AND e.sender = 'customer'
                           AND c.customer_id IN (SELECT value FROM json_each(?)) AND e.recorded_at >= ? AND e.recorded_at < ? LIMIT 1""",
    "dispute_filing": "SELECT 1 FROM disputes WHERE customer_id IN (SELECT value FROM json_each(?)) AND recorded_at >= ? AND recorded_at < ? LIMIT 1"}


def _groups(db, item):
    """Zählt je Gruppe alle zugeteilten Kunden. Aus dem Vertragsbestand wird nur gelesen, gespeichert werden nur Summen."""
    metrics = (item["primary_metric"], *item["secondary_metrics"])
    stop = next((entry["recorded_at"] for entry in item["log"] if entry["kind"] == "shutdown"), None)
    first = next(entry for entry in item["log"] if entry["kind"] == "start")
    end = clock.day_start((date.fromisoformat(first["until"]) + timedelta(days=1)).isoformat())
    end = min(end, stop) if stop else end
    groups = {code: {"assigned": 0, "viewed": 0, "hits": dict.fromkeys(metrics, 0)} for code in item["variants"]}
    rows = db.execute("""SELECT a.variant, a.recorded_at, p.customer_id, SUM(o.kind = 'view') AS views, SUM(o.kind IN ('start', 'click', 'submit')) AS uses
                         FROM experiment_assignments a JOIN experiment_pseudonyms p ON p.pseudonym = a.pseudonym LEFT JOIN experiment_observations o ON o.assignment_id = a.id
                         WHERE a.experiment_id = ? GROUP BY a.id""", (item["id"],)).fetchall()
    with closing(open_store()) as contracts:
        for row in rows:
            group = groups[row["variant"]]
            group["assigned"] += 1
            group["viewed"] += bool(row["views"])
            for metric in metrics:
                group["hits"][metric] += (bool(row["uses"]) if metric == "interaction" else contracts.execute(
                    _CONTRACT_METRICS[metric], (json.dumps(identity.members(contracts, row["customer_id"])), row["recorded_at"], end)).fetchone() is not None)
    return groups


def _evaluate(db, item, actor):
    if any(entry["kind"] == "deletion" for entry in item["log"]):
        raise ValueError("Die einzelnen Daten sind nach Fristablauf gelöscht. Es gilt die letzte Auswertung.")
    if not any(entry["kind"] == "start" for entry in item["log"]):
        raise ValueError("Das Experiment ist nie gelaufen.")
    result = statistics.evaluate(_groups(db, item), item["standard"], item["primary_metric"], item["secondary_metrics"], item["min_group"])
    _insert(db, "experiment_evaluations", {"experiment_id": item["id"], "rule": statistics.VERSION, "result": json.dumps(result), "recorded_by": actor, "recorded_at": clock.utc_now()})
    return result


def evaluate(experiment_id, actor):
    """Erst nach dem Ende. Ein Blick auf Zwischenstände würde Zufallstreffer begünstigen."""
    with writing() as db:
        return _evaluate(db, _require(db, experiment_id, "ended", "shut_down"), actor)


def supervise(today=None):
    """Tageslauf: hält das Ende fest, wertet aus und löscht einzelne Daten nach der Frist. Liefert geprüfte, geänderte und gescheiterte Experimente."""
    if not experiments_path().is_file():
        return 0, 0, 0
    today = today or clock.today()
    checked = changed = 0
    with writing() as db:
        for item in _all(db):
            begun = next((entry for entry in item["log"] if entry["kind"] == "start"), None)
            done = {entry["kind"] for entry in item["log"]}
            if begun is None or "deletion" in done:
                continue
            checked += 1
            if today > begun["until"] and not done & {"end", "shutdown"}:
                _write_log(db, item["id"], "end", "Laufzeit erreicht", RULES.version)
                changed += 1
            closed = next((entry["recorded_at"] for entry in _log(db, item["id"]) if entry["kind"] in ("end", "shutdown")), None)
            if closed and today > (date.fromisoformat(clock.business_day(closed)) + timedelta(days=RULES.keep_days)).isoformat():
                item = _find(db, item["id"])
                if not db.execute("SELECT 1 FROM experiment_evaluations WHERE experiment_id = ?", (item["id"],)).fetchone():
                    _evaluate(db, item, RULES.version)
                db.execute("DELETE FROM experiment_assignments WHERE experiment_id = ?", (item["id"],))
                db.execute("DELETE FROM experiment_pseudonyms WHERE pseudonym NOT IN (SELECT pseudonym FROM experiment_assignments)")
                _write_log(db, item["id"], "deletion", f"{RULES.keep_days} Tage nach dem Ende", RULES.version)
                changed += 1
    return checked, changed, 0


def overview():
    """Register für Mitarbeitende: nur Gruppengrößen und Summen, keine einzelnen Kunden."""
    current, result, release, kinds = elements.catalogue(), [], None, []
    with reading() as db:
        if db:
            release, kinds = _release(db), _kinds(db)
            for item in _all(db):
                sizes = dict(db.execute("SELECT variant, COUNT(*) FROM experiment_assignments WHERE experiment_id = ? GROUP BY variant", (item["id"],)).fetchall())
                last = db.execute("SELECT result, recorded_at FROM experiment_evaluations WHERE experiment_id = ? ORDER BY id DESC LIMIT 1", (item["id"],)).fetchone()
                labels = {variant.code: variant.label for variant in elements.VARIANTS.get(item["element"], ())}
                result.append(item | {"state_label": register.STATES[item["state"]], "element_label": current["elements"].get(item["element"], ("", item["element"]))[1],
                                      "groups": [{"code": code, "label": labels.get(code, code), "size": sizes.get(code, 0)} for code in item["variants"]],
                                      "evaluation": last and json.loads(last["result"]) | {"recorded_at": last["recorded_at"]}})
    return {"experiments": result, "kinds": kinds, "catalogue": {"version": current["version"], "released": release and {"actor": release["recorded_by"], "recorded_at": release["recorded_at"]}},
            "elements": [{"key": key, "stage": current["elements"][key][0], "label": current["elements"][key][1], "variants": [variant.label for variant in variants]} for key, variants in elements.VARIANTS.items()],
            "metrics": register.METRICS, "findings": register.FINDINGS, "limits": {"shortest_days": RULES.shortest_days, "longest_days": RULES.longest_days}}
