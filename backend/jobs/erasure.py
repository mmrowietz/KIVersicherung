"""Löschlauf über Vertragsbestand, Berechnungen, Konten und Sicherungen.

Der Tageslauf führt ihn einmal im Monat nach fester Regel aus, mit Sicherung und Obergrenze (E39). Ein Admin kann weiter selbst
eine Vorschau anlegen und freigeben.
"""
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from ..auth import access_codes
from ..auth import service as auth
from . import rulesets
from ..database import attachment_store, clock, confirmation_store, experiment_store, health_store, information_store, mail_store
from ..database.paths import auth_path, calculations_path, contracts_path, data_dir
from ..database.store import open_store
from ..modules.customers import identity
from ..modules.customers.privacy import erasure_journal, inventory, retention
from ..modules.documents import outbox
from ..modules.offers import repository as offers
from ..modules.followups import journal
from ..modules.followups.rules import ERASURE as LIMITS
from ..modules.oversight import journal as oversight
from ..modules.oversight import register
from ..modules.policies import withdrawals

RULES = retention.RULES
_SCOPES = {"contract": ("contract", "application"), "application": ("application",), "billing": ("contract",),
           "customer": ("customer",)}


def _backup_dir():
    return data_dir() / "backups"


def _old_backups(cutoff):
    """Datenbankdateien im Sicherungsordner, seit dem Stichtag unverändert. Verknüpfungen werden nicht verfolgt."""
    root = _backup_dir()
    if not root.is_dir() or root.is_symlink():
        return []
    return sorted(str(path.relative_to(root)) for path in root.rglob("*.db")
                  if path.is_file() and not path.is_symlink() and root.resolve() in path.resolve().parents
                  and path.stat().st_mtime < datetime.fromisoformat(clock.day_start(cutoff)).timestamp())


def _calculations(cutoff, delete=False):
    if not calculations_path().is_file():
        return 0
    with closing(sqlite3.connect(calculations_path(), timeout=10)) as db, db:
        db.execute("PRAGMA secure_delete = ON")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name = 'premium_calculations'").fetchone():
            return 0
        if delete:
            return db.execute("DELETE FROM premium_calculations WHERE calculated_at < ?", (clock.day_start(cutoff),)).rowcount
        return db.execute("SELECT COUNT(*) FROM premium_calculations WHERE calculated_at < ?", (clock.day_start(cutoff),)).fetchone()[0]


def _declarations_before(cutoff):
    """Nicht zugeordnete Widerrufserklärungen bleiben so lange wie Anträge, sie belegen den Eingang."""
    return f"{int(cutoff[:4]) - RULES.application_years}-01-01"


def _general_items(db, today):
    """Fällige Daten ohne Bezug zu einem Kunden. ``trigger_at`` ist der Stichtag, vor dem gelöscht wird."""
    calculations, security, backups = (retention.days_before(today, days) for days in (
        RULES.calculation_days, RULES.security_days, RULES.backup_days))
    items = [{"kind": "calculations", "expected": _calculations(calculations) + offers.count_old(db, calculations)
              + information_store.count_unused(db, calculations) + withdrawals.count_unmatched(db, _declarations_before(calculations)),
              "trigger_at": calculations},
             {"kind": "security", "expected": auth.expired_security_data(clock.day_start(security)), "trigger_at": security}]
    return [item for item in items if item["expected"]] + [
        {"kind": "backup", "file_name": name, "trigger_at": backups} for name in _old_backups(backups)]


def _due(db, today):
    """Was heute löschbar ist: allgemeine Daten und Einheiten mit Bezug zu einem Kunden."""
    general = _general_items(db, today)
    units = [{key: getattr(unit, key) for key in ("kind", "customer_id", "policy_id", "application_id", "trigger_at", "erasable_from")}
             for unit in retention.all_units(db, today) if unit.due(today)]
    return general, units


def preview(actor, path=None):
    """Speichert, was heute löschbar wäre. Es wird nichts gelöscht."""
    recorded = clock.utc_now()
    today = clock.business_day(recorded)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        general, units = _due(db, today)
        run_id = erasure_journal.create(db, RULES.version, general + units, actor, recorded, today)
    return {"run_id": run_id, "items": len(general) + len(units)}


def _secure(path):
    """Sichert alle Bestände vor dem Löschen. Die Sicherung fällt später unter die Frist für Sicherungen."""
    _backup_dir().mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    for source in (Path(path) if path else contracts_path(), calculations_path(), auth_path()):
        if source.is_file():
            with closing(sqlite3.connect(source, timeout=10)) as db, closing(sqlite3.connect(_backup_dir() / f"{source.stem}-loeschlauf-{stamp}.db")) as copy:
                db.backup(copy)


def _scheduled(db, today):
    """Der Lauf der Regel in diesem Monat mit seiner Entscheidung, sonst ``None``."""
    row = db.execute("SELECT id FROM erasure_runs WHERE recorded_by = ? AND substr(effective_at, 1, 7) = ? ORDER BY id DESC LIMIT 1",
                     (journal.ACTOR, today[:7])).fetchone()
    return row and (row["id"], erasure_journal.decision(db, row["id"]))


def _record(path, run_id, outcome, summary, inputs):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        journal.record(db, register.ERASURE, rulesets.current()[register.ERASURE], "erasure_run", run_id, outcome, summary, inputs,
                       "Art. 17 DSGVO; § 35 BDSG", clock.utc_now())


