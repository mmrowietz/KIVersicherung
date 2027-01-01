"""Wechsel des Versicherungsnehmers. Prüfung, Übertragung und Folgen erfolgen unter derselben Schreibsperre."""
from contextlib import closing

from . import clock, consequences, holder_requests, settlement
from .clock import effective_date
from .cancellation_journal import current_cancellation
from .policy_store import require_living_holder
from .rules_store import _assess
from .store import open_store
from ..modules.billing import payments
from ..modules.customers import identity
from ..modules.customers import repository as customers
from ..modules.customers.privacy import measures
from ..modules.customers.service import normalize
from ..modules.policies import endorsements, holders, renewals, tariffs
from ..modules.products.age import age_on, parse_birth_date


class NotAccepted(ValueError):
    """Die Annahmeregeln lehnen den neuen Versicherungsnehmer ab."""


def _contract(db, policy_id, day):
    """Vertragsbeginn, Antragstag und die Produktversion am Tag des Wechsels."""
    row = db.execute("""
        SELECT a.recorded_at AS applied_at, v.effective_at FROM issued_policies p
        JOIN applications a ON a.id = p.application_id
        JOIN policy_versions v ON v.policy_id = p.id AND v.change_key = 'issue' WHERE p.id = ?
    """, (policy_id,)).fetchone()
    if row is None:
        raise ValueError("Police nicht gefunden.")
    return row, tariffs.at(db, policy_id, day)


def _check_date(db, policy_id, contract, product, effective, today):
    if effective < today:
        raise ValueError("Der Wechsel ist frühestens ab heute möglich.")
    if effective <= contract["effective_at"]:
        raise ValueError("Der Wechsel ist erst nach dem Versicherungsbeginn möglich.")
    deadline = str(product.termination_terms.transfer_possible_from(contract["applied_at"]))
    if effective <= deadline:
        raise ValueError(f"Der Wechsel ist erst nach Ablauf der Widerrufsfrist am {deadline} möglich.")
    end = renewals.agreed_end(db, policy_id)
    if (end and effective >= end) or current_cancellation(db, policy_id) or db.execute(
            "SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'application_revocation'",
            (policy_id,)).fetchone():
        raise ValueError("Der Vertrag ist beendet, gekündigt oder endet vor dem Wechsel.")
    last = holders.tenures(db, policy_id)[-1]["from"]
    if effective < last:
        raise ValueError(f"Zum {last} ist bereits ein Wechsel erfasst. Ein weiterer ist erst ab diesem Tag möglich.")
    return end


def _customer(db, customer_id, person, create_new, today):
    """Bestehender Kunde oder Neuanlage. Ähnliche Kunden müssen vor einer Neuanlage ausgeschlossen werden."""
    if (customer_id is None) == (person is None):
        raise ValueError("Bitte einen bestehenden Kunden auswählen oder eine neue Person angeben.")
    if customer_id is not None:
        if not isinstance(customer_id, str) or not db.execute(
                "SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
            raise ValueError("Kunde nicht gefunden.")
        return identity.canonical(db, customer_id)
    person = normalize(person)
    kinds = set(identity.candidates(db, person).values())
    if kinds - {"partial"}:
        raise ValueError("Diese Person ist bereits als Kunde erfasst. Bitte den bestehenden Kunden auswählen.")
    if kinds and create_new is not True:
        raise ValueError("Es gibt ähnliche Kunden. Bitte prüfen und die Neuanlage ausdrücklich bestätigen.")
    return customers.create_customer(db, person, today)


def _features(db, customer_id, birth_date, family, children, effective):
    """Alle Vertragsmerkmale stammen vom neuen Kunden, Alter und Anschrift zum Wirksamkeitsdatum."""
    if birth_date:
        identity.adopt_birth_date(db, customer_id, parse_birth_date(birth_date).isoformat())
    current = identity.version_at(db, customer_id, effective)
    if current is None or not current["birth_date"]:
        raise ValueError("Für den neuen Versicherungsnehmer wird das Geburtsdatum benötigt.")
    return {"family": family, "children": children, "birth_date": current["birth_date"],
            **{field: current[field] for field in endorsements.ADDRESS}}


def prepare(db, policy_id, effective, family, children, reason, actor, recorded, customer_id=None, customer=None,
            create_new=False, birth_date=None, change_code="policyholder_change", record_rejection=True, override=None):
    """Prüft einen Wechsel. Eine fachliche Ablehnung wird mit Regelversion und Grund gespeichert und beendet den Vorgang.

    ``override`` nennt den Grund, aus dem eine Person die Ablehnung aufhebt.
    """
    contract, product = _contract(db, policy_id, effective)
    end = _check_date(db, policy_id, contract, product, effective, clock.business_day(recorded))
    new = _customer(db, customer_id, customer, create_new, clock.business_day(recorded))
    measures.require_open(db, new)
    previous = holders.holder_at(db, policy_id, effective)
    if holders.same(db, previous, new):
        raise ValueError("Dieser Kunde ist zum gewählten Datum bereits Versicherungsnehmer.")
    features = _features(db, new, birth_date, family, children, effective)
    inputs = {"postal_code": features["postal_code"], "age": age_on(features["birth_date"], effective),
              "family": family, "children": children, "birth_date": features["birth_date"]}
    rule, outcome, message, details = _assess(
        db, new, {"product": product.product.id, "version": product.version}, inputs, effective, end, policy_id)
    request = {"previous_customer_id": previous, "customer_id": new, "decision_reason": message,
               "ruleset": rule["ruleset"], "details": details, "reason": reason, "actor": actor, "features": features}
    if outcome != "accepted":
        if override:
            request["decision_reason"] = f"Von einer Person angenommen: {override}"
        else:
            if record_rejection:
                holder_requests.record(db, policy_id, change_code, request, "rejected", recorded, effective)
                db.commit()
            raise NotAccepted(message)
    return product.business_events, request


def change_holder(policy_id, effective, family, children, reason, actor, customer_id=None, customer=None,
                  create_new=False, birth_date=None, path=None):
    """Überträgt den Vertrag."""
    effective = effective_date(effective)
    reason = payments.text_input(reason, "Eine Begründung", required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        _contract(db, policy_id, effective)
        require_living_holder(db, policy_id)
        catalog, request = prepare(db, policy_id, effective, family, children, reason, actor, recorded,
                                   customer_id, customer, create_new, birth_date)
        event = catalog.resolve("policyholder_change", "customer", "change")
        result = consequences.apply(db, event, consequences.Context(
            policy_id, recorded, {"effective_at": effective}, change=request))
        return {"policy_id": policy_id, "customer_id": request["customer_id"], "effective_at": effective,
                "version_id": result["version_id"]}


def policy_holders(policy_id, path=None):
    """Zuordnungen nach heutigem Kenntnisstand und alle Anfragen."""
    with closing(open_store(path)) as db:
        def name(customer_id):
            current = settlement.recipient(db, customer_id)
            return f"{current['first_name']} {current['last_name']}"
        return {"holders": [dict(span, name=name(span["customer_id"])) for span in holders.tenures(db, policy_id)],
                "requests": holder_requests.history(db, policy_id)}
