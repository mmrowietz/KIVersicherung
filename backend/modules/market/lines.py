"""Sparten der Marktprodukte. Nur Sparten mit Vergleichsthemen stehen im Leistungsvergleich, andere erhalten frei benannte Leistungen."""
from .topics import VERSION as TOPICS_VERSION

COMPARED = "privathaftpflicht"
FREE_VERSION = "freie-leistungen-v1"
LINES = {COMPARED: "Privathaftpflicht", "tierhalterhaftpflicht": "Tierhalterhaftpflicht", "tier": "Tierkranken und Tier-OP", "hausrat": "Hausrat", "wohngebaeude": "Wohngebäude", "kfz": "Kraftfahrt",
         "unfall": "Unfall", "rechtsschutz": "Rechtsschutz", "reise": "Reise", "kranken": "Kranken", "pflege": "Pflege", "leben": "Risikoleben",
         "berufsunfaehigkeit": "Berufsunfähigkeit", "rente": "Altersvorsorge", "cyber": "Cyber", "gewerbe": "Gewerbe", "sonstige": "Sonstige"}


def topics_version(line):
    return TOPICS_VERSION if line == COMPARED else FREE_VERSION