def scheduled(path=None):
    """Der Lauf des Monats nach Regel. Liefert die Zahl der fälligen, gelöschten und gescheiterten Einträge."""
    ruleset = rulesets.current()[register.ERASURE]
    with closing(open_store(path)) as db:
        today = clock.today()
        if not oversight.may_run(db, register.ERASURE, ruleset):
            return 0, 0, 0
        known = _scheduled(db, today)
        if known:
            run_id, decided = known
            if not (decided and decided["outcome"] == "approved" and erasure_journal.pending(db, run_id)):
                return 0, 0, 0
        else:
            general, units = _due(db, today)
            if not general and not units:
                return 0, 0, 0
    if not known:
        run_id = preview(journal.ACTOR, path)["run_id"]
        with closing(open_store(path)) as db:
            units = sum(item["kind"] in _SCOPES for item in erasure_journal.pending(db, run_id))
        if units > LIMITS.max_units:
            reason = f"{units} Verträge, Anträge und Kunden liegen über der Obergrenze von {LIMITS.max_units} je Lauf. Es wurde nichts gelöscht."
            reject(run_id, reason, journal.ACTOR, path)
            _record(path, run_id, "aborted", reason, {"units": units, "limit": LIMITS.max_units})
            return units, 0, 1
    _secure(path)
    result = approve(run_id, journal.ACTOR, path)
    _record(path, run_id, "executed", f"{result['erased']} Einträge gelöscht, {result['skipped']} übersprungen, {result['failed']} gescheitert.",
            {key: result[key] for key in ("erased", "skipped", "failed")})
    return sum(result[key] for key in ("erased", "skipped", "failed")), result["erased"], result["failed"]


def _erase_unit(db, item, today):
    """Prüft den Eintrag erneut. Liefert Ergebnis, Grund und Zahl der Zeilen."""
    unit = retention.find(db, item, today)
    if unit is None or not unit.due(today):
        return "skipped", (unit and unit.blocked) or "Nicht mehr fällig", 0
    members = identity.members(db, item["customer_id"]) if item["customer_id"] else []
    if item["kind"] == "application":
        who = inventory.Subject(customers=tuple(members), applications=(item["application_id"],))
    else:
        who = inventory.subject(db, members, item["policy_id"])
    if item["kind"] == "customer":
        if any(not other.erased for other in retention.customer_units(db, item["customer_id"], today)[:-1]):
            return "skipped", retention.DEPENDENT, 0
        inventory.erase_usernames(db, auth.customer_usernames(members))
    cutoff = item["trigger_at"] if item["kind"] == "billing" else None
    return "erased", None, inventory.erase(db, who, _SCOPES[item["kind"]], cutoff)


def _erase_general(db, item):
    if item["kind"] == "calculations":
        return "erased", None, (offers.erase_old(db, item["trigger_at"]) + _calculations(item["trigger_at"], delete=True)
                                + information_store.delete_unused(db, item["trigger_at"])
                                + withdrawals.erase_unmatched(db, _declarations_before(item["trigger_at"])))
    if item["kind"] == "security":
        return "erased", None, auth.delete_security_data(clock.day_start(item["trigger_at"]))
    if item["file_name"] not in _old_backups(item["trigger_at"]):
        return "skipped", "Datei fehlt oder wurde geändert", 0
    (_backup_dir() / item["file_name"]).unlink()
    return "erased", None, 1


def _run_item(db, item):
    recorded = clock.utc_now()
    with db:
        db.execute("BEGIN IMMEDIATE")
        # Unter der Schreibsperre erneut lesen: Ein zweiter Aufruf kann den Eintrag bereits erledigt haben.
        if db.execute("SELECT 1 FROM erasure_results WHERE item_id = ?", (item["id"],)).fetchone():
            return None
        outcome, reason, affected = (_erase_unit(db, item, clock.business_day(recorded)) if item["kind"] in _SCOPES else _erase_general(db, item))
        erasure_journal.finish(db, item["id"], outcome, reason, affected, recorded)
    return outcome


def approve(run_id, actor, path=None):
    """Gibt eine Vorschau frei und führt sie aus. Ein erneuter Aufruf setzt einen unvollständigen Lauf fort."""
    counts = {"erased": 0, "skipped": 0, "failed": 0}
    with closing(open_store(path)) as db:
        db.execute("PRAGMA secure_delete = ON")
        with db:
            db.execute("BEGIN IMMEDIATE")
            decided = erasure_journal.decision(db, run_id) if type(run_id) is int else None
            if not (decided and decided["outcome"] == "approved" and erasure_journal.pending(db, run_id)):
                erasure_journal.decide(db, run_id, "approved", None, actor, clock.utc_now())
        for item in erasure_journal.pending(db, run_id):
            try:
                outcome = _run_item(db, item)
            except (sqlite3.Error, OSError, ValueError, KeyError, TypeError) as error:
                # Ohne Ergebnis bleibt der Eintrag offen. Die Meldung nennt nur die Fehlerart, keine Inhalte.
                print(f"Löschlauf {run_id}, Eintrag {item['id']}: {type(error).__name__}")
                outcome = "failed"
            if outcome:
                counts[outcome] += 1
        erased = [member for root in erasure_journal.erased_customers(db) for member in identity.members(db, root)]
    for order_id in access_codes.orders_of(erased):
        outbox.discard(order_id)
    attachment_store.discard_erased(path)
    mail_store.discard_of(erased, path)
    confirmation_store.discard_of(erased, path)
    experiment_store.erase_customers(erased)
    health_store.discard_erased(path)
    auth.erase_customers(erased)
    return dict(counts, run_id=run_id)


def reject(run_id, reason, actor, path=None):
    from ..modules.billing.payments import text_input
    reason = text_input(reason, "Eine Begründung", required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        erasure_journal.decide(db, run_id, "rejected", reason, actor, clock.utc_now())
    return {"run_id": run_id}


def runs(path=None):
    with closing(open_store(path)) as db:
        return erasure_journal.runs(db)
