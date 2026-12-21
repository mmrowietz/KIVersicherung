"""Normalisierung der vereinbarten Kundenmerkmale."""
import re
import unicodedata

FIELDS = ("first_name", "last_name", "street", "house_number", "postal_code", "city", "email")


def normalize(payload):
    if not isinstance(payload, dict):
        raise ValueError("Kundendaten werden benötigt.")
    result = {}
    for field in FIELDS:
        value = payload.get(field)
        if not isinstance(value, str):
            raise ValueError("Alle Kundenmerkmale werden benötigt.")
        value = " ".join(unicodedata.normalize("NFKC", value).split())
        if not value or len(value) > 160:
            raise ValueError("Kundenmerkmale müssen zwischen 1 und 160 Zeichen enthalten.")
        result[field] = value
    if not re.fullmatch(r"[0-9]{5}", result["postal_code"]):
        raise ValueError("Die Anschrift benötigt eine fünfstellige Postleitzahl.")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", result["email"]):
        raise ValueError("Die E-Mail-Adresse ist ungültig.")
    return result


def identity_parts(customer):
    return [customer[field].casefold() for field in FIELDS]
