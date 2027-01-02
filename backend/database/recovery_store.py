"""Eigene Klagen und Mahnbescheide: vorschlagen, durch eine sachkundige Person freigeben und die Einreichung festhalten, je in einer Transaktion.

Nichts davon erreicht ein Gericht. Den Verlauf danach führt ``proceeding_store``.
"""
from contextlib import closing
from decimal import Decimal

from . import clock, proceeding_opening, receivables, recovery_statement, recovery_view
from .store import open_store
from ..modules.claims import models, recourse_journal
from ..modules.claims import repository as claims
from ..modules.customers import identity
from ..modules.disputes import proceedings, recoveries

ACTOR = proceeding_opening.ACTOR
BLOCKED = "Zurzeit nicht durchsetzbar: {}. Mögliche Gründe sind ein Einspruch, eine Mahnsperre, ein Todesfall oder eine laufende Frist."


def _reason(value, label="Eine Begründung"):
    return models.text(value, label, models.MAX_DESCRIPTION, required=True)


def _act(recovery_id, states, action, path):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recovery, recorded = recoveries.find(db, recovery_id), clock.utc_now()
        if recovery["state"] not in states:
            raise ValueError(f"Das ist nicht möglich, der Stand ist: {recovery['state_label']}.")
        action(db, recovery, recorded, clock.business_day(recorded))
        return recovery_view.details(db, recovery_id)


def _continued(db, previous_id, owner, route):
    """Mahnbescheid nach einem Widerspruch, aus dem mit neuer Freigabe eine Klage werden soll."""
    if previous_id is None:
        return None
    item = proceedings.find(db, previous_id)
    former = item["recovery_id"] and recoveries.find(db, item["recovery_id"])
    if not former or (item["state"], item["outcome"]) != ("decided", "objected") or route != "recovery" \
            or (former["policy_id"], identity.canonical(db, former["customer_id"]), former["claim_id"], former["recourse_id"]) != tuple(owner.values()):
        raise ValueError("Fortführen lässt sich nur ein Mahnbescheid nach einem Widerspruch, und nur als Klage über dieselbe Forderung.")
    return former


