"""Unveränderliche Textdokumente zu Policen und Rechnungen."""
import hashlib
from decimal import Decimal
from uuid import uuid4

NOTICE = "Fiktives Demodokument ohne Rechtswirkung. Steuern werden nicht gesondert ausgewiesen."


def _store(db, policy_id, kind, title, lines, recorded, invoice_id=None):
    content = "\n".join([title, "", *lines, "", NOTICE]) + "\n"
    document_id = str(uuid4())
    db.execute("""
        INSERT INTO documents (id, policy_id, invoice_id, kind, title, content, sha256, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (document_id, policy_id, invoice_id, kind, title, content,
          hashlib.sha256(content.encode()).hexdigest(), recorded, recorded[:10]))
    return document_id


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


FREQUENCY_LABELS = {"yearly": "jährlich", "quarterly": "vierteljährlich", "monthly": "monatlich"}

CHANGE_LABELS = (("family", "Familienstand"), ("children", "Kinder"), ("street", "Straße"),
                 ("house_number", "Hausnummer"), ("postal_code", "Postleitzahl"), ("city", "Ort"),
                 ("birth_date", "Geburtsdatum"))


def create_endorsement(db, policy_id, change, premium, currency, repriced, customer, recorded, *, updated=False):
    """Nachtrag zum Versicherungsschein für eine wirksame Vertragsänderung."""
    title = ("Aktualisierter Nachtrag " if updated else "Nachtrag ") + "zum Versicherungsschein " + policy_id
    changed = [f"- {label}: {'Paar' if change[field] == 'Couple' else change[field]}"
               for field, label in CHANGE_LABELS if change[field] is not None]
    _store(db, policy_id, "endorsement", title, [
        *_name_and_address(customer), "",
        f"Wirksam ab: {change['effective_at']}",
        "Neue Angaben:", *changed,
        f"Jahresbeitrag ab diesem Datum: {premium} {currency}",
        "Der Beitrag wurde neu berechnet." if repriced else "Die Änderung wirkt sich nicht auf den Beitrag aus.",
    ], recorded)


def create_cancellation_document(db, policy_id, snapshot, customer, recorded, *, updated=False):
    title = ("Aktualisierte Kündigungsbestätigung " if updated else "Kündigungsbestätigung ") + policy_id
    _store(db, policy_id, "cancellation", title, [
        *_name_and_address(customer), "",
        f"Der Vertrag endet zum {snapshot['effective_at']}. Ab diesem Tag besteht kein Versicherungsschutz mehr.",
        f"Grund: {snapshot['cancellation_reason']}",
    ], recorded)


def create_insurer_cancellation_document(db, policy_id, snapshot, customer, recorded):
    _store(db, policy_id, "cancellation", "Kündigung durch den Versicherer " + policy_id, [
        *_name_and_address(customer), "",
        f"Wir kündigen den Vertrag zum {snapshot['effective_at']}. Ab diesem Tag besteht kein Versicherungsschutz mehr.",
        f"Grund: {snapshot['cancellation_reason']}",
    ], recorded)


def create_reinstatement_document(db, policy_id, effective, customer, recorded):
    _store(db, policy_id, "reinstatement", "Rücknahme der Kündigung " + policy_id, [
        *_name_and_address(customer), "",
        f"Die Kündigung zum {effective} wurde zurückgenommen. Der Vertrag besteht unverändert fort.",
    ], recorded)


INVOICE_TITLES = {"premium": "Beitragsrechnung ", "adjustment": "Nachbelastung ", "credit": "Gutschrift "}


def create_invoice_document(db, invoice, customer):
    title = INVOICE_TITLES[invoice["kind"]] + invoice["number"]
    basis = []
    if "segments" in invoice:
        basis = ["Berechnung:", *(f"- {s['period_from']} bis {s['period_to']} (ausschließlich): {s['amount']} "
                                  f"{invoice['currency']} bei {s['annual_premium']} {invoice['currency']} Jahresbeitrag"
                                  for s in invoice["segments"])]
    if "billed" in invoice:
        basis += [f"Beitrag für den Zeitraum: {invoice['owed']} {invoice['currency']}",
                  f"Bisher berechnet: {invoice['billed']} {invoice['currency']}"]
    if Decimal(invoice.get("surcharge_percent") or 0):
        basis.append(f"Im Betrag enthalten: {invoice['surcharge_percent']} % Zuschlag für die Zahlweise")
    parts = invoice.get("installments") or []
    _store(db, invoice["policy_id"], "invoice", title, [
        *_name_and_address(customer), "",
        f"Police: {invoice['policy_id']}",
        f"Zeitraum: {invoice['period_from']} bis {invoice['period_to']} (ausschließlich)",
        *basis,
        f"Betrag: {invoice['amount']} {invoice['currency']}",
        *([f"Zahlbar in {len(parts)} Raten:",
           *(f"- {r['position']}. Rate, fällig am {r['due_date']}: {r['amount']} {invoice['currency']}" for r in parts)]
          if parts else [f"Fällig am: {invoice['due_date']}"]),
    ], invoice["recorded_at"], invoice["id"])


def create_payment_frequency_document(db, policy_id, frequency, effective, surcharge, customer, recorded):
    _store(db, policy_id, "payment_terms", "Zahlweise zu Police " + policy_id, [
        *_name_and_address(customer), "",
        f"Zahlweise ab {effective}: {FREQUENCY_LABELS[frequency]}",
        f"Zuschlag: {surcharge} %",
        "Bereits erstellte Rechnungen und ihre Fälligkeiten bleiben unverändert.",
    ], recorded)


def create_mandate_document(db, policy_id, mandate, customer, recorded, *, revoked=False):
    title = "Widerruf des Lastschriftmandats " if revoked else "Lastschriftmandat "
    _store(db, policy_id, "mandate", title + mandate["reference"], [
        *_name_and_address(customer), "",
        f"Police: {policy_id}",
        f"Kontoinhaber: {mandate['account_holder']}",
        f"IBAN: {mandate['iban']}",
        f"Das Mandat endet am {recorded[:10]}." if revoked else f"Erteilt am: {mandate['effective_at']}",
        "In dieser Demo wird nichts eingezogen. Bitte überweisen Sie fällige Beträge.",
    ], recorded)


def create_dunning_document(db, policy_id, stage, final, charges, amount, currency, deadline, customer, recorded):
    """Mahnung mit den noch offenen Forderungen. Gebühren werden nicht erhoben."""
    return _store(db, policy_id, "dunning", f"{stage}. Mahnung zu Police {policy_id}", [
        *_name_and_address(customer), "",
        "Folgende Beträge sind überfällig:",
        *(f"- {c['label']}, fällig am {c['due']}: noch offen {c['open']} {currency}" for c in charges),
        f"Gesamtbetrag: {amount} {currency}. Es entstehen keine Mahngebühren.",
        f"Bitte zahlen Sie bis zum {deadline}.",
        *(["Dies ist die letzte Mahnung. Danach wird geprüft, ob der Vertrag gekündigt wird."] if final else []),
    ], recorded)


def list_documents(db, policy_id):
    return [dict(row) for row in db.execute("""
        SELECT id, invoice_id, kind, title, content, sha256, recorded_at FROM documents
        WHERE policy_id = ? ORDER BY recorded_at, rowid
    """, (policy_id,))]
