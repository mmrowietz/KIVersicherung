"""Dokumentenversand: Weg wählen, fällige Aufträge abarbeiten und gescheiterte klären."""
from contextlib import closing
from datetime import date

from . import clock, mail_store
from .store import open_store
from ..auth import service as auth
from ..modules.billing import dunning
from ..modules.billing.payments import text_input
from ..modules.customers import identity, mail_addresses
from ..modules.customers.privacy import measures
from ..modules.documents import channels, deliveries, receipts
from ..modules.documents.service import INFORMATIVE_KINDS, INTERNAL_KINDS
from ..modules.followups import journal as rule_journal
from ..modules.followups.rules import RETRIES
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import DELIVERY_RETRIES

LIMIT = 100


class UnknownDelivery(ValueError):
    pass


def _held(db, delivery):
    """An Verstorbene und bei eingeschränkter Verarbeitung wird nichts versendet. Interne Schreiben gehen an andere Personen."""
    return delivery["kind"] not in INTERNAL_KINDS and measures.portal_locked(db, delivery["customer_id"])


_RULE_RETRY = "SELECT 1 FROM document_delivery_decisions WHERE delivery_id = ? AND action = 'retry' AND recorded_by = ?"


def _route(db, delivery, today):
    """Weg und Hinweis per E-Mail. Ein Schreiben, dessen Zugang nötig ist, braucht eine bestätigte Adresse und einen Hinweis, sonst geht es per Post."""
    if db.execute(_RULE_RETRY, (delivery["id"], rule_journal.ACTOR)).fetchone():
        return "post", None, ", weil der erste Weg gescheitert ist"
    if delivery["kind"] in INTERNAL_KINDS or not auth.has_customer_access(identity.members(db, delivery["customer_id"])):
        return "post", None, ""
    if delivery["kind"] not in INFORMATIVE_KINDS and mail_addresses.state(db, delivery["customer_id"], today) != "confirmed":
        return "post", None, ", weil die E-Mail-Adresse nicht bestätigt ist"
    notice_id = mail_store.notify(db, delivery["customer_id"], delivery["recorded_at"], "document", today)
    if notice_id or delivery["kind"] in INFORMATIVE_KINDS:
        return "portal", notice_id, "" if notice_id else " ohne Hinweis per E-Mail"
    return "post", None, ", weil kein Hinweis per E-Mail möglich ist"


def policies_due(db, today):
    return list(dict.fromkeys([*deliveries.policies_due(db, today), *(item["policy_id"] for item in dunning.unproven_final_notices(db))]))


def _prove(db, policy_id, today, recorded):
    """Die letzte Mahnung geht zusätzlich als Brief mit Zustellnachweis hinaus, weil an ihrem Zugang die Kündigung hängt."""
    results = []
    for document in dunning.unproven_final_notices(db, policy_id):
        if _held(db, document):
            continue
        sent, day = receipts.send(db, document, today, recorded), receipts.collect(db, document["id"], today, recorded)
        if sent or day:
            results.append((f"Dokument {document['id']}, Brief mit Zustellnachweis: "
                            + ("Fehler beim Versand" if sent == "failed" else f"zugegangen am {day}" if day else "Nachweis steht aus"), None))
    return results


def open_documents(policy_id, document_ids, path=None):
    """Der Kunde hat diese Schreiben im Portal geöffnet. Festgehalten wird das nur, wo der Zugang nachzuweisen ist."""
    with closing(open_store(path)) as db:
        if not any(item["id"] in document_ids for item in dunning.unproven_final_notices(db, policy_id)):
            return
        with db:
            db.execute("BEGIN IMMEDIATE")
            recorded = clock.utc_now()
            for item in dunning.unproven_final_notices(db, policy_id):
                if item["id"] in document_ids:
                    receipts.opened(db, item["id"], clock.business_day(recorded), recorded)


def deliver_due(db, policy_id, today, recorded):
    """Ein Versuch je fälligem Auftrag des Vertrags. Liefert Protokolltexte."""
    results = _prove(db, policy_id, today, recorded)
    for delivery in deliveries.due(db, today, policy_id):
        if _held(db, delivery):
            continue
        channel, notice_id, note = _route(db, delivery, today)
        failure = deliveries.attempt(db, delivery, channel, today, recorded, notice_id)
        results.append((f"Dokument {delivery['document_id']}, {channels.LABELS[channel]}{note}: "
                        + (deliveries.FAILURES[failure] if failure else "zugestellt"), None))
    for delivery in deliveries.to_post(db, today, policy_id):
        if not _held(db, delivery):
            failure = deliveries.post(db, delivery, today, recorded)
            results.append((f"Dokument {delivery['document_id']}, Post, weil der Hinweis per E-Mail zurückkam: "
                            + (deliveries.FAILURES[failure] if failure else "zugestellt"), None))
    return results


