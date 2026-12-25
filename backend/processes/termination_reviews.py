"""Rechtsprüfung aller Vorgänge, die einen Vertrag beenden oder eine Beendigung aufheben.

Der Vorgangskatalog nennt je Vorgang die Vorschriften. Befunde entstehen erst in der Rechtsdatenbank und werden dort von Menschen freigegeben.
"""
from ..modules.products import presentation
from . import review_status

QUESTION = ("Entsprechen Voraussetzungen, Fristen, Form und Folgen dieses Vorgangs den genannten Vorschriften? "
            "Weicht der Vorgang zum Nachteil des Kunden davon ab?")


def _events():
    """Prüfgegenstand und Vorschriften je Vorgang mit Rechtsgrundlage."""
    for entry in presentation.event_catalog()["catalogs"]:
        for event in entry["catalog"]["events"]:
            if event["legal_basis"]:
                yield f"{entry['product_id']}:{entry['versions'][0]}:{event['code']}", event


def overview(reviews):
    return review_status.overview([("event", code, event["label"], event["legal_basis"]) for code, event in _events()], reviews)


def orders(reviews):
    """Angaben für die fehlenden und veralteten Prüfaufträge."""
    return review_status.orders("event", QUESTION, overview(reviews))
