"""Verfahren außerhalb des Hauses: Schlichtung, Aufsicht und Klage zu einem Einspruch, die Abwehr einer Klage gegen den Kunden zu einem Schaden
sowie eigene Mahnbescheide und Klagen zu einer Forderungssache.

Stand und Reserve folgen aus den Einträgen.
"""
import json
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from . import letter_journal, letters
from .journal import _insert
from ..readings import journal as reading_journal
from ..customers import identity
from ..policies.periods import next_working_day
from ...database.clock import business_day

KINDS = {"arbitration": "Schlichtung", "supervision": "Aufsichtsbeschwerde", "lawsuit": "Klage des Kunden", "defence": "Klage gegen den Kunden",
         "payment_order": "Mahnbescheid des Versicherers", "recovery": "Klage des Versicherers"}
DISPUTED = ("arbitration", "supervision", "lawsuit")  # Verfahren gegen den Versicherer, sie gehören zu einem Einspruch
OWN = ("payment_order", "recovery")  # Verfahren des Versicherers gegen den Kunden, sie gehören zu einer Forderungssache
_LAWSUITS = ("lawsuit", "defence", "recovery")  # Nur sie haben Instanzen
TOLD_KINDS = {**KINDS, "supervision": "Ihre Beschwerde bei der Aufsicht", "lawsuit": "Ihre Klage", "defence": "Klage gegen Sie",
              "payment_order": "Unser Mahnbescheid gegen Sie", "recovery": "Unsere Klage gegen Sie"}  # Dieselben Arten für den Kunden


@dataclass(frozen=True)
class ProceedingRules:
    version: str
    reserves: tuple[tuple[str, str], ...]  # Pauschale für Kosten je laufendes Verfahren und Instanz
    reminder_days: tuple[int, ...]  # So viele Tage vor einer Frist erinnert der Tageslauf, je Stufe einmal
    near_days: int  # Ab so vielen Tagen vor Ablauf steht eine bestätigte Frist oben
    instances: int = 3
    indemnity_days: int = 14  # Höchstens so lange nach bindender Feststellung dauert die Freistellung (§ 106 VVG)

    def __post_init__(self):
        if not self.version or dict(self.reserves).keys() != KINDS.keys() or any(Decimal(value) < 0 for _, value in self.reserves) \
                or not self.reminder_days or min(self.reminder_days) < 0 or min(self.near_days, self.instances) < 1 or not 1 <= self.indemnity_days <= 14:
            raise ValueError("Regelversion, Reserven je Verfahren, Erinnerungen, positive Grenzen und eine Freistellung binnen 14 Tagen werden benötigt.")

    def reminder(self, due_on, today):
        """Erreichte Stufe der Erinnerung, sonst ``None``."""
        left = (date.fromisoformat(due_on) - date.fromisoformat(today)).days
        return min((step for step in self.reminder_days if left <= step), default=None)

    def is_near(self, due_on, today):
        return due_on <= str(date.fromisoformat(today) + timedelta(days=self.near_days))


RULES = ProceedingRules("proceeding-demo-v3", (("arbitration", "500.00"), ("supervision", "0.00"), ("lawsuit", "3000.00"), ("defence", "3000.00"),
                                                 ("payment_order", "150.00"), ("recovery", "3000.00")), (14, 7, 3, 1, 0), 7)
CURRENCY = "EUR"
OUTCOMES = {"granted": "Kunde hat recht", "partly_granted": "Kunde hat teilweise recht", "rejected": "Kunde hat nicht recht", "settled": "Verglichen",
            "objection": "Von der Aufsicht beanstandet", "no_objection": "Von der Aufsicht nicht beanstandet", "withdrawn": "Vom Kunden zurückgenommen",
            "dismissed": "Ohne Entscheidung in der Sache beendet"}
