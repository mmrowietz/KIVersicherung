"""Verfahren außerhalb des Hauses zu einem Einspruch: Schlichtung, Aufsicht und Klage. Stand und Reserve folgen aus den Einträgen."""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from .journal import _insert
from ...database.clock import business_day

KINDS = {"arbitration": "Schlichtung", "supervision": "Aufsichtsbeschwerde", "lawsuit": "Klage des Kunden"}
TOLD_KINDS = {**KINDS, "supervision": "Ihre Beschwerde bei der Aufsicht", "lawsuit": "Ihre Klage"}  # Dieselben Arten für den Kunden


@dataclass(frozen=True)
class ProceedingRules:
    version: str
    reserves: tuple[tuple[str, str], ...]  # Pauschale für Kosten je laufendes Verfahren und Instanz
    reminder_days: tuple[int, ...]  # So viele Tage vor einer Frist erinnert der Tageslauf, je Stufe einmal
    near_days: int  # Ab so vielen Tagen vor Ablauf steht eine bestätigte Frist oben
    instances: int = 3

    def __post_init__(self):
        if not self.version or dict(self.reserves).keys() != KINDS.keys() or any(Decimal(value) < 0 for _, value in self.reserves) \
                or not self.reminder_days or min(self.reminder_days) < 0 or min(self.near_days, self.instances) < 1:
            raise ValueError("Regelversion, Reserven je Verfahren, Erinnerungen und positive Grenzen werden benötigt.")

    def reminder(self, due_on, today):
        """Erreichte Stufe der Erinnerung, sonst ``None``."""
        left = (date.fromisoformat(due_on) - date.fromisoformat(today)).days
        return min((step for step in self.reminder_days if left <= step), default=None)

    def is_near(self, due_on, today):
        return due_on <= str(date.fromisoformat(today) + timedelta(days=self.near_days))


RULES = ProceedingRules("proceeding-demo-v1", (("arbitration", "500.00"), ("supervision", "0.00"), ("lawsuit", "3000.00")), (14, 7, 3, 1, 0), 7)
CURRENCY = "EUR"
OUTCOMES = {"granted": "Kunde hat recht", "partly_granted": "Kunde hat teilweise recht", "rejected": "Kunde hat nicht recht", "settled": "Verglichen",
            "objection": "Von der Aufsicht beanstandet", "no_objection": "Von der Aufsicht nicht beanstandet", "withdrawn": "Vom Kunden zurückgenommen",
            "dismissed": "Ohne Entscheidung in der Sache beendet"}
TOLD = {"granted": "Sie haben recht", "partly_granted": "Sie haben teilweise recht", "rejected": "Ihr Anliegen hatte keinen Erfolg", "settled": "Einigung",
        "objection": "Die Aufsicht hat unser Vorgehen beanstandet", "no_objection": "Die Aufsicht hat unser Vorgehen nicht beanstandet",
        "withdrawn": "Sie haben das Verfahren beendet", "dismissed": "Ohne Entscheidung in der Sache beendet"}  # Dieselben Ergebnisse für den Kunden
RESULTS = {"arbitration": ("granted", "partly_granted", "rejected", "settled", "withdrawn", "dismissed"),
           "supervision": ("objection", "no_objection", "withdrawn", "dismissed"),
           "lawsuit": ("granted", "partly_granted", "rejected", "settled", "withdrawn", "dismissed")}
BASES = {"accepted": "Von beiden Seiten angenommen", "declined": "Nicht angenommen", "binding": "Für den Versicherer bindend",
         "provisional": "Vorläufig vollstreckbar", "final": "Rechtskräftig"}
STATES = {"running": "Läuft", "decided": "Entscheidung liegt vor, noch nicht wirksam", "effective": "Umsetzung nötig",
          "provisional": "Vorläufig umgesetzt, noch nicht rechtskräftig", "ended": "Beendet"}
NOTES = {"statement": "Stellungnahme oder Schriftsatz", "mandate": "Anwalt beauftragt", "hearing": "Termin", "evidence": "Beweis oder Gutachten",
         "reference": "Neues Aktenzeichen", "other": "Sonstiges"}
