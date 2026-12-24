"""Unveränderliche Textdokumente zu Policen und Rechnungen."""
import hashlib
from uuid import uuid4

NOTICE = "Fiktives Demodokument ohne Rechtswirkung. Steuern werden nicht gesondert ausgewiesen."


def _store(db, policy_id, kind, title, lines, recorded, invoice_id=None):
    content = "\n".join([title, "", *lines, "", NOTICE]) + "\n"
    db.execute("""
        INSERT INTO documents (id, policy_id, invoice_id, kind, title, content, sha256, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (str(uuid4()), policy_id, invoice_id, kind, title, content,
          hashlib.sha256(content.encode()).hexdigest(), recorded, recorded[:10]))


def _name_and_address(customer):
    return [f"{customer['first_name']} {customer['last_name']}",
            f"{customer['street']} {customer['house_number']}",
            f"{customer['postal_code']} {customer['city']}"]


def create_policy_document(db, policy, quote, customer, recorded):
    benefits = [f"- {item['title']}: {item['description']}"
                + (f" (bis {item['limit']} {quote['currency']})" if item.get("limit") else "")
                for item in quote.get("contents", [])]
    _store(db, policy["policy_id"], "policy", "Versicherungsschein " + policy["policy_id"], [
        *_name_and_address(customer), "",
        f"Produkt: {quote['product']} · Tarif {quote['version']}",
        f"Beginn: {policy['effective_at']}",
        f"Ende: {policy.get('effective_until') or 'offen'}",
        f"Jahresbeitrag: {quote['premium']} {quote['currency']}",
        "", "Leistungen:", *(benefits or ["- siehe Produktbeschreibung"]),
    ], recorded)


def create_invoice_document(db, invoice, customer):
    title = ("Gutschrift " if invoice["kind"] == "credit" else "Beitragsrechnung ") + invoice["number"]
    _store(db, invoice["policy_id"], "invoice", title, [
        *_name_and_address(customer), "",
        f"Police: {invoice['policy_id']}",
        f"Zeitraum: {invoice['period_from']} bis {invoice['period_to']} (ausschließlich)",
        f"Betrag: {invoice['amount']} {invoice['currency']}",
        f"Fällig am: {invoice['due_date']}",
    ], invoice["recorded_at"], invoice["id"])


def list_documents(db, policy_id):
    return [dict(row) for row in db.execute("""
        SELECT id, invoice_id, kind, title, content, sha256, recorded_at FROM documents
        WHERE policy_id = ? ORDER BY recorded_at, rowid
    """, (policy_id,))]