TOLD = {"granted": "Sie haben recht", "partly_granted": "Sie haben teilweise recht", "rejected": "Ihr Anliegen hatte keinen Erfolg", "settled": "Einigung",
        "objection": "Die Aufsicht hat unser Vorgehen beanstandet", "no_objection": "Die Aufsicht hat unser Vorgehen nicht beanstandet",
        "withdrawn": "Sie haben das Verfahren beendet", "dismissed": "Ohne Entscheidung in der Sache beendet"}  # Dieselben Ergebnisse für den Kunden
# Abwehr: Ergebnis aus Sicht des Anspruchs der geschädigten Person
_DEFENCE = {"upheld": "Anspruch zugesprochen", "partly_upheld": "Anspruch teilweise zugesprochen", "repelled": "Anspruch abgewiesen", "acknowledged": "Anspruch anerkannt",
            "settled": "Verglichen", "withdrawn": "Von der Gegenseite zurückgenommen", "dismissed": OUTCOMES["dismissed"]}
_TOLD_DEFENCE = {"upheld": "Das Gericht gibt der Gegenseite recht", "partly_upheld": "Das Gericht gibt der Gegenseite teilweise recht",
                 "repelled": "Das Gericht weist den Anspruch gegen Sie ab", "acknowledged": "Der Anspruch ist anerkannt", "settled": "Einigung mit der Gegenseite",
                 "withdrawn": "Die Gegenseite hat ihre Klage zurückgenommen", "dismissed": TOLD["dismissed"]}
# Eigene Verfahren: Ergebnis aus Sicht der Forderung des Versicherers
_RECOVERY = {"upheld": "Forderung zugesprochen", "partly_upheld": "Forderung teilweise zugesprochen", "repelled": "Forderung abgewiesen",
             "acknowledged": "Forderung anerkannt", "settled": "Verglichen", "satisfied": "Forderung bezahlt", "withdrawn": "Vom Versicherer zurückgenommen",
             "dismissed": OUTCOMES["dismissed"]}
_PAYMENT_ORDER = {"objected": "Widerspruch eingelegt", "upheld": "Vollstreckungsbescheid erlassen", **{key: _RECOVERY[key] for key in ("satisfied", "withdrawn", "dismissed")}}
_TOLD_RECOVERY = {"upheld": "Das Gericht spricht uns die Forderung zu", "partly_upheld": "Das Gericht spricht uns die Forderung teilweise zu",
                  "repelled": "Das Gericht weist unsere Forderung ab", "acknowledged": "Sie haben die Forderung anerkannt", "settled": "Einigung",
                  "satisfied": "Sie haben die Forderung bezahlt", "withdrawn": "Wir haben das Verfahren beendet", "dismissed": TOLD["dismissed"],
                  "objected": "Sie haben Widerspruch eingelegt"}
