"""Sachverständige: Auswahl nach Regel, Auftrag aus einer festen Liste von Angaben, Ergebnis und Rechnung."""
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from ...database.clock import effective_date
from ..ai import masking
from ..claims import models

ACTOR = "Sachverständigenregel"
FIELDS = {"property": "Sachschäden", "building": "Gebäude und Räume", "course": "Hergang und Ursache", "medical": "Medizin"}
QUESTIONS = {
    "property": {"repair_cost": "Was kostet eine fachgerechte Reparatur?", "value": "Welchen Wert hatte die Sache unmittelbar vor dem Schaden?", "plausible": "Passt das Schadenbild zum geschilderten Hergang?"},
    "building": {"repair_cost": "Was kostet eine fachgerechte Instandsetzung?", "cause": "Wodurch ist der Schaden entstanden?", "plausible": "Passt das Schadenbild zum geschilderten Hergang?"},
    "course": {"cause": "Wodurch ist der Schaden entstanden?", "plausible": "Ist der geschilderte Hergang technisch möglich?"},
    "medical": {"causal": "Sind die Beeinträchtigungen auf das Ereignis zurückzuführen?", "lasting": "Welche Folgen bleiben voraussichtlich auf Dauer?",
                "earnings": "Wie stark ist die Erwerbsfähigkeit gemindert?", "needs": "Welcher zusätzliche Bedarf besteht, etwa an Pflege?"},
}
RESULTS = {"report": "Gutachten eingegangen", "withdrawn": "Auftrag zurückgezogen"}
FINDINGS = {"supports": "Stützt die Forderung", "partly": "Stützt die Forderung teilweise", "contradicts": "Spricht gegen die Forderung", "open": "Keine klare Antwort"}
STATES = {"commissioned": "Beauftragt", "report": "Gutachten liegt vor", "withdrawn": "Zurückgezogen"}
# Alles, was einen Auftrag verlassen darf. Was hier fehlt, erhält der Sachverständige nicht.
CONTENT = {"commission": "Auftragsnummer", "expert": "Name der beauftragten Stelle", "damage": "Art des Schadens", "occurred_on": "Schadentag", "field": "Fachgebiet",
           "questions": "Fragen", "facts": "Sachverhalt", "documents": "Zahl der beigefügten Unterlagen", "due_on": "Frist", "fee": "Vereinbartes Honorar", "currency": "Währung"}


@dataclass(frozen=True)
class ExpertRules:
    version: str
    max_fee: Decimal
    max_days: int

    def __post_init__(self):
        if not self.version or self.max_fee <= 0 or self.max_days < 1:
            raise ValueError("Die Regel für Sachverständige ist ungültig.")


RULES = ExpertRules("sachverstaendige-demo-v1", Decimal("5000"), 90)


def _words(value):
    return set(re.findall(r"\w{3,}", (value or "").casefold()))


def related(expert, names):
    """Gleicher Name wie bei Kunde oder Geschädigten? Dann kann eine Verbindung bestehen."""
    return any(_words(name) and _words(name) <= _words(expert["name"]) or _words(expert["name"]) and _words(expert["name"]) <= _words(name) for name in names if name)


def choose(experts, field, names, excluded):
    """Zugelassen, passendes Fachgebiet, ohne erkennbare Verbindung, am wenigsten ausgelastet. ``None``, wenn niemand passt."""
    suitable = [item for item in experts if item["admitted"] and item["field"] == field and item["id"] not in excluded and not related(item, names)]
    return min(suitable, key=lambda item: (item["open"], item["last_id"] or 0, item["id"]), default=None)


def read(field, questions, facts, fee, due_on, today, private):
    """``private`` sind Angaben, die im Sachverhalt nicht stehen dürfen, etwa Namen und Anschrift."""
    if field not in tuple(FIELDS):
        raise ValueError("Bitte ein Fachgebiet wählen.")
    if not isinstance(questions, list) or not questions or len(set(map(str, questions))) != len(questions) or any(code not in tuple(QUESTIONS[field]) for code in questions):
        raise ValueError("Bitte mindestens eine Frage aus der Liste des Fachgebiets wählen.")
    facts = models.text(facts, "Der Sachverhalt", models.MAX_DESCRIPTION, required=True)
    if masking.HEALTH.search(facts):
        raise ValueError("Der Sachverhalt enthält vermutlich Gesundheitsangaben. Sie gehören in die Gesundheitsakte. Ein medizinischer Auftrag erhält dort ausgewählte Unterlagen.")
    lowered = facts.casefold()
    if any(re.search(rf"(?<!\w){re.escape(value.casefold())}(?!\w)", lowered) for value in private if value and len(value) > 1) or masking.mask(facts, ()) != facts:
        raise ValueError("Der Sachverhalt nennt Namen, Anschrift, Vertragsnummer oder Kontaktdaten. Für das Gutachten sind sie nicht nötig. Bitte entfernen.")
    amount, due_on = models.amount(fee, "Das Honorar"), effective_date(due_on)
    if amount is None or not 0 < Decimal(amount) <= RULES.max_fee:
        raise ValueError(f"Das Honorar liegt über null und höchstens bei {RULES.max_fee:.2f} EUR.")
    if not today < due_on <= str(date.fromisoformat(today) + timedelta(days=RULES.max_days)):
        raise ValueError(f"Die Frist liegt in der Zukunft, höchstens {RULES.max_days} Tage entfernt.")
    return {"field": field, "questions": questions, "facts": facts, "fee": amount, "due_on": due_on}


