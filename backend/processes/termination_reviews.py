"""Rechtsprüfung aller Vorgänge, die einen Vertrag beenden oder eine Beendigung aufheben.

Der Vorgangskatalog nennt je Vorgang die Vorschriften. Befunde entstehen erst in der Rechtsdatenbank und werden dort von Menschen freigegeben.
"""
from ..modules.products import presentation

QUESTION = ("Entsprechen Voraussetzungen, Fristen, Form und Folgen dieses Vorgangs den genannten Vorschriften? "
            "Weicht der Vorgang zum Nachteil des Kunden davon ab?")
STATES = {"missing": "Kein Prüfauftrag", "recheck": "Neu zu prüfen", "open": "Befund offen", "released": "Befund freigegeben"}


def _events():
    """Prüfgegenstand und Vorschriften je Vorgang mit Rechtsgrundlage."""
    for entry in presentation.event_catalog()["catalogs"]:
        for event in entry["catalog"]["events"]:
            if event["legal_basis"]:
                yield f"{entry['product_id']}:{entry['versions'][0]}:{event['code']}", event


def overview(reviews):
    """``reviews``: alle Prüfaufträge. Je Vorgang zählt der jüngste."""
    latest = {}
    for review in reviews:
        key = review["subject"]["kind"], review["subject"]["code"]
        if key not in latest or review["id"] > latest[key]["id"]:
            latest[key] = review
    result = []
    for code, event in _events():
        review = latest.get(("event", code))
        if review is None:
            state = "missing"
        elif review["outdated"] or review["counts"]["recheck"]:
            state = "recheck"
        else:
            state = "released" if review["counts"]["released"] and not review["counts"]["proposed"] else "open"
        result.append({"code": code, "title": event["label"], "legal_basis": event["legal_basis"], "state": state,
                       "state_label": STATES[state], "review_id": review and review["id"], "orderable": review is None or bool(review["outdated"])})
    return result


def orders(reviews):
    """Angaben für die fehlenden und veralteten Prüfaufträge."""
    return [{"kind": "event", "code": item["code"], "question": QUESTION, "provisions": item["legal_basis"]}
            for item in overview(reviews) if item["orderable"]]
