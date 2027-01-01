"""Ordnet einen Umsatz des Kontoauszugs zu. Die Regel bucht nur, was eindeutig ist, und nennt sonst den Grund und die möglichen Zahler.

Was der Zahler nennt, geht vor. Ohne Angabe zählt nur ein bekanntes Konto mit genau einer offenen Forderung in dieser Höhe. Ein Name allein bucht nie.
"""
import re
from datetime import date
from decimal import Decimal

from . import journal, orders
from ..billing import payments
from ..claims import repository as claims
from ..customers import identity
from ..customers.privacy import erasure_journal
from ..policies import holders

RULESET = "bank-matching-demo-v1"
LINK_DAYS = 5  # So weit dürfen Handbuchung und Umsatz auseinanderliegen
_GAP = r"[\s\-./]*"
_INVOICE = re.compile(rf"(?<![A-Z])RE{_GAP}(\d{{4}}){_GAP}(\d{{6}})(?!\d)")
_CLAIM = re.compile(rf"(?<![A-Z])SCH{_GAP}(\d{{4}}){_GAP}(\d{{6}})(?!\d)")
_POLICY = re.compile(r"(?<![0-9A-F])([0-9A-F]{8})-?([0-9A-F]{4})-?([0-9A-F]{4})-?([0-9A-F]{4})-?([0-9A-F]{12})(?![0-9A-F])")
_MANDATE = re.compile(r"(?<![A-Z])KIV-?([0-9A-F]{16})(?![0-9A-F])")


def _found(pattern, text, build):
    """Banken brechen lange Texte um. Erst zählt der Text wie geschrieben, dann ohne Leerzeichen."""
    hits = pattern.findall(text) or pattern.findall(re.sub(r"\s", "", text))
    return list(dict.fromkeys(build(hit) for hit in hits))


def _unclear(reason, candidates=None, **more):
    return {"outcome": None, "reason": reason, "candidates": candidates or {}, **more}


def _references(db, entry):
    """Was der Zahler nennt und wir kennen: Rechnungen, Schäden und Verträge."""
    text = " ".join(filter(None, (entry["purpose"], entry["end_to_end"], entry["mandate_reference"]))).upper()
    invoices = [row for number in _found(_INVOICE, text, lambda hit: "RE-{}-{}".format(*hit))
                if (row := db.execute("SELECT id, number, policy_id, customer_id, amount FROM invoices WHERE number = ?", (number,)).fetchone())]
    damages = [row[0] for number in _found(_CLAIM, text, lambda hit: "SCH-{}-{}".format(*hit))
               if (row := db.execute("SELECT id FROM claims WHERE number = ?", (number,)).fetchone())]
    contracts = {row[0]: None for policy in _found(_POLICY, text, lambda hit: "-".join(hit).lower())
                 if (row := db.execute("SELECT id FROM issued_policies WHERE id = ?", (policy,)).fetchone())}
    for reference in _found(_MANDATE, text, lambda hit: "KIV-" + hit):
        row = db.execute("SELECT policy_id, customer_id FROM sepa_mandates WHERE reference = ?", (reference,)).fetchone()
        if row:
            contracts[row["policy_id"]] = identity.canonical(db, row["customer_id"])
    return invoices, damages, contracts


def _known_payers(db, iban):
    """Kunden, die dieses Konto schon verwendet haben."""
    if not iban:
        return set()
    return {identity.canonical(db, row[0]) for row in db.execute("""
        SELECT customer_id FROM sepa_mandates WHERE iban = :iban UNION
        SELECT a.customer_id FROM bank_assignments a JOIN bank_entries e ON e.id = a.entry_id
        WHERE e.iban = :iban AND e.direction = 'credit' AND a.outcome IN ('booked', 'linked') AND a.customer_id IS NOT NULL""", {"iban": iban})}


def _named(db, name):
    """Kunden mit genau diesem Namen, auch in der Form „Nachname, Vorname“."""
    if not name:
        return set()
    last, _, first = name.partition(",")
    whole = " ".join((f"{first} {last}" if first else name).split()).casefold()
    return {identity.canonical(db, row[0]) for row in db.execute("SELECT id FROM customers WHERE norm_first_name || ' ' || norm_last_name = ?", (whole,))}


