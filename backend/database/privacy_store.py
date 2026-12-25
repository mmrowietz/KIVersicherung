"""Auskunft, Löschersuchen, Einschränkung und Löschsperre je Kunde."""
from contextlib import closing

from . import clock
from .store import open_store
from ..modules.billing.payments import text_input
from ..modules.customers import identity
from ..modules.customers.privacy import inventory, measures, retention


def _customer(db, customer_id):
    if not isinstance(customer_id, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
        raise ValueError("Kunde nicht gefunden.")
    root = identity.canonical(db, customer_id)
    measures.require_not_erased(db, root)
    return root


def _change(path, customer_id, reason, action):
    reason = text_input(reason, "Eine Begründung", required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return action(db, _customer(db, customer_id), reason, clock.utc_now())


def _running(units):
    return [unit.policy_id for unit in units if unit.kind == "contract" and unit.blocked == retention.RUNNING]


def privacy_overview(customer_id, path=None):
    with closing(open_store(path)) as db:
        root, today = _customer(db, customer_id), clock.today()
        units = retention.customer_units(db, root, today)
        return dict(measures.overview(db, root), ruleset=retention.RULES.version, running=_running(units), deadlines=[
            {key: getattr(unit, key) for key in ("kind", "policy_id", "application_id", "trigger_at", "erasable_from",
                                                 "blocked", "erased")} for unit in units if unit.kind != "billing"])


def disclose(customer_id, reason, actor, usernames=(), path=None):
    """Erstellt die Auskunft und protokolliert sie mit der Zahl der Datensätze, ohne deren Inhalt."""
    def action(db, root, reason, recorded):
        measures.record_request(db, root, "disclosure", "provided", retention.RULES.version, reason, {}, actor, recorded)
        who, tables = inventory.disclose(db, root, usernames)
        return {"created_at": recorded, "customer_id": root, "customer_ids": list(who.customers),
                "notes": ["Die IBAN ist maskiert.",
                          "Angaben zu anderen Personen und zu Beschäftigten sind nicht enthalten.",
                          "Vor der Herausgabe sind Freitexte auf Angaben zu Dritten zu prüfen.",
                          "Beiträge aus dem öffentlichen Rechner sind ohne Bezug zur Person gespeichert."],
                "retention": {"ruleset": retention.RULES.version, "contract_years": retention.RULES.contract_years,
                              "application_years": retention.RULES.application_years},
                "tables": tables}
    return _change(path, customer_id, reason, action)


def request_erasure(customer_id, reason, actor, path=None):
    """Bei laufendem Vertrag abgelehnt. Sonst eingeschränkt, bis ein freigegebener Löschlauf nach der Frist löscht."""
    def action(db, root, reason, recorded):
        units = retention.customer_units(db, root, clock.business_day(recorded))
        running = _running(units)
        outcome = "rejected" if running else "restricted"
        details = {"running": running} if running else {"erasable_from": units[-1].erasable_from}
        measures.record_request(db, root, "erasure", outcome, retention.RULES.version, reason, details, actor, recorded)
        if not running and not measures.active(db, root, "restriction"):
            measures.place(db, root, "restriction", "Löschersuchen", actor, recorded)
        return {"outcome": outcome, **details}
    return _change(path, customer_id, reason, action)


def place_measure(customer_id, kind, reason, actor, path=None):
    def action(db, root, reason, recorded):
        if kind == "restriction" and _running(retention.customer_units(db, root, clock.business_day(recorded))):
            raise ValueError("Bei einem laufenden Vertrag kann die Verarbeitung nicht eingeschränkt werden.")
        measures.place(db, root, kind, reason, actor, recorded)
        return {"kind": kind}
    return _change(path, customer_id, reason, action)


def lift_measure(customer_id, kind, reason, actor, path=None):
    def action(db, root, reason, recorded):
        measures.lift(db, root, kind, reason, actor, recorded)
        return {"kind": kind}
    return _change(path, customer_id, reason, action)


def restricted_dates(path=None):
    with closing(open_store(path)) as db:
        return measures.restricted_dates(db)


def portal_locked(customer_id, path=None):
    with closing(open_store(path)) as db:
        return measures.portal_locked(db, customer_id)
