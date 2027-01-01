"""Kontoauszüge einlesen, Umsätze zuordnen, Unklares klären und täglich mit den Buchungen vergleichen.

Jeder Umsatz wird in einer eigenen Transaktion verarbeitet. Ein Abbruch lässt die übrigen stehen, der nächste Lauf setzt dort fort.
"""
from contextlib import closing
from decimal import Decimal

from . import claim_store, clock, conversation_store, payment_store, payout_store, sanctions_store, settlement
from .store import open_store
from ..modules.bank import journal, matching, reconciliation, statement_file
from ..modules.billing import payments
from ..modules.billing.mandates import mask_iban
from ..modules.claims import models
from ..modules.claims import payments as claim_payments
from ..modules.claims import repository as claims
from ..modules.customers import identity
from ..modules.documents import service as documents
from ..modules.oversight import journal as oversight
from ..modules.oversight import register
from ..modules.policies import holders

ACTOR = "Regel"
RULESET = f"{matching.RULESET}, {reconciliation.RULESET}"
SUBJECT = "Zahlung ohne Zuordnung"
QUESTION = ("Bei uns ist eine Zahlung eingegangen, die vielleicht von Ihnen stammt. Haben Sie in den letzten Tagen etwas an uns überwiesen? Dann nennen Sie uns bitte den Tag, den Betrag und "
            "die Nummer der Rechnung oder des Vertrags. Solange wir das klären, mahnen wir Sie nicht. Haben Sie nichts überwiesen, müssen Sie nichts tun.")


class UnknownEntry(ValueError):
    pass


def import_statement(content, actor, path=None):
    """Liest einen Auszug ein und ordnet seine Umsätze zu. Dieselbe Datei und dieselben Umsätze zählen nur einmal."""
    statement = statement_file.read(content)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        if statement["closed_on"] > clock.business_day(recorded):
            raise ValueError("Der Auszug reicht in die Zukunft.")
        if journal.known_file(db, statement["sha256"]):
            return {"reference": statement["reference"], "entries": len(statement["entries"]), "new": 0, "known_file": True, "assigned": 0, "unclear": 0}
        new = journal.add_statement(db, statement, actor, recorded)
    done, unclear, failed = process_entries(path)
    return {"reference": statement["reference"], "entries": len(statement["entries"]), "new": new, "known_file": False, "assigned": done - unclear, "unclear": unclear, "failed": failed}


def _reverse(db, payment, kind, entry, actor, reason, recorded):
    day = max(entry["valued_on"], payment["effective_at"])
    return payment_store.book(db, payment["policy_id"], payments.reverse(
        db, payment["policy_id"], payment["id"], kind, min(day, clock.business_day(recorded)), recorded, actor, reason), recorded)


def _receive(db, entry, policy_id, customer_id, invoice_id, actor, recorded):
    return payment_store.book(db, policy_id, payments.record_receipt(
        db, policy_id, entry["amount"], min(entry["valued_on"], clock.business_day(recorded)), recorded, actor, invoice_id,
        (entry["purpose"] or "")[:payments.MAX_TEXT] or None, customer_id), recorded)


def _repay(db, claim, item, amount, actor, recorded):
    claim_store.apply_event(db, "claim_repayment", claim, recorded, {"item": item, "amount": claim_payments.repayment(item, amount), "actor": actor})
    return db.execute("SELECT MAX(id) FROM claim_repayments WHERE item_id = ?", (item["id"],)).fetchone()[0]


def _settle(db, entry, decision, origin, actor, recorded):
    """Führt eine Zuordnung aus und hält sie mit Grund fest."""
    outcome, link = decision["outcome"], {key: decision[key] for key in ("policy_id", "customer_id") if key in decision}
    if outcome == "booked":
        link["payment_id"] = _receive(db, entry, link["policy_id"], link["customer_id"], decision["invoice_id"], actor, recorded)["id"]
    elif outcome == "linked":
        link["payment_id"] = decision["payment_id"]
    elif outcome == "repaid":
        claim = decision["claim"]
        link = {"policy_id": claim["policy_id"], "customer_id": claim["customer_id"], "repayment_id": _repay(db, claim, decision["item"], entry["amount"], actor, recorded)}
    elif outcome == "charged_back":
        payment = decision["payment"]
        link = {"policy_id": payment["policy_id"], "customer_id": payment["customer_id"],
                "payment_id": _reverse(db, payment, "chargeback", entry, actor, "Rücklastschrift laut Kontoauszug", recorded)["id"]}
        documents.create_chargeback_document(db, payment["policy_id"], entry["amount"], entry["currency"], entry["booked_on"], settlement.recipient(db, payment["customer_id"]), recorded)
    else:
        order = decision["order"]
        link = {"order_id": order["id"], "policy_id": order["policy_id"], "customer_id": order["customer_id"]}
        if outcome == "returned_payout":
            payment = db.execute("SELECT * FROM payments WHERE id = ?", (order["payment_id"],)).fetchone()
            link["payment_id"] = _reverse(db, payment, "correction", entry, actor, "Auszahlung kam zurück", recorded)["id"]
    journal.assign(db, entry["id"], outcome, origin, decision["reason"], matching.RULESET, actor, recorded, **link)


