"""Abrechnung und Unterlagen nach einer Vertragsänderung, in derselben Transaktion."""
import json

from . import application_calculations as calculations
from . import clock
from ..modules.billing import dunning
from ..modules.billing import service as billing
from ..modules.customers import deaths, identity
from ..modules.customers.privacy import erasure_journal
from ..modules.customers.service import ADDRESS_FIELDS
from ..modules.documents import service as documents
from ..modules.policies import adjustments, cancellations, endorsements, holders, renewals, tariffs, withdrawals


def recipient(db, customer_id):
    """Aktueller Stand eines Kunden, nach Zusammenführung der Zielkunde."""
    root = identity.canonical(db, customer_id)
    return dict(identity.version_at(db, root), id=root)


def reachable(db, customer_id):
    """Empfänger eines Schreibens zu einem Streit und ob es an die Kontaktperson aus einer Todesfallmeldung geht."""
    person = recipient(db, customer_id)
    report = deaths.active(db, person["id"])
    if report is None:
        return person, False
    return dict({field: report["contact_" + field] for field in ADDRESS_FIELDS}, id=person["id"]), True


def holder(db, policy_id, day=None):
    """Versicherungsnehmer zum Datum, ohne Angabe der heutige."""
    return recipient(db, holders.holder_at(db, policy_id, day or clock.today()))


def own_policies(db, customer_id, today):
    """Verträge, die dieser Kunde hält oder hielt und deren Daten noch bestehen."""
    members = identity.members(db, customer_id)
    return [policy_id for policy_id in holders.ever_held(db, members) if holders.visible_tenures(db, policy_id, customer_id, today)
            and not erasure_journal.contract_erased(db, policy_id, members)]


def settle(db, policy_id, recorded):
    """Nachbelastung oder Gutschrift samt Dokument, sofern sich der geschuldete Beitrag geändert hat."""
    for invoice in billing.settle(db, policy_id, recorded, withdrawals.premium_limit(db, policy_id)):
        documents.create_invoice_document(db, invoice, recipient(db, invoice["customer_id"]))
    dunning.close_settled(db, policy_id, clock.business_day(recorded), recorded)


def waive(db, invoice_id, amount, recorded):
    """Verzicht auf Beitrag samt Dokument."""
    invoice = billing.waive(db, invoice_id, amount, recorded)
    documents.create_invoice_document(db, invoice, recipient(db, invoice["customer_id"]))
    dunning.close_settled(db, invoice["policy_id"], clock.business_day(recorded), recorded)
    return invoice


def dunning_notices(db, policy_id, today, recorded):
    return dunning.advance(db, policy_id, today, recorded)


def follow_up(db, policy_id, today, recorded):
    """Rechnungen samt Dokument für die nächsten Versicherungsjahre."""
    invoices = billing.create_follow_up_invoices(db, policy_id, today, recorded)
    for invoice in invoices:
        documents.create_invoice_document(db, invoice, recipient(db, invoice["customer_id"]))
    return invoices


def endorsement_letters(db, policy_id, recorded):
    """Ein Nachtrag je Änderung, deren Vertragsstand in diesem Vorgang neu gespeichert wurde."""
    for change in db.execute("""
        SELECT c.*, v.snapshot, EXISTS (
            SELECT 1 FROM policy_versions o WHERE o.policy_id = v.policy_id AND o.change_key = v.change_key AND o.id < v.id
        ) AS updated, COALESCE(p.premium, a.premium) AS premium, COALESCE(p.currency, a.currency) AS currency
        FROM policy_versions v JOIN policy_changes c ON c.id = v.change_key
        LEFT JOIN policy_premium_calculations p ON p.id = json_extract(v.snapshot, '$.policy_calculation_id')
        LEFT JOIN application_calculations a ON a.id = json_extract(v.snapshot, '$.calculation_id')
        WHERE v.policy_id = ? AND v.recorded_at = ? AND v.operation = 'upsert'
        ORDER BY v.effective_at, v.id
    """, (policy_id, recorded)).fetchall():
        if change["kind"] == "holder":
            _holder_letters(db, policy_id, change, recorded)
            continue
        if change["kind"] == "renewal":
            _renewal_letter(db, policy_id, change, recorded)
            continue
        snapshot = json.loads(change["snapshot"])
        if change["kind"] == "adjustment":
            # Die erste Mitteilung erstellt der Vorgang selbst, auch wenn die Anpassung erst mit der Verlängerung gilt.
            announced = adjustments.announced(db, change["id"])
            if snapshot["repriced"] and (change["updated"] or change["premium"] != announced["premium"]):
                adjustment_letter(db, policy_id, change["id"], change["premium"], recorded, updated=True)
            continue
        documents.create_endorsement(db, policy_id, change, change["premium"], change["currency"], snapshot["repriced"],
                                     holder(db, policy_id, change["effective_at"]),
                                     recorded, updated=bool(change["updated"]),
                                     benefits=tariffs.calculation(db, snapshot)["quote"] if change["kind"] == "tariff" else None)


def adjustment_letter(db, policy_id, change_id, premium, recorded, *, updated=False):
    announced = adjustments.announced(db, change_id)
    documents.create_adjustment_document(db, policy_id, dict(announced, premium=premium),
                                         holder(db, policy_id, announced["effective_at"]), recorded, updated=updated)


def _renewal_letter(db, policy_id, change, recorded):
    snapshot = json.loads(change["snapshot"])
    quote = calculations.by_id(db, snapshot["calculation_id"])["quote"]
    # Eine Beitragsanpassung zum selben Tag gehört zum mitgeteilten Beitrag.
    premium = tariffs.calculation(db, endorsements.state_at(db, policy_id, change["effective_at"])[0])["quote"]["premium"]
    product = tariffs.version_of(snapshot, quote)
    documents.create_renewal_document(
        db, policy_id, change["effective_at"], change["renewed_until"], premium, change["currency"],
        product.termination_terms.cancellation_notice_days, cancellations.only_at_year_end(product),
        holder(db, policy_id, change["effective_at"]), recorded, updated=bool(change["updated"]))


def _holder_letters(db, policy_id, change, recorded):
    previous = db.execute("SELECT previous_customer_id FROM change_reviews WHERE change_id = ?",
                          (change["id"],)).fetchone()[0]
    quote = tariffs.calculation(db, json.loads(change["snapshot"]))["quote"]
    documents.create_holder_documents(db, policy_id, change, change["premium"], quote,
                                      json.loads(change["snapshot"]).get("effective_until"),
                                      None if deaths.active(db, previous) else recipient(db, previous),
                                      recipient(db, change["customer_id"]), recorded, updated=bool(change["updated"]),
                                      renews=renewals.renews(db, policy_id))