def propose_recovery(policy_id, customer_id, route, reason, items, actor, claim_id=None, previous_id=None, recourse_id=None, path=None):
    """Schlägt vor, ausgewählte Forderungen geltend zu machen. ``items`` nennt ihre Schlüssel, die Beträge ermittelt das System."""
    if not isinstance(route, str) or route not in recoveries.ROUTES:
        raise ValueError("Bitte Mahnbescheid oder Klage wählen.")
    if not isinstance(items, list) or not items or not all(isinstance(key, str) for key in items) or len(set(items)) != len(items):
        raise ValueError("Bitte mindestens eine Forderung auswählen.")
    reason = _reason(reason)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        if not isinstance(policy_id, str) or not isinstance(customer_id, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
            raise ValueError("Diese Forderung gibt es nicht.")
        owner = {"policy_id": policy_id, "customer_id": identity.canonical(db, customer_id), "claim_id": claim_id, "recourse_id": recourse_id}
        if claim_id is not None:
            claim = claims.get(db, claim_id)
            if (claim["policy_id"], identity.canonical(db, claim["customer_id"])) != (policy_id, owner["customer_id"]):
                raise ValueError("Der Schaden gehört nicht zu diesem Kunden und Vertrag.")
        if recourse_id is not None and recourse_journal.find(db, recourse_id)["claim_id"] != claim_id:
            raise ValueError("Der Rückgriff gehört nicht zu diesem Schaden.")
        former = _continued(db, previous_id, owner, route)
        found = {item["key"]: item for item in receivables.of_owner(db, *owner.values(), clock.business_day(recorded), but=former and (former["id"],) or ())}
        if former:
            found = {key: found[key] for key in found.keys() & {item["key"] for item in former["items"]}}
        if not set(items) <= set(found):
            raise ValueError("Mindestens eine Forderung ist nicht offen, noch nicht zu Ende gemahnt oder schon geltend gemacht.")
        recovery_id = recoveries.create(db, owner, route, reason, sorted((found[key] for key in items), key=lambda item: (item["due"], item["label"])),
                                        previous_id, actor, recorded)
        return recovery_view.details(db, recovery_id)


def claimable(db, recovery, today):
    """Betrag je Forderung, der heute eingereicht werden darf: der offene, höchstens der freigegebene."""
    former = recovery["previous_id"] and proceedings.find(db, recovery["previous_id"])["recovery_id"]
    customer = identity.canonical(db, recovery["customer_id"])
    free = {item["key"] for item in receivables.of_owner(db, recovery["policy_id"], customer, recovery["claim_id"], recovery["recourse_id"], today, but=(recovery["id"], former))}
    amounts = receivables.open_amounts(db, recovery, today)
    current = [(item, min(Decimal(amounts.get(item["key"], "0")), Decimal(item["amount"]))) for item in recovery["items"]]
    blocked = [item["label"] for item, amount in current if amount and item["key"] not in free]
    if blocked:
        raise ValueError(BLOCKED.format(", ".join(blocked)))
    result = {item["id"]: str(amount) for item, amount in current if amount}
    if not result:
        raise ValueError("Die Forderung ist ausgeglichen.")
    return result


def _require_legal(db, recovery, actor):
    if actor not in proceeding_opening.eligible(db, {"recovery_id": recovery["id"]}):
        raise ValueError("Das kann nur ein internes Konto mit der Rolle „legal“, das den Kunden nicht in einem anderen Verfahren verteidigt.")


def approve_recovery(recovery_id, actor, path=None):
    """Freigabe durch eine sachkundige Person (E40). Sie gilt höchstens für den vorgeschlagenen Betrag."""
    def action(db, recovery, recorded, today):
        _require_legal(db, recovery, actor)
        if recovery["recourse_id"] and actor == recourse_journal.find(db, recovery["recourse_id"])["demand"]["recorded_by"]:
            raise ValueError("Die Freigabe benötigt eine Person, die den Rückgriff nicht selbst gefordert hat.")
        deciders = set() if recovery["claim_id"] is None else {
            part["decided_by"] for part in claims.get(db, recovery["claim_id"])["items"] if f"claim_item:{part['id']}" in {item["key"] for item in recovery["items"]}}
        if actor in deciders:
            raise ValueError("Die Freigabe benötigt eine Person, die nicht über den Schaden entschieden hat.")
        claimable(db, recovery, today)
        recoveries.decide(db, recovery_id, "approved", None, actor, recorded)
    return _act(recovery_id, ("open",), action, path)


def reject_recovery(recovery_id, reason, actor, path=None):
    reason = _reason(reason)

    def action(db, recovery, recorded, today):
        _require_legal(db, recovery, actor)
        if actor == recovery["recorded_by"]:
            raise ValueError("Einen eigenen Vorschlag können Sie zurückziehen.")
        recoveries.decide(db, recovery_id, "rejected", reason, actor, recorded)
    return _act(recovery_id, ("open",), action, path)


def withdraw_recovery(recovery_id, reason, actor, path=None):
    """Zieht einen Vorschlag zurück, auch nach der Freigabe, solange nichts eingereicht ist."""
    reason = _reason(reason)
    return _act(recovery_id, recoveries.WAITING, lambda db, recovery, recorded, today:
                recoveries.decide(db, recovery_id, "withdrawn", reason, actor, recorded), path)


def _finish_payment_order(db, recovery, actor, recorded, today):
    """Mit der Einreichung der Klage endet der Mahnbescheid, dem der Kunde widersprochen hat."""
    if recovery["previous_id"] is None:
        return None
    former = proceedings.find(db, recovery["previous_id"])
    if (former["state"], former["outcome"]) != ("decided", "objected"):
        raise ValueError("Der Mahnbescheid steht nicht mehr auf Widerspruch. Bitte ziehen Sie den Vorschlag zurück.")
    if former["assignee"] != actor:
        raise ValueError(f"Die Klage reicht ein, wer für den Mahnbescheid zuständig ist: {former['assignee']}.")
    proceedings.require_ready_to_end(db, former["id"], today)
    proceedings.add(db, former["id"], "appeal", actor, recorded, ends=True, content=f"Übergang zur Klage, {recovery['number']}")
    proceedings.update_reserve(db, former["id"], recorded)
    return former


def file_recovery(recovery_id, body, residence, filed_on, actor, venue=None, reference=None, path=None):
    """Hält fest, dass Antrag oder Klage außerhalb der App eingereicht wurde, und eröffnet damit das Verfahren.

    ``venue`` ist bei einem Mahnbescheid das Gericht am Wohnsitz, das in einem Streit entscheidet. Eine Klage geht unmittelbar dorthin.
    ``residence`` wiederholt den angezeigten Wohnsitz, nach dem das Gericht gewählt wurde.
    """
    body, reference = models.text(body, "Das Gericht", models.MAX_SHORT, required=True), models.text(reference, "Das Aktenzeichen", models.MAX_SHORT)
    filed_on = clock.effective_date(filed_on)

    def action(db, recovery, recorded, today):
        _require_legal(db, recovery, actor)
        order = recovery["route"] == "payment_order"
        court = models.text(venue, "Das Gericht am Wohnsitz der Gegenseite", models.MAX_SHORT, required=order)
        if not order and court is not None:
            raise ValueError("Eine Klage geht unmittelbar an das Gericht am Wohnsitz der Gegenseite.")
        current = recovery_view.residence(db, recovery)
        if residence != current:
            raise ValueError(f"Der Wohnsitz der Gegenseite ist jetzt {current}. Bitte prüfen Sie das zuständige Gericht.")
        approved = next(entry for entry in recovery["decisions"] if entry["outcome"] == "approved")
        if not clock.business_day(approved["recorded_at"]) <= filed_on <= today:
            raise ValueError("Der Tag der Einreichung liegt zwischen der Freigabe und heute.")
        amounts = claimable(db, recovery, today)
        statement = recovery_statement.calculate(db, recovery, amounts, filed_on)
        former = _finish_payment_order(db, recovery, actor, recorded, today)
        labels = [item["label"] for item in recovery["items"] if item["id"] in amounts]
        proceeding_id = proceeding_opening.start(
            db, {"recovery_id": recovery_id, "claimed_amount": receivables.total(amounts.values()), "venue": court or body, "residence": current}, recovery["route"],
            {"body": body, "reference": reference, "subject": f"Vertrag {recovery['policy_id']}: {', '.join(labels)}", "received_on": filed_on, "opened_by": "insurer"},
            actor, recorded, former, amounts=amounts)
        recovery_statement.save(db, proceeding_id, statement, recovery["currency"], recorded)
    return _act(recovery_id, ("approved",), action, path)


def recovery_details(recovery_id, path=None):
    with closing(open_store(path)) as db:
        return recovery_view.details(db, recovery_id)


def list_recoveries(path=None):
    with closing(open_store(path)) as db:
        return recovery_view.work_list(db)


def supervise(today=None, path=None):
    """Tageslauf: Vorschläge ohne offene Forderung verfallen."""
    changed = failed = 0
    with closing(open_store(path)) as db:
        found = [recovery["id"] for recovery in recoveries.running(db) if recovery["state"] in recoveries.WAITING]
        for recovery_id in found:
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    changed += _lapse(db, recovery_id, today or clock.today())
            except Exception as error:  # Ein fehlerhafter Fall darf die übrigen nicht aufhalten.
                failed += 1
                print(f"Forderungssache {recovery_id}: {type(error).__name__}, wird wiederholt.")
    return len(found), changed, failed


def _lapse(db, recovery_id, today):
    recovery = recoveries.find(db, recovery_id)
    amounts = receivables.open_amounts(db, recovery, today)
    if recovery["state"] not in recoveries.WAITING or any(Decimal(amounts.get(item["key"], "0")) for item in recovery["items"]):
        return False
    recoveries.decide(db, recovery_id, "lapsed", "Die Forderung ist ausgeglichen.", ACTOR, clock.utc_now())
    return True
