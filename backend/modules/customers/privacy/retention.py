"""Aufbewahrungsfristen und Fälligkeit je Vertrag, Antrag und Kunde. Es wird nichts gespeichert."""
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from decimal import Decimal

from . import erasure_journal, inventory, measures
from .. import conversations, identity
from ...billing import payments
from ...claims import recourse_journal, repository as claims
from ...disputes import journal as disputes
from ...disputes import recoveries
from ...injuries import annuities
from ...policies import holders, renewals
from ...sanctions import journal as sanctions
from ....database.clock import business_day


@dataclass(frozen=True)
class RetentionRules:
    version: str
    application_years: int
    contract_years: int
    calculation_days: int
    security_days: int
    backup_days: int

    def __post_init__(self):
        if not self.version or min(list(asdict(self).values())[1:]) < 1:
            raise ValueError("Regelversion und positive Fristen werden benötigt.")


RULES = RetentionRules("retention-demo-v5", application_years=3, contract_years=10, calculation_days=90, security_days=30,
                       backup_days=90)
RUNNING = "Vertrag läuft"
OPEN_AMOUNT = "Offener Betrag oder Guthaben"
OPEN_CLAIM = "Offener Schaden"
RUNNING_ANNUITY = "Laufende oder geplante Rente"
OPEN_RECOURSE = "Offener Anspruch zum Schaden"
OPEN_CONVERSATION = "Unbeantwortetes Anliegen"
OPEN_DISPUTE = "Offener Einspruch oder laufendes Verfahren"
OPEN_HIT = "Sanktionstreffer ohne Ausschluss"
HOLD = "Löschsperre"
DEPENDENT = "Verträge oder Anträge sind noch nicht gelöscht"


@dataclass(frozen=True)
class Unit:
    """Gemeinsam löschbare Daten. ``erasable_from`` ist der erste zulässige Tag, ``blocked`` der Hinderungsgrund."""
    kind: str
    customer_id: str | None
    policy_id: str | None = None
    application_id: str | None = None
    trigger_at: str | None = None
    erasable_from: str | None = None
    blocked: str | None = None
    erased: bool = False

    def due(self, today):
        return not self.erased and not self.blocked and self.erasable_from is not None and self.erasable_from <= today


def erasable_from(trigger, years):
    """Volle Jahre nach dem Jahr des Auslösers, also ab dem folgenden 1. Januar."""
    return f"{int(trigger[:4]) + years + 1}-01-01"


def days_before(today, days):
    return str(date.fromisoformat(today) - timedelta(days=days))


def year_cutoff(today):
    """Vor diesem Tag Erfasstes ist nach der Frist für Verträge löschbar."""
    return f"{int(today[:4]) - RULES.contract_years}-01-01"


def _last_day(db, policy_id, members, today):
    """Ende der Zeit dieses Kunden im Vertrag. ``None``, solange sie läuft oder noch bevorsteht."""
    own = [span for span in holders.tenures(db, policy_id) if span["customer_id"] in members]
    if not own:
        return ""  # Nur eine zurückgenommene Übertragung, es zählen die Unterlagen.
    end = own[-1]["to"] or renewals.cover_end(db, policy_id)
    return end if end and end <= today else None


def _last_record(db, policy_id, members):
    marks = ", ".join("?" for _ in members)
    last = db.execute(" UNION ALL ".join(
        f"SELECT MAX(recorded_at) AS recorded_at FROM {table} WHERE policy_id = ? AND customer_id IN ({marks})"
        for table in ("invoices", "payments", "documents")).join(("SELECT MAX(recorded_at) FROM (", ")")),
        (policy_id, *members) * 3).fetchone()[0]
    return business_day(last) if last else ""


def _account(db, policy_id, customer_id, today):
    if customer_id not in holders.parties(db, policy_id, today):
        return Decimal(0), Decimal(0)
    account = payments.account(db, policy_id, today, customer_id)
    return Decimal(account["balance"]), Decimal(account["overdue"])