def _ask(db, customer_id, recorded):
    """Frage im Postfach ohne Betrag und Absender. Wer das Portal nicht nutzt, wird von einer Person gefragt."""
    try:
        return conversation_store.ask_in(db, customer_id, SUBJECT, QUESTION, ACTOR, recorded)
    except ValueError:
        return None


def _process(db, entry_id, recorded):
    entry = journal.entry(db, entry_id)
    decision = matching.decide(db, entry, clock.business_day(recorded))
    if decision["outcome"]:
        _settle(db, entry, decision, "rule", ACTOR, recorded)
        return False
    asked = matching.to_ask(decision["candidates"]) if entry["direction"] == "credit" else None
    journal.review(db, entry_id, decision["reason"], decision["candidates"], _ask(db, asked, recorded) if asked else None, matching.RULESET, ACTOR, recorded)
    return True


def process_entries(path=None):
    """Ordnet alle noch nicht ausgewerteten Umsätze zu: ``(ausgewertet, davon unklar, gescheitert)``."""
    done = unclear = failed = 0
    with closing(open_store(path)) as db:
        for entry_id in journal.pending(db):
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    if not oversight.may_run(db, register.BANK, RULESET):
                        break
                    unclear += _process(db, entry_id, clock.utc_now())
                done += 1
            except Exception as error:  # Der Umsatz bleibt offen und hält Mahnungen an, die übrigen laufen weiter.
                failed += 1
                print(f"Umsatz {entry_id}: {type(error).__name__}: {error}")
    return done, unclear, failed


def supervise(path=None):
    """Tageslauf: holt offene Zuordnungen nach."""
    done, _, failed = process_entries(path)
    return done + failed, done, failed