COSTS = {"court": "Gerichtskosten", "own_lawyer": "Eigener Anwalt", "opponent": "Kosten der Gegenseite", "expert": "Gutachten",
         "arbitration": "Entgelt der Schlichtungsstelle", "other": "Sonstiges", "reimbursement": "Erstattung oder Berichtigung"}
PARTIES = {"customer": "Kunde", "insurer": "Versicherer"}
RESERVE_BASES = {"flat": "Pauschale abzüglich erfasster Kosten", "ended": "Verfahren beendet"}
DEADLINE_STATES = {"unconfirmed": "Nicht bestätigt", "confirmed": "Bestätigt", "missed": "Versäumt", "completed": "Erledigt", "cancelled": "Aufgehoben"}
PENDING = ("unconfirmed", "confirmed", "missed")


class UnknownProceeding(ValueError):
    pass


def ends_at_once(kind, outcome):
    """Ergebnisse, die nichts zu ändern verlangen und keiner Rechtskraft bedürfen."""
    return outcome in ("withdrawn", "dismissed", "no_objection") or kind == "arbitration" and outcome == "rejected"


def bases(kind, outcome):
    """Gründe, aus denen ein Ergebnis wirksam wird. Eine Beanstandung der Aufsicht braucht keinen."""
    if kind == "supervision" or ends_at_once(kind, outcome):
        return ()
    if outcome == "settled":
        return ("accepted",)
    return ("accepted", "binding", "declined") if kind == "arbitration" else ("final",) if outcome == "rejected" else ("provisional", "final")


