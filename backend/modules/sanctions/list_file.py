"""Liest eine Sanktionsliste im Aufbau der konsolidierten EU-Finanzsanktionsliste (Teilmenge).

Eine Liste wird ganz angenommen oder ganz abgelehnt. Ein Eintrag ohne Namen ist ein Fehler, sonst fehlte er unbemerkt in jeder Prüfung.
"""
import hashlib
import json
from datetime import date
from pathlib import Path
from xml.etree import ElementTree

FORMAT = "eu-fsf-auszug-v1"
MAX_BYTES = 60_000_000
DEMO = Path(__file__).with_name("erfundene_liste.xml")
_TYPES = {"person": "person", "enterprise": "enterprise"}


def _name(element):
    return element.tag.rsplit("}", 1)[-1]


def _children(element, name):
    return [child for child in element if _name(child) == name]


def _entry(element):
    reference = (element.get("euReferenceNumber") or element.get("logicalId") or "").strip()
    names = []
    for alias in _children(element, "nameAlias"):
        whole = alias.get("wholeName") or " ".join(filter(None, (alias.get(key) for key in ("firstName", "middleName", "lastName"))))
        if whole.strip() and whole.strip() not in names:
            names.append(whole.strip())
    kind = next((_TYPES.get(child.get("code")) for child in _children(element, "subjectType")), None)
    if not reference or not names or kind is None:
        raise ValueError(f"Der Eintrag {reference or 'ohne Nummer'} der Liste ist unvollständig. Die Liste wurde nicht übernommen.")
    entry = {"reference": reference, "subject_type": kind, "names": names,
             "birth_dates": sorted({child.get("birthdate") for child in _children(element, "birthdate") if child.get("birthdate")}),
             "countries": sorted({child.get("countryIso2Code") for child in _children(element, "citizenship") if child.get("countryIso2Code")}),
             "programme": next((child.get("programme") for child in _children(element, "regulation") if child.get("programme")), None)}
    content = json.dumps({key: entry[key] for key in ("reference", "names", "birth_dates", "countries")}, ensure_ascii=False, sort_keys=True)
    return dict(entry, entry_key=hashlib.sha256(content.encode()).hexdigest())


def read(content):
    """``{"issued_on", "sha256", "entries"}``. Dokumenttypen sind verboten, sie erlauben Verweise auf andere Dateien."""
    if not 0 < len(content) <= MAX_BYTES:
        raise ValueError("Die Sanktionsliste ist leer oder zu groß.")
    try:
        if "<!DOCTYPE" in content.decode("utf-8").upper():
            raise ValueError("Die Sanktionsliste enthält eine Dokumenttyp-Angabe und wird nicht gelesen.")
        root = ElementTree.fromstring(content)
    except (UnicodeDecodeError, ElementTree.ParseError):
        raise ValueError("Die Sanktionsliste ist kein gültiges XML.") from None
    try:
        issued = date.fromisoformat((root.get("generationDate") or "")[:10])
    except ValueError:
        raise ValueError("Der Sanktionsliste fehlt das Datum.") from None
    entries = [_entry(child) for child in _children(root, "sanctionEntity")]
    if not entries or len({entry["reference"] for entry in entries}) != len(entries):
        raise ValueError("Die Sanktionsliste ist leer oder nennt eine Nummer doppelt.")
    return {"issued_on": str(issued), "sha256": hashlib.sha256(content).hexdigest(), "entries": entries}