_OUTCOMES = {"defence": _DEFENCE, "recovery": _RECOVERY, "payment_order": _PAYMENT_ORDER}
_TOLD = {"defence": _TOLD_DEFENCE, "recovery": _TOLD_RECOVERY, "payment_order": {**_TOLD_RECOVERY, "upheld": "Es gibt einen Vollstreckungsbescheid gegen Sie"}}
PAYING = ("upheld", "partly_upheld", "acknowledged", "settled")  # Ergebnisse mit Betrag in einer Abwehr oder einem eigenen Verfahren
_NOTHING_TO_DO = {"recovery": ("upheld", "acknowledged"), "payment_order": ("upheld",)}  # Wirksam ist hier nichts umzusetzen
RESULTS = {"defence": tuple(_DEFENCE), "recovery": tuple(_RECOVERY), "payment_order": tuple(_PAYMENT_ORDER), "arbitration": ("granted", "partly_granted", "rejected", "settled", "withdrawn", "dismissed"),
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
_DEFENCE_PARTIES = {"customer": "Kunde, geführt vom Versicherer", "claimant": "Geschädigte Person"}
RESERVE_BASES = {"flat": "Pauschale abzüglich erfasster Kosten", "ended": "Verfahren beendet"}
DEADLINE_STATES = {"unconfirmed": "Nicht bestätigt", "confirmed": "Bestätigt", "missed": "Versäumt", "completed": "Erledigt", "cancelled": "Aufgehoben"}
PENDING = ("unconfirmed", "confirmed", "missed")


class UnknownProceeding(ValueError):
    pass


def outcomes(kind):
    return _OUTCOMES.get(kind, OUTCOMES)


def told(kind, outcome):
    """Ergebnis in der Ansprache des Kunden."""
    return _TOLD.get(kind, TOLD).get(outcome)


def parties(kind):
    """Wer ein Rechtsmittel einlegen kann. Nach einem Mahnbescheid klagt der Versicherer nur mit neuer Freigabe."""
    own = {"customer": "Gegner der Forderung"}  # Kunde oder, bei einem Rückgriff, ein Dritter
    return _DEFENCE_PARTIES if kind == "defence" else own if kind == "payment_order" else PARTIES | own if kind == "recovery" else PARTIES


def _nothing_to_do(kind, outcome):
    return outcome in _NOTHING_TO_DO.get(kind, ("rejected", "repelled"))


def ends_at_once(kind, outcome):
    """Ergebnisse, die nichts zu ändern verlangen und keiner Rechtskraft bedürfen."""
    return outcome in ("withdrawn", "dismissed", "no_objection", "satisfied") or kind == "arbitration" and outcome == "rejected"


def bases(kind, outcome):
    """Gründe, aus denen ein Ergebnis wirksam wird. Eine Beanstandung der Aufsicht braucht keinen."""
    if kind == "supervision" or outcome == "objected" or ends_at_once(kind, outcome):
        return ()
    if outcome in ("settled", "acknowledged"):
        return ("accepted",)
    return ("accepted", "binding", "declined") if kind == "arbitration" else ("final",) if kind in OWN or _nothing_to_do(kind, outcome) else ("provisional", "final")


def ends_with(item, basis):
    """Beendet diese Wirksamkeit das Verfahren, weil nichts mehr umzusetzen ist?"""
    return basis == "declined" or basis in ("final", "accepted") and _nothing_to_do(item["kind"], item["outcome"]) or basis == "final" and item["state"] == "provisional"


def _entry(actor, recorded):
    return {"recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}


def create(db, owner, kind, details, actor, recorded, previous=None):
    """``owner`` nennt Einspruch, Schaden oder Forderungssache. ``details`` nennt Stelle, Aktenzeichen, Gegenstand, Eingangstag und wer das Verfahren begonnen hat."""
    proceeding_id, year = str(uuid4()), business_day(recorded)[:4]
    count = db.execute("SELECT COUNT(*) FROM proceedings WHERE number LIKE ?", (f"VER-{year}-%",)).fetchone()[0]
    _insert(db, "proceedings", {
        "id": proceeding_id, "number": f"VER-{year}-{count + 1:06d}", **owner, "kind": kind,
        "instance": previous["instance"] + 1 if previous and previous["kind"] == kind else 1, "previous_id": previous and previous["id"], **details,
        "ruleset": RULES.version, **_entry(actor, recorded)})
    return proceeding_id


def add(db, proceeding_id, kind, actor, recorded, *, ends=False, **values):
    return _insert(db, "proceeding_entries", {"proceeding_id": proceeding_id, "kind": kind, **values, "ends": int(ends), "ruleset": RULES.version,
                                              **_entry(actor, recorded)})


def _last(column, kind, condition=""):
    return f"(SELECT {column} FROM proceeding_entries e WHERE e.proceeding_id = p.id AND e.kind = '{kind}' {condition} ORDER BY id DESC LIMIT 1)"


_STATE = f"""
    SELECT p.id, p.number, p.dispute_id, p.claim_id, p.recovery_id, p.venue, p.residence, p.claimant, p.claimed_amount, p.kind, p.instance, p.previous_id, p.opened_by, p.body, p.subject, p.received_on, p.recorded_by, p.recorded_at,
        COALESCE({_last('content', 'note', "AND e.topic = 'reference'")}, p.reference) AS reference, {_last('assignee', 'assignment')} AS assignee,
        {_last('outcome', 'result')} AS outcome, {_last('occurred_on', 'result')} AS decided_on, {_last('amount', 'result')} AS amount,
        {_last('basis', 'effect')} AS basis, {_last('occurred_on', 'effect')} AS basis_on,
        {_last('id', 'implementation')} AS implementation_id, e.kind AS ended_by, e.recorded_at AS ended_at
    FROM proceedings p LEFT JOIN proceeding_entries e ON e.proceeding_id = p.id AND e.ends = 1
"""


def _label(item, kinds):
    return kinds[item["kind"]] + (f", {item['instance']}. Instanz" if item["kind"] in _LAWSUITS else "")


def _described(row):
    item = dict(row)
    state = ("ended" if item["ended_by"] else "running" if item["outcome"] is None else "effective" if item["outcome"] == "objection"
             else "decided" if item["basis"] is None else "provisional" if item["implementation_id"] else "effective")
    label = "Widerspruch eingelegt, streitiges Verfahren möglich" if item["outcome"] == "objected" and state == "decided" else STATES[state]
    return dict(item, state=state, state_label=label, outcome_label=outcomes(item["kind"]).get(item["outcome"]),
                kind_label=_label(item, KINDS))


def find(db, proceeding_id):
    row = db.execute(f"{_STATE} WHERE p.id = ?", (proceeding_id,)).fetchone() if isinstance(proceeding_id, str) else None
    if row is None:
        raise UnknownProceeding("Verfahren nicht gefunden.")
    return _described(row)


def of_dispute(db, dispute_id):
    return [_described(row) for row in db.execute(f"{_STATE} WHERE p.dispute_id = ? ORDER BY p.number", (dispute_id,))]


def of_claim(db, claim_id):
    """Verfahren, in denen der Versicherer den Kunden zu diesem Schaden verteidigt."""
    return [_described(row) for row in db.execute(f"{_STATE} WHERE p.claim_id = ? ORDER BY p.number", (claim_id,))]


def of_recovery(db, recovery_id):
    """Eigene Verfahren zu dieser Forderungssache, das jüngste zuletzt."""
    return [_described(row) for row in db.execute(f"{_STATE} WHERE p.recovery_id = ? ORDER BY p.number", (recovery_id,))]


def link_amounts(db, proceeding_id, amounts, actor, recorded):
    """``amounts`` nennt je Forderung den eingereichten Betrag."""
    for item_id, amount in amounts.items():
        _insert(db, "proceeding_recovery_items", {"proceeding_id": proceeding_id, "item_id": item_id, "amount": amount, **_entry(actor, recorded)})


def filed_amounts(db, proceeding_id):
    return {item_id: amount for item_id, amount in db.execute(
        "SELECT item_id, amount FROM proceeding_recovery_items WHERE proceeding_id = ? ORDER BY item_id", (proceeding_id,))}


def link_items(db, proceeding_id, item_ids, actor, recorded):
    for item_id in item_ids:
        _insert(db, "proceeding_claim_items", {"proceeding_id": proceeding_id, "item_id": item_id, **_entry(actor, recorded)})


def item_ids(db, proceeding_id):
    return [item_id for (item_id,) in db.execute("SELECT item_id FROM proceeding_claim_items WHERE proceeding_id = ? ORDER BY item_id", (proceeding_id,))]


def defended(db, claim_ids):
    """Je Schaden mit laufender Abwehr die betroffenen Teilschäden."""
    result = {}
    for claim_id, item_id in db.execute("""
        SELECT p.claim_id, i.item_id FROM proceedings p JOIN proceeding_claim_items i ON i.proceeding_id = p.id
        WHERE p.claim_id IN (SELECT value FROM json_each(?)) AND NOT EXISTS (SELECT 1 FROM proceeding_entries e WHERE e.proceeding_id = p.id AND e.ends = 1)
    """, (json.dumps(list(claim_ids)),)):
        result.setdefault(claim_id, set()).add(item_id)
    return result


def last_defence_end(db, claim_ids):
    """Zeitpunkt, zu dem zuletzt eine Klage gegen den Kunden zu Ende ging oder ihr Urteil rechtskräftig wurde."""
    return db.execute("""
        SELECT MAX(e.recorded_at) FROM proceeding_entries e JOIN proceedings p ON p.id = e.proceeding_id
        WHERE (e.ends = 1 OR e.basis = 'final') AND p.claim_id IN (SELECT value FROM json_each(?))
    """, (json.dumps(list(claim_ids)),)).fetchone()[0]


def defences(db):
    """Laufende Abwehren und beendete, aus denen eine Leistung folgte."""
    return [_described(row) for row in db.execute(f"""{_STATE} WHERE p.claim_id IS NOT NULL AND (e.id IS NULL OR e.kind <> 'appeal' AND EXISTS (
        SELECT 1 FROM proceeding_entries r WHERE r.proceeding_id = p.id AND r.amount IS NOT NULL)) ORDER BY p.number""")]


def last_claim_record(db, claim_ids):
    """Letzter Eintrag zu einer Abwehr dieser Schäden."""
    own = "SELECT id FROM proceedings WHERE claim_id IN (SELECT value FROM json_each(:claims))"
    return db.execute(f"""
        SELECT MAX(recorded_at) FROM (SELECT recorded_at FROM proceedings WHERE id IN ({own})
            UNION ALL SELECT recorded_at FROM proceeding_entries WHERE proceeding_id IN ({own})
            UNION ALL SELECT recorded_at FROM proceeding_costs WHERE proceeding_id IN ({own}))
    """, {"claims": json.dumps(list(claim_ids))}).fetchone()[0] or ""


def _assignees(rows):
    return {name for (name,) in rows if name}


def defenders(db, claim_id):
    """Zuletzt Zuständige für die Abwehr zu diesem Schaden, auch nach ihrem Ende."""
    return {item["assignee"] for item in of_claim(db, claim_id)} - {None} if claim_id else set()


def _running_against(db, customer_id, condition):
    """Zuständige laufender Verfahren, deren Akte zu diesem Kunden gehört."""
    members = json.dumps(list(identity.members(db, customer_id)))
    return {item["assignee"] for item in running(db) if db.execute(condition, (item["id"], members)).fetchone()} - {None}


_DEFENDING = "SELECT 1 FROM proceedings p JOIN claims c ON c.id = p.claim_id WHERE p.id = ? AND c.customer_id IN (SELECT value FROM json_each(?))"
_SUING = "SELECT 1 FROM proceedings p JOIN recoveries r ON r.id = p.recovery_id WHERE p.id = ? AND r.recourse_id IS NULL AND r.customer_id IN (SELECT value FROM json_each(?))"


def opposing(db, item):
    """Wer für die Gegenseite zuständig ist: beim Streit mit dem Kunden die Verteidigung zum selben Schaden und umgekehrt.

    Wer den Kunden zurzeit gegen Geschädigte verteidigt, klagt auch zu keiner anderen Sache gegen ihn, und umgekehrt.
    """
    if item.get("recovery_id"):
        customer, recourse = db.execute("SELECT customer_id, recourse_id FROM recoveries WHERE id = ?", (item["recovery_id"],)).fetchone()
        return set() if recourse else _running_against(db, customer, _DEFENDING)  # Ein Rückgriff richtet sich nicht gegen den Kunden.
    if item["claim_id"] is None:
        return defenders(db, db.execute("SELECT claim_id FROM disputes WHERE id = ?", (item["dispute_id"],)).fetchone()[0])
    last = "(SELECT assignee FROM {table} WHERE {key} = d.id AND kind = 'assignment' ORDER BY id DESC LIMIT 1)"
    disputes = db.execute(f"SELECT {last.format(table='dispute_entries', key='dispute_id')} FROM disputes d WHERE d.claim_id = ?", (item["claim_id"],))
    against = db.execute(f"""SELECT {last.format(table='proceeding_entries', key='proceeding_id')} FROM proceedings d
        WHERE d.dispute_id IN (SELECT id FROM disputes WHERE claim_id = ?)""", (item["claim_id"],))
    customer = db.execute("SELECT customer_id FROM claims WHERE id = ?", (item["claim_id"],)).fetchone()[0]
    return _assignees(disputes) | _assignees(against) | _running_against(db, customer, _SUING)


def running(db):
    """Alle nicht beendeten Verfahren."""
    return [_described(row) for row in db.execute(f"{_STATE} WHERE e.id IS NULL ORDER BY p.number")]


def entries(db, proceeding_id):
    return [dict(row) for row in db.execute("""
        SELECT id, kind, topic, content, occurred_on, assignee, outcome, amount, basis, remedy, ends, recorded_by, recorded_at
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


def require_ready_to_end(db, proceeding_id, today):
    pending = [entry["label"] for entry in deadlines(db, proceeding_id, today) if entry["state"] in PENDING]
    if pending:
        raise ValueError(f"Bitte zuerst diese Fristen erledigen oder aufheben: {', '.join(pending)}.")
    if unread := letter_journal.open_letters(db, proceeding_id):
        raise ValueError(f"Bitte zuerst die Prüfung dieser Schreiben abschließen: {', '.join(letter['sender'] for letter in unread)}.")


# Schreiben

def _letter_due(db, letter):
    """Zu prüfen bis zum nächsten Werktag, früher, wenn eine mögliche Frist eher endet."""
    due = str(next_working_day(date.fromisoformat(letter["received_on"]) + timedelta(days=1)))
    return min((due, *(item["due_on"] for item in letter_journal.pending(db, letter) if item["due_on"])))


def letters_for_staff(db, proceeding_id):
    """Schreiben mit ihren möglichen Fristen, dem Vorschlag der KI und dem Stand der Prüfung."""
    result = []
    for letter in letter_journal.of_proceeding(db, proceeding_id):
        cut = lambda item: letter["content"][item["start"]:item["start"] + item["length"]]
        found = [{"id": item["id"], "code": item["code"], "code_label": letters.CODES[item["code"]], "due_on": item["due_on"], "start": item["start"], "length": item["length"],
                  "quote": cut(item), "needs_check": item["needs_check"], "check": item["check"] and dict(item["check"], outcome_label=letters.CHECKS[item["check"]["outcome"]]),
                  "proposal": item["proposal"] and {"kind": letters.CODES[item["proposal"]["code"]], "label": item["proposal"]["label"], "confidence": letters.CONFIDENCE[item["proposal"]["confidence"]]}}
                 for item in letter_journal.findings(db, letter)]
        named, runs = letter_journal.reference(db, letter["id"]), reading_journal.runs(db, "letter_id", letter["id"])
        last = next((run for run in runs if run["outcome"]), None)
        result.append({name: letter[name] for name in ("id", "sender", "received_on", "served_on", "content", "recorded_by", "recorded_at")} | {
            "findings": found, "pending": sum(item["needs_check"] and not item["check"] for item in found), "reference": named and cut(named), "closed": letter_journal.closed(db, letter["id"]),
            "reading": any(run["outcome"] is None for run in runs), "obstacle": "Der Text kann Angaben zur Gesundheit enthalten. Diese liest keine KI." if letters.health_hint(letter["content"]) else "",
            "run": last and {"model": last["model"], "outcome": last["outcome"], "outcome_label": reading_journal.OUTCOMES[last["outcome"]], "detail": last["detail"]}})
    return result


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
            "kind_label": told_kind(item), "outcome_label": told(item["kind"], item["outcome"]),
            **({"claimed_amount": item["claimed_amount"], "amount": item["amount"]} if item["kind"] in OWN else {})}


def for_staff(db, item, today):
    spent = costs(db, item["id"])
    actions = {"results": {key: outcomes(item["kind"])[key] for key in RESULTS[item["kind"]]} if item["state"] in ("running", "decided") else {},
               "bases": {key: BASES[key] for key in _next_bases(item)}, "can_implement": item["state"] == "effective",
               "can_appeal": can_appeal(item), "parties": parties(item["kind"]), "needs_amount": needs_amount(item["kind"]), "indemnify_by": indemnify_by(item)}
    history = [dict(entry, outcome_label=outcomes(item["kind"]).get(entry["outcome"])) for entry in entries(db, item["id"])]
    return dict(item, entries=history, item_ids=item_ids(db, item["id"]), deadlines=deadlines(db, item["id"], today), letters=letters_for_staff(db, item["id"]), costs=spent, cost_total=total(spent),
                reserves=reserves(db, item["id"]), basis_label=BASES.get(item["basis"]), reversal=_needs_reversal(db, item), **actions)


def needs_amount(kind):
    """Ergebnisse, zu denen jemand den Betrag nennt. Voll zugesprochen ist immer der eingereichte Betrag."""
    return PAYING if kind == "defence" else ("partly_upheld", "settled") if kind == "recovery" else ()


def labels(kinds):
    """Bezeichnungen für die Eingabe, ``kinds`` sind die hier möglichen Arten."""
    return {"kinds": {kind: KINDS[kind] for kind in kinds}, "notes": NOTES, "costs": COSTS, "bases": BASES}


def indemnify_by(item):
    """Letzter Tag der Freistellung nach einem bindend festgestellten Anspruch der geschädigten Person."""
    if item["kind"] != "defence" or item["amount"] is None or item["basis"] not in ("accepted", "final"):
        return None
    return str(date.fromisoformat(item["basis_on"]) + timedelta(days=RULES.indemnity_days))


def _next_bases(item):
    """Heute mögliche Einträge zur Wirksamkeit. Auf eine vorläufige Vollstreckbarkeit folgt noch die Rechtskraft."""
    if item["state"] == "decided":
        return bases(item["kind"], item["outcome"])
    return ("final",) if item["basis"] == "provisional" and item["state"] in ("effective", "provisional") else ()


def may_take_effect(item, basis):
    return basis in _next_bases(item)


def can_appeal(item):
    """Nur gegen eine Entscheidung des Gerichts, die noch nicht rechtskräftig ist.

    Aus einem Mahnbescheid wird nach Widerspruch oder Einspruch auf Betreiben des Kunden eine Klage.
    """
    return (item["kind"] in _LAWSUITS and item["instance"] < RULES.instances
            and item["outcome"] in ("granted", "partly_granted", "rejected", "upheld", "partly_upheld", "repelled")
            and item["state"] in ("decided", "effective", "provisional") and item["basis"] != "final"
            or item["kind"] == "payment_order" and item["state"] == "decided")


def _needs_reversal(db, item):
    """Eine frühere Instanz war schon umgesetzt und die spätere entschied anders. Den Ausgleich veranlasst ein Mensch."""
    if item["kind"] in OWN or item["kind"] == "defence" and item["outcome"] in PAYING:
        return False  # Eigene Ergebnisse werden erst rechtskräftig umgesetzt. In der Abwehr gilt: Eine neue Schadenentscheidung ersetzt die frühere und gleicht den Betrag aus.
    earlier, seen = item, False
    while earlier["previous_id"]:
        earlier = find(db, earlier["previous_id"])
        seen = seen or bool(earlier["implementation_id"]) and earlier["outcome"] != item["outcome"]
    return seen and item["outcome"] is not None


def alerts(db, items, today):
    """Fristen und ungeprüfte Schreiben je Einspruch, Schaden oder Forderungssache, die Aufmerksamkeit brauchen, das Dringendste zuerst."""
    result = {}
    for item in items:
        owner = item["dispute_id"] or item["claim_id"] or item["recovery_id"]
        for deadline in deadlines(db, item["id"], today):
            if deadline["alert"]:
                result.setdefault(owner, []).append({key: deadline[key] for key in ("label", "due_on", "state", "state_label", "overdue")})
        for letter in letter_journal.open_letters(db, item["id"]):
            due = _letter_due(db, letter)
            result.setdefault(owner, []).append({"label": f"Schreiben von {letter['sender']}", "due_on": due, "state": "unread", "state_label": "Fristen nicht geprüft", "overdue": due < today})
    return {key: sorted(found, key=lambda entry: entry["due_on"]) for key, found in result.items()}