def _open_charges(current):
    return [Decimal(part["open"]) for invoice in current["invoices"] for part in (invoice["installments"] or [invoice]) if Decimal(part["open"]) > 0]


def _owes(db, policy_id, customer_id, amount, today):
    current = payments.account(db, policy_id, today, customer_id)
    return amount == Decimal(current["balance"]) or amount in _open_charges(current)


def _by_amount(db, amount, today):
    """Kunden, die genau diesen Betrag schulden. Sie gelten nur als mögliche Zahler, gebucht wird danach nicht."""
    rows = db.execute("""
        SELECT policy_id, customer_id FROM invoices WHERE kind <> 'goodwill' AND amount = :amount UNION
        SELECT i.policy_id, i.customer_id FROM invoice_installments p JOIN invoices i ON i.id = p.invoice_id WHERE p.amount = :amount""", {"amount": str(amount)}).fetchall()
    return {identity.canonical(db, row["customer_id"]) for row in rows if _owes(db, row["policy_id"], identity.canonical(db, row["customer_id"]), amount, today)}


def _candidates(db, entry, named, payers, today):
    """Mögliche Zahler mit dem stärksten Hinweis."""
    found = {}
    for basis, people in (("reference", named), ("iban", payers), ("name", _named(db, entry["party_name"])),
                          ("amount", _by_amount(db, Decimal(entry["amount"]), today) if entry["direction"] == "credit" else ())):
        for customer_id in people:
            found.setdefault(customer_id, basis)
    return found


def _holder_account(db, policy_id, customer_id, today):
    """Wessen Konto zu einem genannten Vertrag gemeint ist: der einzige Beteiligte oder der einzige mit offenem Betrag."""
    if customer_id:
        return customer_id
    parties = holders.parties(db, policy_id, today)
    owing = [party for party in parties if Decimal(payments.account(db, policy_id, today, party)["balance"]) > 0]
    return parties[0] if len(parties) == 1 else owing[0] if len(owing) == 1 else None


def book(db, entry, policy_id, customer_id, invoice, reason):
    """Buchung des Eingangs. Hat ihn schon jemand von Hand erfasst, wird er nur verbunden."""
    day = date.fromisoformat(entry["valued_on"])
    close = [(abs((date.fromisoformat(row["effective_at"]) - day).days), row["id"]) for row in journal.unlinked_receipts(db, policy_id, identity.members(db, customer_id), entry["amount"])]
    close = sorted(item for item in close if item[0] <= LINK_DAYS)
    target = {"policy_id": policy_id, "customer_id": customer_id}
    if close:
        return {"outcome": "linked", "payment_id": close[0][1], "reason": "Der Eingang war schon von Hand gebucht.", **target}
    return {"outcome": "booked", "invoice_id": invoice and invoice["id"], "reason": reason, **target}


def _claim(db, claim_id, amount):
    claim = claims.get(db, claim_id)
    items = [item for item in claim["items"] if Decimal(item["reclaim"]) >= amount]
    return claim, items[0] if len(items) == 1 else None


