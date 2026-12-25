"""Abwehr für Kunden in der Schadenakte: Verfahren, Fristen und letzter Tag der Freistellung."""
from decimal import Decimal

from . import proceeding_opening
from ..modules.claims import repository
from ..modules.disputes import proceedings


def _indemnity(item, claim, linked, today):
    """Hinweis auf die Freistellung (§ 106 VVG), solange Umsetzung oder Zahlung aussteht."""
    due = proceedings.indemnify_by(item)
    unpaid = any(Decimal(part["payable"]) for part in claim["items"] if part["id"] in linked)
    if due is None or not (item["state"] == "effective" or unpaid):
        return []
    return [{"label": "Freistellung", "due_on": due, "state": "confirmed", "state_label": "Gesetzliche Frist", "overdue": due < today}]


def _alerts(db, item, claim, today):
    found = proceedings.alerts(db, [item], today).get(claim["id"], []) if item["state"] != "ended" else []
    return sorted([*found, *_indemnity(item, claim, proceedings.item_ids(db, item["id"]), today)], key=lambda entry: entry["due_on"])


def of_claim(db, claim, today):
    found = proceedings.of_claim(db, claim["id"])
    positions = {part["id"]: part["position"] for part in claim["items"]}
    shown = []
    for item in found:
        view = proceedings.for_staff(db, item, today)
        shown.append(dict(view, positions=[positions[key] for key in view.pop("item_ids")]))
    return {"proceedings": shown, "proceeding_staff": proceeding_opening.eligible(db, {"claim_id": claim["id"]}),
            "deadline_alerts": [entry for item in found for entry in _alerts(db, item, claim, today)], "proceeding_labels": proceedings.labels(("defence",))}


def for_customer(db, claim_id):
    return {"proceedings": [proceedings.for_customer(item) for item in proceedings.of_claim(db, claim_id)]}


def work_list(db, today):
    """Alle laufenden Abwehren und beendete, aus denen noch eine Zahlung offen ist."""
    found = proceedings.defences(db)
    claims = {claim["id"]: claim for claim in repository.listed(db, {item["claim_id"] for item in found})}
    result = []
    for item in found:
        alerts = _alerts(db, item, claims[item["claim_id"]], today)
        if item["state"] != "ended" or alerts:
            result.append({**{key: item[key] for key in ("number", "claim_id", "kind_label", "body", "state_label", "assignee")},
                           "claim_number": claims[item["claim_id"]]["number"], "deadline_alerts": alerts})
    return sorted(result, key=lambda entry: (entry["deadline_alerts"][0]["due_on"] if entry["deadline_alerts"] else "9999", entry["number"]))