def _entry(actor, recorded):
    return {"recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}


def create(db, dispute_id, kind, details, actor, recorded, previous=None):
    """``details`` nennt Stelle, Aktenzeichen, Gegenstand, Eingangstag und wer das Verfahren begonnen hat."""
    proceeding_id, year = str(uuid4()), business_day(recorded)[:4]
    count = db.execute("SELECT COUNT(*) FROM proceedings WHERE number LIKE ?", (f"VER-{year}-%",)).fetchone()[0]
    _insert(db, "proceedings", {
        "id": proceeding_id, "number": f"VER-{year}-{count + 1:06d}", "dispute_id": dispute_id, "kind": kind,
        "instance": previous["instance"] + 1 if previous else 1, "previous_id": previous and previous["id"], **details,
        "ruleset": RULES.version, **_entry(actor, recorded)})
    return proceeding_id


def add(db, proceeding_id, kind, actor, recorded, *, ends=False, **values):
    return _insert(db, "proceeding_entries", {"proceeding_id": proceeding_id, "kind": kind, **values, "ends": int(ends), "ruleset": RULES.version,
                                              **_entry(actor, recorded)})


def _last(column, kind, condition=""):
    return f"(SELECT {column} FROM proceeding_entries e WHERE e.proceeding_id = p.id AND e.kind = '{kind}' {condition} ORDER BY id DESC LIMIT 1)"


_STATE = f"""
    SELECT p.id, p.number, p.dispute_id, p.kind, p.instance, p.previous_id, p.opened_by, p.body, p.subject, p.received_on, p.recorded_by, p.recorded_at,
        COALESCE({_last('content', 'note', "AND e.topic = 'reference'")}, p.reference) AS reference, {_last('assignee', 'assignment')} AS assignee,
        {_last('outcome', 'result')} AS outcome, {_last('occurred_on', 'result')} AS decided_on, {_last('basis', 'effect')} AS basis,
        {_last('id', 'implementation')} AS implementation_id, e.kind AS ended_by, e.recorded_at AS ended_at
    FROM proceedings p LEFT JOIN proceeding_entries e ON e.proceeding_id = p.id AND e.ends = 1
"""


def _label(item, kinds):
    return kinds[item["kind"]] + (f", {item['instance']}. Instanz" if item["kind"] == "lawsuit" else "")


def _described(row):
    item = dict(row)
    state = ("ended" if item["ended_by"] else "running" if item["outcome"] is None else "effective" if item["outcome"] == "objection"
             else "decided" if item["basis"] is None else "provisional" if item["implementation_id"] else "effective")
    return dict(item, state=state, state_label=STATES[state], outcome_label=OUTCOMES.get(item["outcome"]),
                kind_label=_label(item, KINDS))


def find(db, proceeding_id):
    row = db.execute(f"{_STATE} WHERE p.id = ?", (proceeding_id,)).fetchone() if isinstance(proceeding_id, str) else None
    if row is None:
        raise UnknownProceeding("Verfahren nicht gefunden.")
    return _described(row)


def of_dispute(db, dispute_id):
    return [_described(row) for row in db.execute(f"{_STATE} WHERE p.dispute_id = ? ORDER BY p.number", (dispute_id,))]


def running(db):
    """Alle nicht beendeten Verfahren."""
    return [_described(row) for row in db.execute(f"{_STATE} WHERE e.id IS NULL ORDER BY p.number")]


def entries(db, proceeding_id):
    return [dict(row) for row in db.execute("""
        SELECT id, kind, topic, content, occurred_on, assignee, outcome, basis, remedy, ends, recorded_by, recorded_at
        FROM proceeding_entries WHERE proceeding_id = ? ORDER BY id""", (proceeding_id,))]


def least_busy(db, staff):
    """Person mit den wenigsten laufenden Verfahren, bei Gleichstand nach dem Alphabet."""
    load = [item["assignee"] for item in running(db)]
    return min(staff, key=lambda name: (load.count(name), name), default=None)


# Fristen

def add_deadline(db, proceeding_id, label, due_on, source, actor, recorded):
    return _insert(db, "proceeding_deadlines", {"proceeding_id": proceeding_id, "label": label, "due_on": due_on, "source": source,
                                                "ruleset": RULES.version, **_entry(actor, recorded)})


def add_deadline_entry(db, deadline_id, kind, actor, recorded, **values):
    return _insert(db, "proceeding_deadline_entries", {"deadline_id": deadline_id, "kind": kind, **values, "ruleset": RULES.version, **_entry(actor, recorded)})


def _deadline(db, row, today):
    steps = [dict(step) for step in db.execute("""SELECT id, kind, content, occurred_on, days, recorded_by, recorded_at
        FROM proceeding_deadline_entries WHERE deadline_id = ? ORDER BY id""", (row["id"],))]
    kinds = [step["kind"] for step in steps]
    state = next((state for kind, state in (("completion", "completed"), ("cancellation", "cancelled"), ("missed", "missed"), ("confirmation", "confirmed"))
                  if kind in kinds), "unconfirmed")
    overdue = state in PENDING and row["due_on"] < today
    return dict(row, state=state, state_label=DEADLINE_STATES[state], overdue=overdue, late="missed" in kinds, entries=steps,
                alert=state in ("unconfirmed", "missed") or overdue or state == "confirmed" and RULES.is_near(row["due_on"], today))


def deadlines(db, proceeding_id, today):
    return [_deadline(db, row, today) for row in db.execute("""
        SELECT id, proceeding_id, label, due_on, source, recorded_by, recorded_at FROM proceeding_deadlines
        WHERE proceeding_id = ? ORDER BY due_on, id""", (proceeding_id,)).fetchall()]


def find_deadline(db, deadline_id, today):
    row = db.execute("SELECT id, proceeding_id, label, due_on, source, recorded_by, recorded_at FROM proceeding_deadlines WHERE id = ?",
                     (deadline_id,)).fetchone() if isinstance(deadline_id, int) else None
    if row is None:
        raise UnknownProceeding("Frist nicht gefunden.")
    return _deadline(db, row, today)


# Kosten und Reserve

def add_cost(db, proceeding_id, kind, amount, incurred_on, description, actor, recorded):
    return _insert(db, "proceeding_costs", {"proceeding_id": proceeding_id, "kind": kind, "amount": amount, "currency": CURRENCY,
                                            "incurred_on": incurred_on, "description": description, **_entry(actor, recorded)})


def costs(db, proceeding_id):
    return [dict(row, kind_label=COSTS[row["kind"]]) for row in db.execute("""
        SELECT id, kind, amount, currency, incurred_on, description, recorded_by, recorded_at FROM proceeding_costs
        WHERE proceeding_id = ? ORDER BY incurred_on, id""", (proceeding_id,))]


def total(entries):
    return str(sum((-Decimal(item["amount"]) if item["kind"] == "reimbursement" else Decimal(item["amount"]) for item in entries), Decimal("0.00")))


def reserves(db, proceeding_id):
    return [dict(row, basis_label=RESERVE_BASES[row["basis"]]) for row in db.execute(
        "SELECT amount, currency, basis, ruleset, recorded_at FROM proceeding_reserves WHERE proceeding_id = ? ORDER BY id", (proceeding_id,))]


def update_reserve(db, proceeding_id, recorded):
    """Speichert die Reserve, wenn sie sich ändert."""
    item, known = find(db, proceeding_id), reserves(db, proceeding_id)
    basis = "ended" if item["state"] == "ended" else "flat"
    open_part = Decimal(dict(RULES.reserves)[item["kind"]]) - max(Decimal(total(costs(db, proceeding_id))), Decimal(0))
    amount = str(max(open_part, Decimal("0.00")) if basis == "flat" else Decimal("0.00"))
    if not known or (known[-1]["amount"], known[-1]["basis"]) != (amount, basis):
        _insert(db, "proceeding_reserves", {"proceeding_id": proceeding_id, "amount": amount, "currency": CURRENCY, "basis": basis,
                                            "ruleset": RULES.version, "recorded_at": recorded, "effective_at": business_day(recorded)})


# Ansichten

def told_kind(item):
    return _label(item, TOLD_KINDS)


def for_customer(item):
    """Was der Kunde ohnehin weiß. Notizen, Fristen, Kosten und zuständige Person bleiben intern."""
    return {**{key: item[key] for key in ("number", "body", "reference", "received_on", "state", "decided_on")},
            "kind_label": told_kind(item), "outcome_label": TOLD.get(item["outcome"])}


def for_staff(db, item, today):
    spent = costs(db, item["id"])
    actions = {"results": {key: OUTCOMES[key] for key in RESULTS[item["kind"]]} if item["state"] in ("running", "decided") else {},
               "bases": {key: BASES[key] for key in _next_bases(item)}, "can_implement": item["state"] == "effective",
               "can_appeal": can_appeal(item)}
    return dict(item, entries=entries(db, item["id"]), deadlines=deadlines(db, item["id"], today), costs=spent, cost_total=total(spent),
                reserves=reserves(db, item["id"]), basis_label=BASES.get(item["basis"]), reversal=_needs_reversal(db, item), **actions)


def _next_bases(item):
    """Heute mögliche Einträge zur Wirksamkeit. Auf eine vorläufige Vollstreckbarkeit folgt noch die Rechtskraft."""
    if item["state"] == "decided":
        return bases(item["kind"], item["outcome"])
    return ("final",) if item["basis"] == "provisional" and item["state"] in ("effective", "provisional") else ()


def may_take_effect(item, basis):
    return basis in _next_bases(item)


def can_appeal(item):
    """Nur gegen eine Entscheidung des Gerichts, die noch nicht rechtskräftig ist."""
    return (item["kind"] == "lawsuit" and item["instance"] < RULES.instances and item["outcome"] in ("granted", "partly_granted", "rejected")
            and item["state"] in ("decided", "effective", "provisional") and item["basis"] != "final")


def _needs_reversal(db, item):
    """Eine frühere Instanz war schon umgesetzt und die spätere entschied anders. Den Ausgleich veranlasst ein Mensch."""
    earlier, seen = item, False
    while earlier["previous_id"]:
        earlier = find(db, earlier["previous_id"])
        seen = seen or bool(earlier["implementation_id"]) and earlier["outcome"] != item["outcome"]
    return seen and item["outcome"] is not None


def alerts(db, items, today):
    """Fristen je Einspruch, die Aufmerksamkeit brauchen, die dringendste zuerst."""
    result = {}
    for item in items:
        for deadline in deadlines(db, item["id"], today):
            if deadline["alert"]:
                result.setdefault(item["dispute_id"], []).append({key: deadline[key] for key in ("label", "due_on", "state", "state_label", "overdue")})
    return {key: sorted(found, key=lambda entry: entry["due_on"]) for key, found in result.items()}

