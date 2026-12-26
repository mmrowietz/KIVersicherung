"""Prüfgegenstände für Prüfaufträge: Vorgänge, Abläufe und Produktversionen als Liste einzelner Punkte.

Der Inhalt stammt nur aus Katalogen im Programm und enthält keine Kundendaten. Entwürfe liegen in der Rechtsdatenbank.
"""
from functools import lru_cache

from ..database.specifications.catalog import WORKFLOWS
from ..modules.law_compliance_reporting.legal.reviews import Subject
from ..modules.products import presentation
from ..modules.products.states import SUBJECTS
from . import staff_reviews
from .catalog import process_catalog
from .event_catalog import event_catalog

_INITIATORS = {"customer": "Kunde", "insurer": "Versicherer", "third_party": "Dritte", "user": "Kontoinhaber"}
_STATES = {"implemented": "", "partial": " (teilweise umgesetzt)", "planned": " (geplant)"}
_SECTIONS = {"contents": "Leistungen", "acceptance_rules": "Annahmeregeln", "change_pricing_rules": "Beitrag bei Änderungen", "termination_terms": "Kündigungsfristen", "legal_minimum": "Gesetzliche Mindestanforderungen",
             "premium_model": "Beitragsmerkmale", "valid_from": "Gültig ab", "valid_until": "Gültig bis", "new_business": "Neugeschäft",
             "termination_reasons": "Kündigungsgründe", "payment_plan_rules": "Zahlweise", "renewal_rules": "Verlängerung", "claim_rules": "Schadenregeln",
             "adjustment_rules": "Beitragsanpassung", "tariff_change_rules": "Tarifwechsel", "reserve_rules": "Schadenreserven", "tax_rules": "Versicherungsteuer",
             "offer_rules": "Gültigkeit von Angeboten", "general_exclusions": "Allgemeine Ausschlüsse"}


def _notice(event):
    parts = [f"{event['notice_days']} Tage"]
    if event["notice_months"]:
        parts.append(f"mindestens {event['notice_months']} Monat" + ("e" if event["notice_months"] > 1 else ""))
    if event["delivery_days"]:
        parts.append(f"ab dem angenommenen Zugang {event['delivery_days']} Tage nach der Erstellung")
    return ", ".join(parts)


def _event(prefix, name, event):
    points = [("trigger", "Auslöser", _INITIATORS[event["initiator"]]), ("effective", "Wirksamkeit", event["effective_rule"])]
    if event["notice_days"] is not None:
        points.append(("notice", "Vorfrist", _notice(event)))
    if event.get("legal_basis"):
        points.append(("legal-basis", "Rechtsgrundlage", event["legal_basis"]))
    points += [(f"precondition-{number}", "Voraussetzung", text) for number, text in enumerate(event["preconditions"], 1)]
    points += [(f"consequence-{number}", "Folge", item["description"] + _STATES[item["state"]]) for number, item in enumerate(event["consequences"], 1)]
    for number, path in enumerate(event["paths"], 1):
        subject = SUBJECTS[path["subject"]]
        labels = {state.code: state.label for state in subject.states}
        points.append((f"path-{number}", "Zustand", f"{subject.label}: {labels[path['from']]} → {labels[path['to']]}" + (f", wenn: {path['condition']}" if path["condition"] else "")))
    return Subject("event", f"{prefix}:{event['code']}", f"{event['label']} ({name})", event["state"], tuple(points))


def _workflow(workflow, titles):
    points = []
    for step in workflow.steps:
        points.append((step.id, "Schritt", step.scope + _STATES[step.state]))
        points += [(f"{step.id}-rule-{number}", "Regel", rule) for number, rule in enumerate(step.rules, 1)]
        if step.accesses:
            points.append((f"{step.id}-data", "Daten", ", ".join(f"{access.data} ({access.operation})" for access in step.accesses)))
    planned = all(step.state == "planned" for step in workflow.steps)
    return Subject("workflow", workflow.id, titles.get(workflow.id, workflow.id), "planned" if planned else "implemented", tuple(points))


def _lines(value, name=""):
    if isinstance(value, dict):
        return [line for key, item in value.items() for line in _lines(item, f"{name}.{key}" if name else key)]
    if isinstance(value, list):
        return [line for item in value for line in _lines(item, name)]
    return [f"{name}: {value}" if name else str(value)]


def _parameters(value):
    if isinstance(value, dict):
        return {value["parameter"]} if "parameter" in value else set().union(set(), *map(_parameters, value.values()))
    return set().union(set(), *map(_parameters, value)) if isinstance(value, list) else set()


def _product(line, product, version):
    details = presentation.product_details(line["id"], product["id"], version["version"])
    points = []
    for key, value in details.items():
        if key in ("product", "version", "business_events") or value is None:  # Vorgänge sind eigene Prüfgegenstände.
            continue
        # Tarifwerte gehören nicht zur Rechtsprüfung, die verwendeten Merkmale schon.
        text = ", ".join(sorted(_parameters(value))) if key == "premium_model" else "\n".join(_lines(value))
        points.append((key, _SECTIONS.get(key, key), text))
    return Subject("product", f"{product['id']}:{version['version']}", f"{product['name']} {version['version']}", "implemented", tuple(points))


@lru_cache(maxsize=1)
def catalog():
    """Alle Prüfgegenstände aus dem Programm nach Art und Kennung."""
    events, titles = event_catalog(), {item["id"]: item["title"] for item in process_catalog()}
    subjects = [_event("general", "übergreifend", event) for event in events["general"]["events"]]
    for entry in events["catalogs"]:
        subjects += [_event(f"{entry['product_id']}:{entry['versions'][0]}", f"{entry['product']} {', '.join(entry['versions'])}", event) for event in entry["catalog"]["events"]]
    subjects += [_workflow(workflow, titles) for workflow in WORKFLOWS]
    subjects += staff_reviews.subjects()
    subjects += [_product(line, product, version) for line in presentation.product_catalog() for product in line["products"] for version in product["versions"]]
    result = {(subject.kind, subject.code): subject for subject in subjects}
    if len(result) != len(subjects):
        raise ValueError("Prüfgegenstände benötigen eindeutige Kennungen.")
    return result