def _credit(db, entry, today):
    amount = Decimal(entry["amount"])
    number = next(iter(orders.NUMBER.findall(f"{entry['end_to_end'] or ''} {entry['purpose'] or ''}".upper())), None)
    order = number and orders.by_number(db, number)
    if order:
        done = orders.outcome(db, order["id"])
        if Decimal(order["amount"]) != amount or done & {"returned_payout"}:
            return _unclear("order_mismatch")
        return {"outcome": "returned_payout", "order": order, "reason": "Die Auszahlung kam zurück."} if order["kind"] == "premium" else _unclear("order_returned")
    invoices, damages, contracts = _references(db, entry)
    payers = _known_payers(db, entry["iban"])
    named = {identity.canonical(db, row["customer_id"]) for row in invoices} | {identity.canonical(db, claims.get(db, claim)["customer_id"]) for claim in damages} \
        | {owner for policy, known in contracts.items() if (owner := _holder_account(db, policy, known, today))}
    possible = lambda: _candidates(db, entry, named, payers, today)  # noqa: E731
    policies = {row["policy_id"] for row in invoices} | set(contracts)
    if len(invoices) > 1 or len(damages) > 1 or damages and invoices or len(policies) > 1:
        return _unclear("conflict", possible())
    if damages:
        claim, item = _claim(db, damages[0], amount)
        return {"outcome": "repaid", "claim": claim, "item": item, "reason": f"Der Zahler nennt Schaden {claim['number']}."} if item else _unclear("no_claim", possible())
    if policies:
        policy_id, invoice = next(iter(policies)), invoices[0] if invoices else None
        customer_id = identity.canonical(db, invoice["customer_id"]) if invoice else _holder_account(db, policy_id, contracts[policy_id], today)
        if customer_id and erasure_journal.contract_erased(db, policy_id, identity.members(db, customer_id)):
            return _unclear("erased")
        if invoice and Decimal(invoice["amount"]) <= 0:
            return _unclear("not_payable", possible())
        # Nennt ein bekannter Zahler die Rechnung eines anderen und passt der Betrag nicht, ist eher die Nummer falsch.
        if customer_id is None or payers and customer_id not in payers and not _owes(db, policy_id, customer_id, amount, today):
            return _unclear("ambiguous", possible())
        return book(db, entry, policy_id, customer_id, invoice, f"Der Zahler nennt Rechnung {invoice['number']}." if invoice else "Der Zahler nennt den Vertrag.")
    targets = {(policy, customer) for customer in payers for policy in holders.ever_held(db, identity.members(db, customer))
               if customer in holders.parties(db, policy, today) and not erasure_journal.contract_erased(db, policy, identity.members(db, customer))
               and (_owes(db, policy, customer, amount, today) or journal.unlinked_receipts(db, policy, identity.members(db, customer), entry["amount"]))}
    if len(targets) == 1:
        return book(db, entry, *next(iter(targets)), None, "Bekanntes Konto mit genau einer offenen Forderung in dieser Höhe.")
    return _unclear("ambiguous" if targets else "unknown", possible())


def _returned(db, entry, today):
    """Rücklastschrift: Die Kennung des Einzugs oder Vertrag und Betrag müssen genau einen Eingang treffen."""
    found = journal.receipt_of(db, entry["end_to_end"], entry["amount"]) if entry["end_to_end"] else []
    _, _, contracts = _references(db, entry)
    if not found:
        found = [dict(row) for policy in contracts for row in db.execute("""
            SELECT * FROM payments p WHERE p.policy_id = ? AND p.kind = 'receipt' AND p.amount = ? AND p.effective_at <= ?
              AND NOT EXISTS (SELECT 1 FROM payments x WHERE x.related_payment_id = p.id)""", (policy, entry["amount"], entry["valued_on"]))]
    if len(found) == 1:
        return {"outcome": "charged_back", "payment": found[0], "reason": f"Rücklastschrift, Grund der Bank: {entry['return_code'] or 'nicht genannt'}"}
    people = {owner for policy, known in contracts.items() if (owner := _holder_account(db, policy, known, today))}
    return _unclear("return_unmatched", _candidates(db, entry, people, _known_payers(db, entry["iban"]), today))


def _debit(db, entry, today):
    if entry["return_code"]:
        return _returned(db, entry, today)
    number = next(iter(orders.NUMBER.findall(f"{entry['end_to_end'] or ''} {entry['purpose'] or ''}".upper())), None)
    order = number and orders.by_number(db, number)
    if not order:
        return _unclear("debit_unknown")
    if Decimal(order["amount"]) != Decimal(entry["amount"]) or orders.outcome(db, order["id"]):
        return _unclear("order_mismatch")
    return {"outcome": "confirmed", "order": order, "reason": "Die Bank hat den Zahlungsauftrag ausgeführt."}


def decide(db, entry, today):
    """``outcome`` mit Ziel und Grund. Bei ``None`` nennt ``reason`` einen Schlüssel aus ``journal.REASONS`` und ``candidates`` die möglichen Zahler."""
    return (_credit if entry["direction"] == "credit" else _debit)(db, entry, today)


def to_ask(candidates):
    """Der einzige Kunde, auf den mehr als der Betrag hinweist, sonst ``None``. Mehrere zu fragen verriete die Zahlung eines anderen."""
    hinted = [customer for customer, basis in candidates.items() if basis != "amount"]
    return hinted[0] if len(hinted) == 1 else None
