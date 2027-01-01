"""Fehlende Dokumente nachträglich erzeugen, soweit ihre Angaben vollständig gespeichert sind.

Nur solange nach dem Ereignis nichts Weiteres am Vertrag geschehen ist, damit kein Schreiben einem späteren widerspricht.
"""
import json

from . import application_calculations, settlement
from ..modules.billing import installments
from ..modules.billing import service as billing
from ..modules.documents import service as documents
from ..modules.policies import holders, withdrawals
from ..modules.products.catalog import product_version


def _snapshot(db, event_id):
    return json.loads(db.execute("SELECT s.snapshot FROM domain_events e JOIN policy_snapshots s ON s.id = e.snapshot_id WHERE e.id = ?",
                                 (event_id,)).fetchone()[0])


def _issued(db, entry, snapshot, have, recorded):
    policy_id, created = entry["policy_id"], []
    holder = settlement.holder(db, policy_id, snapshot["effective_at"])
    if "policy" not in have and "calculation_id" in snapshot:
        quote = application_calculations.by_id(db, snapshot["calculation_id"])["quote"]
        document_id = documents.create_policy_document(
            db, dict(snapshot, policy_id=policy_id), quote, holder, recorded, product_version(quote["product"], quote["version"]),
            installments.terms_at(db, policy_id, snapshot["effective_at"])["frequency"],
            withdrawals.early_start_agreed(db, snapshot["application_id"]), reissued=True)
        # Fehlt auch die Belehrung, beginnt die Widerrufsfrist erst mit diesem Schein.
        if not db.execute("SELECT 1 FROM withdrawal_instructions WHERE policy_id = ?", (policy_id,)).fetchone():
            withdrawals.instruct(db, policy_id, document_id, recorded)
        created.append("policy")
    if "invoice" not in have:
        parts = installments.by_invoice(db, policy_id)
        for invoice in billing.list_invoices(db, policy_id):
            if not db.execute("SELECT 1 FROM documents WHERE invoice_id = ?", (invoice["id"],)).fetchone():
                documents.create_invoice_document(
                    db, dict(invoice, policy_id=policy_id, recorded_at=recorded, installments=parts.get(invoice["id"], [])),
                    settlement.recipient(db, invoice["customer_id"]), reissued=True)
                created.append("invoice")
    return created


def _cancelled(db, entry, snapshot, have, recorded):
    # Kündigungen des Versicherers und Todesfälle haben eigene Schreiben mit Angaben, die hier fehlen.
    if have & {"cancellation", "death", "reinstatement"} or snapshot.get("cancelled_by") != "customer":
        return []
    documents.create_cancellation_document(db, entry["policy_id"], snapshot,
                                           settlement.holder(db, entry["policy_id"], snapshot["effective_at"]), recorded, reissued=True)
    return ["cancellation"]


_CREATORS = {"PolicyIssued": _issued, "PolicyCancelled": _cancelled}


def reissue(db, entry, recorded):
    """Liefert die Arten der erzeugten Dokumente."""
    create, policy_id = _CREATORS.get(entry["kind"]), entry["policy_id"]
    if create is None or not db.execute("SELECT 1 FROM issued_policies WHERE id = ?", (policy_id,)).fetchone() or db.execute(
            "SELECT 1 FROM domain_events WHERE policy_id = ? AND recorded_at > ?", (policy_id, entry["recorded_at"])).fetchone():
        return []
    snapshot = _snapshot(db, entry["event_id"])
    if snapshot.get("erased") or not holders.holder_at(db, policy_id, snapshot["effective_at"]):
        return []
    have = {row[0] for row in db.execute("SELECT kind FROM documents WHERE policy_id = ? AND recorded_at >= ?",
                                         (policy_id, entry["recorded_at"]))}
    return create(db, entry, snapshot, have, recorded)
