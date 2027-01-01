"""Bestätigung des Kunden zu Hergang, Verantwortung und Forderung: Eingaben, Hinweistext und Protokoll. Die neueste gilt, frühere bleiben erhalten."""
import hashlib
import json
import re
from dataclasses import dataclass
from decimal import Decimal

from . import models, payments
from ...database.clock import business_day

NOTICE_VERSION = "forderung-hinweis-v1"
NOTICE = (
    "Diese Angaben sind freiwillig. Mit ihnen können wir Ihren Schaden schneller bearbeiten. Ohne sie prüft eine Person, das hat keine Nachteile für Ihren Anspruch.",
    "Eindeutige kleine Sachschäden kann eine feste Regel voll zusagen. Sie ist keine KI. Sie lehnt nie ab und kürzt nie. Alles andere entscheidet eine Person.",
    "Wir vergleichen den Beleg, die Rechnungsnummer und den Schadentag mit anderen Schäden. Stimmt etwas überein, prüft eine Person den Schaden.",
)
LIABILITY = {"accepted": "Ja, der Schaden geht auf mich oder eine mitversicherte Person zurück", "disputed": "Nein, ich halte die Forderung für unberechtigt"}
CHILD = {"no": "Nein", "yes": "Ja", "unknown": "Das weiß ich nicht"}
_FIELDS = {"items", "recipient", "course_confirmed", "liability", "child", "notice_version"}
_ITEM_FIELDS = {"position", "assessment_id", "amount", "invoice_number", "issuer", "attachment_id"}


@dataclass(frozen=True)
class DemandItem:
    position: int
    assessment_id: int
    amount: str
    invoice_number: str
    issuer: str
    attachment_id: str

    @classmethod
    def read(cls, values):
        if not isinstance(values, dict) or set(values) != _ITEM_FIELDS:
            raise ValueError("Jede Forderung benötigt Teilschaden, Betrag, Rechnungsnummer, Aussteller und Beleg.")
        if type(values["position"]) is not int or type(values["assessment_id"]) is not int:
            raise ValueError("Teilschaden und Deckungsprüfung werden als Nummer angegeben.")
        amount = models.amount(values["amount"], "Der Betrag")
        if amount is None or Decimal(amount) <= 0:
            raise ValueError("Die Forderung muss über null liegen.")
        number, issuer = (models.text(values[key], label, models.MAX_SHORT, required=True) for key, label in (
            ("invoice_number", "Die Rechnungsnummer"), ("issuer", "Der Aussteller der Rechnung")))
        if not _plain(number):
            raise ValueError("Die Rechnungsnummer benötigt Buchstaben oder Ziffern.")
        return cls(values["position"], values["assessment_id"], amount, number, issuer, models.text(values["attachment_id"], "Der Beleg", models.MAX_SHORT, required=True))


@dataclass(frozen=True)
class Demand:
    items: tuple[DemandItem, ...]
    recipient: str
    recipient_name: str | None
    liability: str
    child: str

    @classmethod
    def read(cls, values):
        if not isinstance(values, dict) or not _FIELDS <= set(values) <= _FIELDS | {"recipient_name"}:
            raise ValueError("Bitte Hergang, Verantwortung, Empfänger und Forderung angeben.")
        if values["notice_version"] != NOTICE_VERSION:
            raise ValueError("Der Hinweistext hat sich geändert. Bitte die Seite neu laden und den Text erneut lesen.")
        if values["course_confirmed"] is not True:
            raise ValueError("Bitte bestätigen Sie den Hergang. Stimmt etwas nicht, ergänzen Sie zuerst Ihre Angaben.")
        for key, known, label in (("liability", LIABILITY, "ob Sie verantwortlich sind"), ("child", CHILD, "ob ein Kind beteiligt war")):
            if not isinstance(values[key], str) or values[key] not in known:
                raise ValueError(f"Bitte angeben, {label}.")
        if not isinstance(values["items"], list) or not 1 <= len(values["items"]) <= models.MAX_ITEMS:
            raise ValueError("Bitte zu jedem Teilschaden eine Forderung angeben.")
        items = tuple(DemandItem.read(item) for item in values["items"])
        target = payments.recipient(values["recipient"], values.get("recipient_name"))
        return cls(items, target["recipient"], target["recipient_name"], values["liability"], values["child"])


def check(demand, claim, files):
    """``files`` sind die Dateien des Kunden zu diesem Schaden. Ob sie schon geprüft sind, zählt erst bei der Regel."""
    if [item["position"] for item in claim["items"]] != sorted(entry.position for entry in demand.items):
        raise ValueError("Bitte zu jedem Teilschaden genau eine Forderung angeben.")
    for entry in demand.items:
        if claim["items"][entry.position - 1]["assessment_id"] != entry.assessment_id:
            raise ValueError(f"Teilschaden Nr. {entry.position} wurde inzwischen neu geprüft. Bitte den Schaden neu öffnen.")
        if files.get(entry.attachment_id) in (None, "blocked"):
            raise ValueError(f"Bitte für Teilschaden Nr. {entry.position} eine Datei auswählen, die Sie zu diesem Schaden hochgeladen haben.")


def _plain(text):
    return re.sub(r"[\W_]+", "", text).casefold()


def invoice_key(number, issuer):
    """Vergleichswert ohne Leerzeichen, Satzzeichen und Großschreibung."""
    return hashlib.sha256(f"{_plain(issuer)}:{_plain(number)}".encode()).hexdigest()


def _insert(db, table, values, actor, recorded):
    values = {**values, "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


def record(db, claim, demand, actor, recorded):
    number = _insert(db, "claim_demands", {"claim_id": claim["id"], "recipient": demand.recipient, "recipient_name": demand.recipient_name, "course_confirmed": 1,
                                           "liability": demand.liability, "child": demand.child, "notice_version": NOTICE_VERSION}, actor, recorded)
    for entry in demand.items:
        item = claim["items"][entry.position - 1]
        _insert(db, "claim_demand_items", {
            "demand_id": number, "item_id": item["id"], "assessment_id": entry.assessment_id, "amount": entry.amount, "currency": item["currency"],
            "invoice_number": entry.invoice_number, "issuer": entry.issuer, "invoice_key": invoice_key(entry.invoice_number, entry.issuer),
            "attachment_id": entry.attachment_id}, actor, recorded)
    return number


def of_claim(db, claim_id):
    """Alle Bestätigungen, die neueste zuletzt."""
    result = [dict(row, items=[]) for row in db.execute(
        "SELECT id, recipient, recipient_name, liability, child, notice_version, recorded_by, recorded_at FROM claim_demands WHERE claim_id = ? ORDER BY id", (claim_id,))]
    by_id = {entry["id"]: entry for entry in result}
    for row in db.execute("""
        SELECT d.demand_id, d.item_id, i.position, d.assessment_id, d.amount, d.currency, d.invoice_number, d.issuer, d.invoice_key, d.attachment_id
        FROM claim_demand_items d JOIN claim_items i ON i.id = d.item_id WHERE d.demand_id IN (SELECT value FROM json_each(?)) ORDER BY i.position
    """, (json.dumps(list(by_id)),)):
        entry = dict(row)
        by_id[entry.pop("demand_id")]["items"].append(entry)
    return result
