"""Normalisierung der vereinbarten Kundenmerkmale."""
import re
import unicodedata

from ..products.age import parse_birth_date

FIELDS = ("first_name", "last_name", "street", "house_number", "postal_code", "city", "email")
# Das Geburtsdatum darf bei Altbeständen fehlen und gehört nicht zum Suchschlüssel.
VERSION_FIELDS = (*FIELDS, "birth_date")
ADDRESS_FIELDS = tuple(field for field in FIELDS if field != "email")


def normalize_address(payload, fields=ADDRESS_FIELDS):
    """Name und Anschrift einer Person, auch ohne Kundendatensatz."""
    if not isinstance(payload, dict):
        raise ValueError("Kundendaten werden benötigt.")
    result = {}
    for field in fields:
        value = payload.get(field)
        if not isinstance(value, str):
            raise ValueError("Alle Kundenmerkmale werden benötigt.")
        value = " ".join(unicodedata.normalize("NFKC", value).split())
        if not value or len(value) > 160:
            raise ValueError("Kundenmerkmale müssen zwischen 1 und 160 Zeichen enthalten.")
        result[field] = value
    if not re.fullmatch(r"[0-9]{5}", result["postal_code"]):
        raise ValueError("Die Anschrift benötigt eine fünfstellige Postleitzahl.")
    return result


def normalize(payload):
    result = normalize_address(payload, FIELDS)
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", result["email"]):
        raise ValueError("Die E-Mail-Adresse ist ungültig.")
    born = payload.get("birth_date")
    result["birth_date"] = parse_birth_date(born).isoformat() if born is not None else None
    return result


def identity_parts(customer):
    return [customer[field].casefold() for field in FIELDS]


def birth_dates_conflict(first, second):
    """Ein fehlendes Geburtsdatum widerspricht keinem bekannten."""
    return bool(first and second and first != second)
