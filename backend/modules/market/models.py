"""Prüfung der Eingaben zum Marktkatalog."""
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from .lines import COMPARED, LINES
from .topics import STATES, TOPICS

KINDS = {"product_page": "Produktseite des Anbieters", "terms": "Bedingungen des Anbieters", "ipid": "Produktinformationsblatt",
         "portal": "Vergleichsportal", "calculator": "Tarifrechner", "register": "Amtliches Verzeichnis der Versicherer"}
PAGE_KINDS = ("product_page", "terms", "ipid")  # Seiten, die ein Tarif haben kann
ROBOTS = {"allowed": "Lässt den Abruf zu", "disallowed": "Nennt die Seiten als nicht erwünscht", "missing": "Nicht vorhanden", "unread": "Nicht gelesen"}
TERMS = {"permitted": "Erlauben den Abruf", "silent": "Sagen nichts dazu", "forbidden": "Untersagen den Abruf", "unread": "Nicht gelesen"}
DECISIONS = {"approved": "Für Abrufe freigegeben", "manual": "Nur von Hand lesen", "rejected": "Abgelehnt"}
MAX_PER_DAY = 50
MIN_INTERVAL = 10  # Sekunden
AMOUNT = re.compile(r"\d{1,12}(\.\d{1,2})?")


def fields(data, required, optional=()):
    if not isinstance(data, dict) or not set(required) <= set(data) <= set(required) | set(optional):
        raise ValueError("Bitte alle Felder und keine unbekannten angeben.")
    return data


def text(value, label, length, required=True):
    if value is None and not required:
        return None
    if not isinstance(value, str) or len(value.strip()) > length or required and not value.strip():
        raise ValueError(f"{label} wird als Text mit höchstens {length} Zeichen benötigt.")
    return value.strip() or None


def choice(value, options, label):
    if not isinstance(value, str) or value not in options:
        raise ValueError(f"{label}: Bitte einen vorgegebenen Wert auswählen.")
    return value


def address(value, host=None):
    """Nur verschlüsselte Adressen ohne Zugangsdaten, auf Wunsch nur beim Anbieter der Quelle."""
    value = text(value, "Eine Adresse", 500)
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or "." not in parts.hostname or parts.username or parts.password or parts.port not in (None, 443) or re.search(r"[\s\\]", value):
        raise ValueError("Bitte eine vollständige Adresse mit https:// angeben.")
    if host and parts.hostname != host:
        raise ValueError(f"Die Adresse gehört nicht zur Quelle {host}.")
    return value


def amount(value, label):
    if value in (None, ""):
        return None
    try:
        if not isinstance(value, str) or not AMOUNT.fullmatch(value) or Decimal(value) <= 0:
            raise InvalidOperation
    except InvalidOperation:
        raise ValueError(f"{label} wird als Betrag über null mit höchstens zwei Nachkommastellen benötigt.") from None
    return value


def day(value, today):
    try:
        found = date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError("Der Lesetag wird als Datum benötigt.") from None
    if found.isoformat() != value or value > today:
        raise ValueError("Der Lesetag liegt nicht in der Zukunft und hat die Form JJJJ-MM-TT.")
    return value


def source(data):
    data = fields(data, ("name", "kind", "url"))
    url = address(data["url"])
    return {"name": text(data["name"], "Eine Bezeichnung", 120), "kind": choice(data["kind"], KINDS, "Art der Quelle"), "url": url, "host": urlsplit(url).hostname}


def review(data):
    data = fields(data, ("robots", "terms", "decision", "reason"), ("terms_url", "max_per_day", "min_interval"))
    result = {"robots": choice(data["robots"], ROBOTS, "robots.txt"), "terms": choice(data["terms"], TERMS, "Nutzungsbedingungen"),
              "terms_url": address(data["terms_url"]) if data.get("terms_url") else None,
              "decision": choice(data["decision"], DECISIONS, "Entscheidung"), "reason": text(data["reason"], "Eine Begründung", 1000),
              "max_per_day": None, "min_interval": None}
    if result["decision"] != "approved":
        return result
    if result["terms"] == "forbidden":
        raise ValueError("Die Quelle untersagt den Abruf ausdrücklich. Eine Freigabe ist nicht möglich.")
    if "unread" in (result["terms"], result["robots"]):
        raise ValueError("Vor einer Freigabe sind robots.txt und Nutzungsbedingungen zu lesen.")
    for name, low, high, label in (("max_per_day", 1, MAX_PER_DAY, "Abrufe je Tag"), ("min_interval", MIN_INTERVAL, 86400, "Sekunden zwischen Abrufen")):
        if type(data.get(name)) is not int or not low <= data[name] <= high:
            raise ValueError(f"{label}: Bitte eine ganze Zahl von {low} bis {high} angeben.")
        result[name] = data[name]
    return result


def product(data):
    data = fields(data, ("provider", "name"), ("line", "insurer"))
    return {"provider": text(data["provider"], "Ein Anbieter", 300), "name": text(data["name"], "Ein Tarifname", 120),
            "line": choice(data.get("line", COMPARED), LINES, "Sparte"), "insurer": text(data.get("insurer"), "Eine Kennung", 100, required=False)}


def page(data, host_of):
    """``host_of(quelle)`` liefert den Anbieter, zu dem die Adresse gehören muss."""
    data = fields(data, ("source_id", "url", "kind"))
    if type(data["source_id"]) is not int:
        raise ValueError("Bitte eine Quelle auswählen.")
    if data["kind"] not in PAGE_KINDS:
        raise ValueError("Bitte eine Art der Seite auswählen.")
    return {"source_id": data["source_id"], "url": address(data["url"], host_of(data["source_id"])), "kind": data["kind"]}


def value(data, today, host=None, line=COMPARED):
    """``unknown`` heißt, dass die Quelle nichts Eindeutiges sagt. Es ist nie dasselbe wie „nicht versichert“."""
    data = fields(data, ("topic", "state", "url", "location", "read_on"), ("limit", "deductible", "note", "edition"))
    state = choice(data["state"], STATES, "Angabe")
    limit, deductible = amount(data.get("limit"), "Die Grenze"), amount(data.get("deductible"), "Die Selbstbeteiligung")
    if state != "insured" and (limit or deductible):
        raise ValueError("Grenze und Selbstbeteiligung gehören nur zu einer versicherten Leistung.")
    return {"topic": choice(data["topic"], TOPICS, "Thema") if line == COMPARED else " ".join(text(data["topic"], "Eine Leistung", 80).split()), "state": state, "limit_amount": limit, "deductible": deductible, "currency": "EUR",
            "note": text(data.get("note"), "Eine Anmerkung", 300, required=False), "url": address(data["url"], host),
            "location": text(data["location"], "Eine Fundstelle", 200), "edition": text(data.get("edition"), "Der Stand laut Quelle", 60, required=False),
            "read_on": day(data["read_on"], today)}