def _current(db, delivery):
    state = "held" if delivery["state"] == "pending" and _held(db, delivery) else delivery["state"]
    return dict({key: delivery[key] for key in ("id", "document_id", "policy_id", "title", "recorded_at", "attempts")}, state=state,
                state_label=deliveries.STATES[state], failure_label=deliveries.FAILURES.get(delivery["failure"]))


def list_deliveries(path=None):
    with closing(open_store(path)) as db:
        found = [_current(db, item) for item in deliveries.open_orders(db)]
        unclear = [item for item in found if item["state"] != "pending"]
        counts = {state: sum(item["state"] == state for item in found) for state in ("pending", "held", "failed")}
        return {"counts": {**counts, **deliveries.finished_counts(db)}, "deliveries": unclear[:LIMIT], "total": len(unclear)}


def _decide(delivery_id, action, allowed, reason, actor, path):
    reason = text_input(reason, "Eine Begründung", required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        found = deliveries.open_orders(db, delivery_id)
        if not found:
            raise UnknownDelivery("Offener Versandauftrag nicht gefunden.")
        state = _current(db, found[0])["state"]
        if state not in allowed:
            raise ValueError(f"Das ist bei diesem Stand nicht möglich: {deliveries.STATES[state]}.")
        deliveries.decide(db, found[0], action, reason, actor, clock.utc_now())
    return list_deliveries(path)


def _retry_by_rule(db, delivery_id, today, recorded):
    """Gibt einen gescheiterten Versand einmal neu frei, dann per Post (B22). Ein veränderter Inhalt bleibt bei einer Person."""
    found = deliveries.open_orders(db, delivery_id)
    if not found or not oversight.may_run(db, DELIVERY_RETRIES, RETRIES.version):
        return False
    delivery = found[0]
    last = db.execute("SELECT MAX(effective_at) FROM document_delivery_attempts WHERE delivery_id = ?", (delivery_id,)).fetchone()[0]
    if _current(db, delivery)["state"] != "failed" or _held(db, delivery) or delivery["failure"] == "checksum" \
            or (date.fromisoformat(today) - date.fromisoformat(last)).days < RETRIES.after_days \
            or db.execute(_RULE_RETRY, (delivery_id, rule_journal.ACTOR)).fetchone():
        return False
    reason = f"Nach {RETRIES.after_days} Tagen einmal neu versucht, per Post."
    deliveries.decide(db, delivery, "retry", reason, rule_journal.ACTOR, recorded)
    rule_journal.record(db, DELIVERY_RETRIES, RETRIES.version, "delivery", delivery_id, "retried", reason,
                        {"document_id": delivery["document_id"], "failure": delivery["failure"], "last_attempt": last}, "§ 126b BGB",
                        recorded, policy_id=delivery["policy_id"])
    return True


def retry_failed(today=None, path=None):
    """Tageslauf: Liefert die Zahl der geprüften Aufträge, der neu freigegebenen und der Fehler."""
    changed = failed = 0
    with closing(open_store(path)) as db:
        day = today or clock.today()
        found = [item["id"] for item in deliveries.open_orders(db) if _current(db, item)["state"] == "failed"]
        for delivery_id in found:
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    changed += _retry_by_rule(db, delivery_id, day, clock.utc_now())
            except Exception as error:  # Ein fehlerhafter Auftrag hält die übrigen nicht auf.
                failed += 1
                print(f"Versandauftrag {delivery_id}: {type(error).__name__}, wird wiederholt.")
    return len(found), changed, failed


def retry_delivery(delivery_id, reason, actor, path=None):
    """Gibt weitere Versuche frei. Den nächsten unternimmt der Tageslauf."""
    return _decide(delivery_id, "retry", ("failed",), reason, actor, path)


def close_delivery(delivery_id, reason, actor, path=None):
    return _decide(delivery_id, "close", ("failed", "held"), reason, actor, path)


def document_deliveries(policy_id, path=None):
    with closing(open_store(path)) as db:
        return deliveries.by_policy(db, policy_id)