def reconcile(path=None):
    """Tageslauf: vergleicht Bank und Buchung und speichert den Stand des Tages."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        covered, compared, found = reconciliation.compare(db)
        journal.record_reconciliation(db, covered, compared, [{key: item[key] for key in ("kind", "subject")} for item in found], reconciliation.RULESET, ACTOR, clock.utc_now())
    return compared, len(found), 0


def deviations(db):
    return reconciliation.compare(db)[2]


def _person(db, customer_id):
    current = settlement.recipient(db, customer_id)
    return f"{current['first_name']} {current['last_name']}".strip()


def _shown(entry):
    hidden = ("iban", "content_key", "technical_valid_from", "technical_valid_to", "business_valid_from", "business_valid_to", "open")
    return {**{key: value for key, value in entry.items() if key not in hidden}, "iban": entry["iban"] and mask_iban(entry["iban"])}


def _waiting(db, entry):
    people = [dict(item, name=_person(db, item["customer_id"])) for item in journal.candidates(db, entry["id"])]
    return dict(_shown(entry), reason_label=journal.REASONS.get(entry["reason"], "Noch nicht ausgewertet. Solange ruhen alle Mahnungen."), candidates=people, returnable=bool(entry["direction"] == "credit" and entry["iban"] and entry["party_name"]))


def overview(path=None):
    """Stand des Zahlungsverkehrs für die interne Steuerung, jede IBAN maskiert."""
    with closing(open_store(path)) as db:
        last = journal.last_reconciliation(db)
        pending = len(journal.pending(db))
        orders = [dict(row) for row in db.execute("""
            SELECT o.number, o.kind, o.recipient, o.iban, o.amount, o.currency, o.policy_id, o.recorded_by, o.effective_at,
                   (SELECT group_concat(outcome) FROM bank_assignments WHERE order_id = o.id) AS outcomes FROM payment_orders o ORDER BY o.recorded_at DESC LIMIT 50""")]
        return {
            "account": mask_iban(statement_file.ACCOUNT), "ruleset": RULESET, "standing": oversight.standing(db, register.BANK, RULESET), "pending": pending,
            "statements": [dict({key: item[key] for key in ("id", "reference", "opened_on", "closed_on", "opening", "closing", "currency", "entry_count", "recorded_by", "effective_at")})
                           for item in reversed(journal.statements(db, 20))],
            "waiting": [_waiting(db, entry) for entry in journal.waiting(db)], "recent": [dict(_shown(item), outcome_label=journal.OUTCOMES[item["outcome"]]) for item in journal.recent(db)],
            "orders": [dict(item, iban=item["iban"] and mask_iban(item["iban"])) for item in orders], "deviations": deviations(db),
            "reconciled": last and {"on": last["effective_at"], "covered_until": last["covered_until"], "count": last["deviation_count"]}, "sanctions": sanctions_store.overview(db)}


def _open_entry(db, entry_id):
    entry = journal.entry(db, entry_id)
    if entry is None:
        raise UnknownEntry("Diesen Umsatz gibt es nicht.")
    if not entry["open"]:
        raise ValueError("Dieser Umsatz ist bereits zugeordnet.")
    return entry


def _resolve(entry_id, action, path):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        action(db, _open_entry(db, entry_id), clock.utc_now())
        return {"id": entry_id, "resolved": True}


def _target(db, entry, number, today):
    """Worauf eine Person bucht: Nummer einer Rechnung, eines Vertrags oder eines Schadens."""
    number = models.text(number, "Die Nummer", models.MAX_SHORT, required=True)
    invoice = db.execute("SELECT id, policy_id, customer_id FROM invoices WHERE number = ?", (number,)).fetchone()
    if invoice:
        return invoice["policy_id"], identity.canonical(db, invoice["customer_id"]), dict(invoice)
    if db.execute("SELECT 1 FROM issued_policies WHERE id = ?", (number,)).fetchone():
        known = [item["customer_id"] for item in journal.candidates(db, entry["id"])]
        parties = holders.parties(db, number, today)
        return number, next((party for party in parties if party in known), parties[0]), None
    raise ValueError("Diese Nummer gehört zu keiner Rechnung, keinem Vertrag und keinem Schaden.")


def assign_entry(entry_id, number, reason, actor, path=None):
    """Eine Person ordnet einen unklaren Umsatz einer Rechnung, einem Vertrag oder einem Schaden zu. Bei einer Rücklastschrift hebt das den Eingang auf."""
    reason = models.text(reason, "Eine Begründung", models.MAX_SHORT, required=True)

    def action(db, entry, recorded):
        today = clock.business_day(recorded)
        claim = isinstance(number, str) and db.execute("SELECT id FROM claims WHERE number = ?", (number.strip(),)).fetchone()
        if entry["direction"] == "credit" and claim:
            current = claims.get(db, claim[0])
            item = next((item for item in current["items"] if Decimal(item["reclaim"]) >= Decimal(entry["amount"])), None)
            if item is None:
                raise ValueError("Zu diesem Schaden ist keine Rückforderung in dieser Höhe offen.")
            decision = {"outcome": "repaid", "claim": current, "item": item}
        else:
            policy_id, customer_id, invoice = _target(db, entry, number, today)
            if entry["direction"] == "credit":
                decision = matching.book(db, entry, policy_id, customer_id, invoice, reason)
            else:
                found = [row for row in payments.account(db, policy_id, today, customer_id)["payments"]
                         if row["kind"] == "receipt" and not row["reversed"] and row["amount"] == entry["amount"] and row["effective_at"] <= entry["valued_on"]]
                if not found:
                    raise ValueError("Zu dieser Nummer gibt es keinen Zahlungseingang in dieser Höhe, der sich zurückbuchen lässt.")
                decision = {"outcome": "charged_back", "payment": dict(found[-1], policy_id=policy_id, customer_id=customer_id)}
        _settle(db, entry, dict(decision, reason=reason), "person", actor, recorded)
    return _resolve(entry_id, action, path)


def send_back(entry_id, reason, actor, path=None):
    """Überweist einen Eingang, der zu niemandem gehört, an den Absender zurück. Auch diese Zahlung braucht die Sanktionsprüfung."""
    reason = models.text(reason, "Eine Begründung", models.MAX_SHORT, required=True)

    def action(db, entry, recorded):
        if entry["direction"] != "credit" or not entry["iban"] or not entry["party_name"]:
            raise ValueError("Zurücküberweisen lässt sich nur ein Eingang mit Name und Konto des Absenders.")
        order = payout_store.order_return(db, entry, actor, recorded)
        journal.assign(db, entry["id"], "sent_back", "person", reason, matching.RULESET, actor, recorded, order_id=order["id"])
    return sanctions_store.guarded(path, lambda: _resolve(entry_id, action, path))


def explain_entry(entry_id, reason, actor, path=None):
    """Umsatz ohne Bezug zu einem Vertrag, etwa eine Gebühr der Bank. Gebucht wird nichts."""
    reason = models.text(reason, "Eine Begründung", models.MAX_SHORT, required=True)
    return _resolve(entry_id, lambda db, entry, recorded: journal.assign(db, entry_id, "explained", "person", reason, matching.RULESET, actor, recorded), path)


def clear_deviation(kind, subject, reason, actor, path=None):
    """Eine Person erklärt eine Abweichung. Sie erscheint danach nicht wieder."""
    reason = models.text(reason, "Eine Begründung", models.MAX_SHORT, required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not any((item["kind"], item["subject"]) == (kind, subject) for item in deviations(db)):
            raise ValueError("Diese Abweichung besteht nicht mehr.")
        journal.clear(db, kind, subject, reason, actor, clock.utc_now())
        return {"cleared": True}
