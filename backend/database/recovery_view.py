"""Ansichten der Forderungssachen für interne Konten und den Kunden."""
from decimal import Decimal

from . import clock, proceeding_opening, receivables, recovery_statement, settlement
from ..modules.claims import recourse_journal
from ..modules.customers import identity
from ..modules.disputes import proceedings, recoveries

SHOWN = 50


def _third_party(db, owner):
    """Gegner eines Rückgriffs, sonst ``None``: Dann ist der Kunde der Gegner."""
    return recourse_journal.find(db, owner["recourse_id"])["party"] if owner["recourse_id"] else None


def residence(db, owner):
    """Heutiger Wohnsitz oder Sitz der Gegenseite. Nach ihm richtet sich das zuständige Gericht, beim Kunden nach § 215 VVG. Die App bestimmt es nicht."""
    person = _third_party(db, owner) or settlement.recipient(db, owner["customer_id"])
    return f"{person['postal_code']} {person['city']}"


def _name(db, owner):
    """Name der Gegenseite."""
    if party := _third_party(db, owner):
        return party["name"]
    person = settlement.recipient(db, owner["customer_id"])
    return f"{person['first_name']} {person['last_name']}"


def _summary(db, recovery, today):
    running = [item for item in recovery["proceedings"] if item["state"] != "ended"]
    shown = ("id", "number", "policy_id", "claim_id", "recourse_id", "route_label", "amount", "currency", "state", "state_label", "recorded_by", "recorded_at")
    return {**{key: recovery[key] for key in shown}, "customer_name": _name(db, recovery),
            "proceeding": running[-1]["number"] if running else None, "proceeding_state": running[-1]["state_label"] if running else None,
            "assignee": running[-1]["assignee"] if running else None, "deadline_alerts": proceedings.alerts(db, running, today).get(recovery["id"], [])}


def _continuation(db, recovery, today):
    """Forderungen, über die nach einem Widerspruch eine Klage vorgeschlagen werden kann."""
    last = recovery["proceedings"][-1] if recovery["proceedings"] else None
    if last is None or (last["state"], last["outcome"]) != ("decided", "objected"):
        return None
    own = {item["key"] for item in recovery["items"]}
    found = receivables.of_owner(db, recovery["policy_id"], identity.canonical(db, recovery["customer_id"]), recovery["claim_id"], recovery["recourse_id"], today, but=(recovery["id"],))
    items = [{key: item[key] for key in ("key", "label", "due", "open")} for item in found if item["key"] in own]
    return {"previous_id": last["id"], "items": items} if items else None


def details(db, recovery_id):
    today, recovery = clock.today(), recoveries.find(db, recovery_id)
    amounts = receivables.open_amounts(db, recovery, today)
    items = [dict(item, open=amounts.get(item["key"], "0.00")) for item in recovery["items"]]
    positions = {item["id"]: item["position"] for item in items}
    shown = []
    for item in recovery["proceedings"]:
        view = proceedings.for_staff(db, item, today)
        shown.append(dict(view, statement=recovery_statement.saved(db, item["id"]), filed={str(positions[key]): amount for key, amount in proceedings.filed_amounts(db, item["id"]).items()}))
        del shown[-1]["item_ids"]
    # Vor der Einreichung zählt höchstens der freigegebene Betrag. Ist alles beendet, bleibt die gespeicherte Aufstellung.
    statement = None if recovery["state"] not in recoveries.RUNNING else recovery_statement.calculate(
        db, recovery, {item["id"]: str(min(Decimal(item["open"]), Decimal(item["amount"]))) for item in items}, today)
    items = [dict(item, limitation=recovery_statement.limitation(db, item, today)) for item in items]
    return dict(_summary(db, recovery, today), statement=statement, customer_id=identity.canonical(db, recovery["customer_id"]), route=recovery["route"], reason=recovery["reason"],
                decisions=recovery["decisions"], items=items, open=receivables.total(item["open"] for item in items),
                residence=residence(db, recovery), proceedings=shown, continuation=_continuation(db, recovery, today),
                proceeding_staff=proceeding_opening.eligible(db, {"recovery_id": recovery_id}), proceeding_labels=proceedings.labels(proceedings.OWN))


def work_list(db):
    today = clock.today()
    finished, total = recoveries.finished(db, SHOWN)
    running = [_summary(db, recovery, today) for recovery in recoveries.running(db)]
    return {"receivables": [dict(entry, customer_name=_name(db, entry)) for entry in receivables.available(db, today)],
            "running": sorted(running, key=lambda entry: (entry["deadline_alerts"][0]["due_on"] if entry["deadline_alerts"] else "9999", entry["number"])),
            "finished": [_summary(db, recovery, today) for recovery in finished], "total": total, "routes": recoveries.ROUTES}


def for_customer(db, policy_id, customer_id):
    """Eingereichte Verfahren gegen diesen Kunden zum Vertrag. Vorschläge, Begründungen und Rückgriffe bei Dritten bleiben intern."""
    return [proceedings.for_customer(item) for recovery in recoveries.of_policy(db, policy_id, identity.members(db, customer_id))
            if recovery["recourse_id"] is None for item in recovery["proceedings"]]