def _contract(db, root, members, policy_id, today, held):
    if erasure_journal.contract_erased(db, policy_id, members):
        return [Unit("contract", root, policy_id, erased=True, erasable_from=erasure_journal.contract_due(
            db, policy_id, members))]
    end = _last_day(db, policy_id, members, today)
    disputed = disputes.is_open(db, policy_id=policy_id, members=members) or recoveries.is_open(db, policy_id, members)
    balance, overdue = _account(db, policy_id, root, today)
    if end is None:
        units = [Unit("contract", root, policy_id, blocked=RUNNING)]
        cutoff = year_cutoff(today)
        if inventory.count_early(db, inventory.subject(db, members, policy_id), cutoff):
            units.append(Unit("billing", root, policy_id, trigger_at=cutoff, erasable_from=today,
                              blocked=held or (OPEN_AMOUNT if overdue > 0 else OPEN_DISPUTE if disputed else None)))
        return units
    trigger = max(end, _last_record(db, policy_id, members), claims.last_record(db, policy_id, members),
                  conversations.last_record(db, members, policy_id), disputes.last_record(db, policy_id=policy_id, members=members), recoveries.last_record(db, policy_id, members),
                  annuities.last_record(db, policy_id), recourse_journal.last_record(db, policy_id))
    if not trigger:  # Übertragung ohne Unterlagen, etwa eine sofort zurückgenommene.
        trigger = business_day(db.execute("SELECT MAX(recorded_at) FROM policy_changes WHERE policy_id = ?",
                                          (policy_id,)).fetchone()[0])
    still_open = (OPEN_DISPUTE if disputed else OPEN_CLAIM if claims.is_open(db, policy_id, members) else
                  RUNNING_ANNUITY if annuities.running(db, policy_id, today) else OPEN_RECOURSE if recourse_journal.is_open(db, policy_id) else OPEN_AMOUNT if balance else
                  OPEN_CONVERSATION if conversations.is_open(db, members, policy_id) else None)
    return [Unit("contract", root, policy_id, trigger_at=trigger, erasable_from=erasable_from(trigger, RULES.contract_years),
                 blocked=held or still_open)]


def _application(db, root, application_id, held=None):
    trigger = business_day(db.execute("""
        SELECT COALESCE((SELECT MAX(recorded_at) FROM application_decisions WHERE application_id = a.id), a.recorded_at)
        FROM applications a WHERE a.id = ?
    """, (application_id,)).fetchone()[0])
    trigger = max(trigger, disputes.last_record(db, application_id=application_id))
    if disputes.is_open(db, application_id=application_id):
        held = held or OPEN_DISPUTE
    return Unit("application", root, application_id=application_id, trigger_at=trigger, blocked=held,
                erasable_from=erasable_from(trigger, RULES.application_years),
                erased=erasure_journal.application_erased(db, application_id))


def customer_units(db, customer_id, today):
    """Alle Einträge eines Kunden, der Kundendatensatz selbst zuletzt."""
    root = identity.canonical(db, customer_id)
    members = identity.members(db, root)
    held = HOLD if measures.active(db, root, "hold") else None
    units = [unit for policy_id in holders.ever_held(db, members)
             for unit in _contract(db, root, members, policy_id, today, held)]
    marks = ", ".join("?" for _ in members)
    units += [_application(db, root, row[0], held) for row in db.execute(f"""
        SELECT id FROM applications WHERE customer_id IN ({marks})
          AND id NOT IN (SELECT application_id FROM issued_policies) ORDER BY recorded_at, id
    """, members).fetchall()]
    own = [unit for unit in units if unit.kind != "billing"]
    written = conversations.last_record(db, members)  # Allgemeine Anliegen gehören zu keinem Vertrag.
    if own:
        due = None if any(unit.erasable_from is None for unit in own) else max(unit.erasable_from for unit in own)
        if due and written:
            due = max(due, erasable_from(written, RULES.application_years))
        trigger = None
    else:
        trigger = max(written, business_day(db.execute(f"SELECT MAX(recorded_at) FROM customers WHERE id IN ({marks})", members).fetchone()[0]))
        due = erasable_from(trigger, RULES.application_years)
    # Mitfällige Verträge desselben Laufs hindern nicht, sie werden vorher gelöscht.
    waiting = next((unit.blocked or DEPENDENT for unit in own if not unit.erased and not unit.due(today)), None) \
        or (OPEN_CONVERSATION if conversations.is_open(db, members) else OPEN_HIT if sanctions.unresolved(db, members) else None)
    return [*units, Unit("customer", root, trigger_at=trigger, erasable_from=due, blocked=held or waiting,
                         erased=erasure_journal.customer_erased(db, root))]


def all_units(db, today):
    erased = erasure_journal.erased_customers(db)
    roots = sorted({identity.canonical(db, row[0]) for row in db.execute("SELECT id FROM customers").fetchall()} - erased)
    units = [unit for root in roots for unit in customer_units(db, root, today)]
    # Anträge ohne zugeordneten Kunden gehören zu niemandem, enthalten aber Angaben zur Person.
    return units + [_application(db, None, row[0]) for row in db.execute(
        "SELECT id FROM applications WHERE customer_id IS NULL ORDER BY recorded_at, id").fetchall()]


def find(db, item, today):
    """Aktueller Stand zu einem Eintrag der Vorschau."""
    units = (customer_units(db, item["customer_id"], today) if item["customer_id"] else
             [_application(db, None, item["application_id"])])
    return next((unit for unit in units if (unit.kind, unit.policy_id, unit.application_id) ==
                 (item["kind"], item["policy_id"], item["application_id"])), None)