def content(number, expert, claim, label, values, documents):
    """Der Auftrag, wie er hinausgeht. Der Aufbau folgt ``CONTENT``."""
    found = {"commission": number, "expert": expert["name"], "damage": label, "occurred_on": claim["occurred_on"], "field": FIELDS[values["field"]],
             "questions": [QUESTIONS[values["field"]][code] for code in values["questions"]], "facts": values["facts"], "documents": documents,
             "due_on": values["due_on"], "fee": values["fee"], "currency": "EUR"}
    if set(found) != set(CONTENT):
        raise ValueError("Der Auftrag enthält nicht freigegebene Angaben.")
    return found


def checksum(found):
    return hashlib.sha256(json.dumps(found, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def listed(db):
    """Alle Sachverständigen mit Zulassung, offenen Aufträgen und letztem Auftrag."""
    return [dict(row, admitted=row["ended_at"] is None, field_label=FIELDS[row["field"]]) for row in db.execute("""
        SELECT e.*, x.reason AS end_reason, x.recorded_at AS ended_at, (SELECT MAX(id) FROM expert_commissions WHERE expert_id = e.id) AS last_id,
               (SELECT COUNT(*) FROM expert_commissions c WHERE c.expert_id = e.id AND NOT EXISTS (SELECT 1 FROM expert_results WHERE commission_id = c.id)) AS open
        FROM experts e LEFT JOIN expert_endings x ON x.expert_id = e.id ORDER BY e.name, e.id""")]


def _described(db, row):
    result = db.execute("SELECT * FROM expert_results WHERE commission_id = ?", (row["id"],)).fetchone()
    current = result["outcome"] if result else "commissioned"
    return dict(row, content=json.loads(row["content"]), state=current, state_label=STATES[current], invoices=[dict(item) for item in db.execute(
        "SELECT * FROM expert_invoices WHERE commission_id = ? ORDER BY rowid", (row["id"],))],
                result=result and dict(result, finding_label=FINDINGS.get(result["finding"])))


_VIEW = """SELECT c.*, e.name AS expert_name, e.field, k.number AS claim_number, i.position FROM expert_commissions c JOIN experts e ON e.id = c.expert_id
    JOIN claims k ON k.id = c.claim_id JOIN claim_items i ON i.id = c.item_id"""


def of_claim(db, claim_id):
    return [_described(db, row) for row in db.execute(f"{_VIEW} WHERE c.claim_id = ? ORDER BY c.id DESC", (claim_id,)).fetchall()]


def find(db, commission_id):
    row = db.execute(f"{_VIEW} WHERE c.id = ?", (commission_id,)).fetchone()
    return row and _described(db, row)


def open_ones(db):
    return [_described(db, row) for row in db.execute(f"{_VIEW} WHERE NOT EXISTS (SELECT 1 FROM expert_results WHERE commission_id = c.id) ORDER BY c.due_on, c.id").fetchall()]


def check_invoice(commission, number, amount, known):
    """``("paid", …)`` bei Übereinstimmung mit dem Auftrag, sonst ``("refused", Grund)``. Eine Kürzung nimmt die Regel nicht vor."""
    if commission["state"] != "report":
        return "refused", "Zum Auftrag liegt noch kein Gutachten vor."
    if known:
        return "refused", "Der Auftrag ist schon bezahlt."
    if Decimal(amount) > Decimal(commission["fee"]):
        return "refused", f"Vereinbart sind {commission['fee']} EUR. Eine höhere Rechnung zahlt die Regel nicht."
    return "paid", "Rechnung stimmt mit Auftrag und Honorar überein."
