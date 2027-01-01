"""Zahlungsjournal und offene Posten eines Vertrags, getrennt je Kunde.

Buchungen sind unveränderlich. Welche Zahlung welche Rechnung ausgleicht, wird bei jeder Abfrage aus
Rechnungen und Buchungen abgeleitet und nicht gespeichert. Beträge sind aus Sicht des Versicherers:
positiv sind Zahlungseingänge, negativ Auszahlungen und zurückgebuchte Eingänge.
"""
import re
from datetime import date
from decimal import ROUND_DOWN, Decimal
from itertools import groupby
from uuid import uuid4

from . import burdens, installments
from ..customers import identity
from ..policies import holders
from ...database.clock import business_day

ALLOCATION_RULESET = "allocation-demo-v4"
DEFAULT_CURRENCY = "EUR"
REVERSALS = ("chargeback", "correction")
MAX_TEXT = 200
ZERO = Decimal("0.00")
_AMOUNT = re.compile(r"[0-9]{1,9}(\.[0-9]{1,2})?")


def positive_amount(value):
    if not isinstance(value, str) or not _AMOUNT.fullmatch(value) or not Decimal(value):
        raise ValueError("Der Betrag muss größer als null sein und höchstens zwei Nachkommastellen haben.")
    return Decimal(value).quantize(ZERO)


def text_input(value, label, *, required=False):
    if value is not None and not isinstance(value, str):
        raise ValueError(f"{label} muss ein Text sein.")
    value = (value or "").strip()
    if required and not value:
        raise ValueError(f"{label} wird benötigt.")
    if len(value) > MAX_TEXT:
        raise ValueError(f"{label} darf höchstens {MAX_TEXT} Zeichen enthalten.")
    return value or None


def _booking_day(value, recorded):
    if value > business_day(recorded):
        raise ValueError("Das Buchungsdatum darf nicht in der Zukunft liegen.")
    return value


def party(db, policy_id, customer_id, today):
    """Kunde, dessen Konto gemeint ist. Ohne Angabe der heutige Versicherungsnehmer."""
    if not db.execute("SELECT 1 FROM issued_policies WHERE id = ?", (policy_id,)).fetchone():
        raise ValueError("Police nicht gefunden.")
    known = holders.parties(db, policy_id, today)
    if customer_id is None:
        return known[0]
    root = identity.canonical(db, customer_id) if isinstance(customer_id, str) else None
    if root not in known:
        raise ValueError("Der Kunde hat zu diesem Vertrag kein Konto.")
    return root


def _rows(db, policy_id, customer_id):
    ids = [row[0] for row in db.execute("""
        SELECT customer_id FROM invoices WHERE policy_id = ? UNION SELECT customer_id FROM payments WHERE policy_id = ?
    """, (policy_id, policy_id)) if holders.same(db, row[0], customer_id)]
    marks = ", ".join("?" for _ in ids)
    invoices = [dict(row) for row in db.execute(f"""
        SELECT id, number, kind, recorded_at, due_date, period_from, period_to, amount, currency,
               net_amount, tax_rate, tax_amount
        FROM invoices WHERE policy_id = ? AND customer_id IN ({marks}) ORDER BY recorded_at, rowid
    """, (policy_id, *ids))]
    parts = installments.by_invoice(db, policy_id)
    for invoice in invoices:
        invoice["installments"] = parts.get(invoice["id"], [])
    payments = [dict(row) for row in db.execute(f"""
        SELECT id, kind, amount, currency, invoice_id, related_payment_id, reference, reason,
               recorded_by, recorded_at, effective_at
        FROM payments WHERE policy_id = ? AND customer_id IN ({marks}) ORDER BY recorded_at, rowid
    """, (policy_id, *ids))]
    return invoices, payments


def _entries(invoices, payments):
    """Forderungen (positiv) und Guthaben (negativ) in der Reihenfolge ihrer Erfassung."""
    reversed_ids = {p["related_payment_id"] for p in payments if p["related_payment_id"]}
    # Eine Rechnung in Raten nimmt mit jeder Rate einzeln teil, eine andere als Ganzes.
    entries = [{"id": part["id"], "source": i["id"], "type": "invoice", "open": Decimal(part["amount"]),
                "due": part["due_date"], "recorded_at": i["recorded_at"], "period": i["period_from"],
                "target": None, "part": part.get("position"), "waived": i["kind"] == "goodwill"}
               for i in invoices for part in i.get("installments") or [i]]
    # Eine Buchung und ihre Gegenbuchung heben sich auf und nehmen an der Verrechnung nicht teil.
    entries += [{"id": p["id"], "source": p["id"], "part": None, "waived": False, "type": "payment", "open": -Decimal(p["amount"]), "due": p["effective_at"],
                 "recorded_at": p["recorded_at"], "period": None, "target": p["invoice_id"]}
                for p in payments if p["id"] not in reversed_ids and not p["related_payment_id"]]
    return sorted(entries, key=lambda entry: entry["recorded_at"])


def _preferred(credit, charge):
    """Zahlungen gleichen zuerst die angegebene Rechnung aus, Gutschriften zuerst ihren Zeitraum."""
    if credit["target"]:
        return charge["source"] == credit["target"]
    return credit["period"] is not None and credit["period"] == charge["period"]


def _rank(entry, other, burdened):
    """Vorrang einer Forderung oder eines Guthabens. Gleicher Rang wird verhältnismäßig bedient.

    Ohne Bestimmung gilt § 366 Abs. 2 BGB: erst fällige, dann den Kunden stärker belastende, dann ältere Forderungen. Sicherheiten gibt es nicht.
    Eine Gutschrift mindert dagegen zuerst die letzten Raten ihres Zeitraums. Ein Verzicht betrifft den bereits
    geforderten Beitrag und gleicht deshalb die ältesten Raten aus.
    """
    due = date.fromisoformat(other["due"]).toordinal()
    if entry["open"] > 0:
        return not _preferred(other, entry), False, False, due
    if _preferred(entry, other):
        latest_first = entry["type"] == "invoice" and other["part"] and not entry["waived"]
        return False, False, False, -due if latest_first else due
    return True, other["due"] > entry["due"], burdened.get(other["id"], entry["due"] + "~") > entry["due"], due


def _shares(amount, charges):
    """Teilt einen Betrag nach der Höhe gleichrangiger Forderungen. Restcents gehen an die zuerst erfassten."""
    total = sum(charge["open"] for charge in charges)
    if amount >= total:
        return [charge["open"] for charge in charges]
    shares = [(amount * charge["open"] / total).quantize(ZERO, ROUND_DOWN) for charge in charges]
    rest = amount - sum(shares)
    for n, charge in enumerate(charges):
        extra = min(rest, charge["open"] - shares[n])
        shares[n], rest = shares[n] + extra, rest - extra
    return shares


def _allocate(entries, burdened):
    """Verrechnet jeden Eintrag sofort, danach bleiben nie Forderung und Guthaben zugleich offen."""
    allocations, seen = [], []
    for entry in entries:
        is_charge = entry["open"] > 0
        others = [other for other in seen if other["open"] and (other["open"] > 0) != is_charge]
        ranks = {id(other): _rank(entry, other, burdened) for other in others}
        others.sort(key=lambda other: ranks[id(other)])
        for _, group in groupby(others, key=lambda other: ranks[id(other)]):
            group = list(group)
            parts = [-other["open"] for other in group] if is_charge else _shares(-entry["open"], group)
            for other, amount in zip(group, parts):
                charge, credit = (entry, other) if is_charge else (other, entry)
                amount = min(amount, charge["open"], -credit["open"])
                if not amount:
                    continue
                charge["open"] -= amount
                credit["open"] += amount
                allocations.append({"charge_type": charge["type"], "charge_id": charge["source"],
                                    "installment": charge["part"], "credit_type": credit["type"],
                                    "credit_id": credit["source"], "amount": str(amount)})
        seen.append(entry)
    return allocations


def _status(amount, open_amount, due, today):
    if not open_amount:
        return "settled"
    if amount < 0:
        return "credit"
    if due < today:
        return "overdue"
    return "partial" if open_amount < amount else "open"


def _invoice_state(invoice, open_by_id, today):
    """Offener Betrag und Status. Bei Raten zählt die früheste noch offene Fälligkeit."""
    parts = [dict(part, open=str(open_by_id[part["id"]]),
                  status=_status(Decimal(part["amount"]), open_by_id[part["id"]], part["due_date"], today))
             for part in invoice["installments"]]
    opened = sum((Decimal(part["open"]) for part in parts), ZERO) if parts else open_by_id[invoice["id"]]
    due = min((part["due_date"] for part in parts if Decimal(part["open"])), default=invoice["due_date"])
    return dict(invoice, installments=parts, open=str(opened),
                status=_status(Decimal(invoice["amount"]), opened, due, today))


def account(db, policy_id, today, customer_id=None):
    """Offene Posten, Buchungen und Verrechnung. ``balance`` ist positiv, wenn der Kunde noch zahlen muss."""
    customer_id = party(db, policy_id, customer_id, today)
    invoices, payments = _rows(db, policy_id, customer_id)
    entries = _entries(invoices, payments)
    allocations = _allocate(entries, burdens.by_charge(db, policy_id))
    open_by_id = {entry["id"]: entry["open"] for entry in entries}
    reversed_ids = {p["related_payment_id"] for p in payments if p["related_payment_id"]}
    billed = sum((Decimal(i["amount"]) for i in invoices), ZERO)
    paid = sum((Decimal(p["amount"]) for p in payments), ZERO)
    balance = billed - paid
    return {
        "policy_id": policy_id, "customer_id": customer_id, "as_of": today, "ruleset": ALLOCATION_RULESET,
        "currency": invoices[-1]["currency"] if invoices else DEFAULT_CURRENCY,
        "billed": str(billed), "paid": str(paid), "balance": str(balance),
        "overdue": str(sum((e["open"] for e in entries if e["open"] > 0 and e["due"] < today), ZERO)),
        "credit": str(max(-balance, ZERO)),
        "invoices": [_invoice_state(i, open_by_id, today) for i in invoices],
        "payments": [dict(p, reversed=p["id"] in reversed_ids, open=str(open_by_id.get(p["id"], ZERO))) for p in payments],
        "allocations": allocations,
    }


def open_on(db, policy_id, customer_id, day):
    """Offener Betrag je Forderung nach dem, was am ``day`` schon eingegangen war.

    Es zählen nur Zahlungen mit diesem oder früherem Wertstellungstag, auch wenn sie erst später gebucht wurden, und nie zurückgebuchte.
    Gutschriften, die nach dem Tag erstellt wurden, zählen nicht. Für die Gegenwart gilt ``account``.
    """
    invoices, payments = _rows(db, policy_id, customer_id)
    entries = _entries([i for i in invoices if Decimal(i["amount"]) >= 0 or business_day(i["recorded_at"]) <= day],
                       [p for p in payments if p["effective_at"] <= day or p["related_payment_id"]])
    _allocate(entries, burdens.by_charge(db, policy_id))
    return {entry["id"]: entry["open"] for entry in entries if entry["open"] > 0}


def _insert(db, **values):
    values.setdefault("id", str(uuid4()))
    db.execute(f"INSERT INTO payments ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
               tuple(values.values()))
    return values


def record_receipt(db, policy_id, amount, effective, recorded, actor, invoice_id=None, reference=None,
                   customer_id=None):
    amount = positive_amount(amount)
    if invoice_id is not None and customer_id is None:  # Die Rechnung bestimmt, wessen Konto gemeint ist.
        invoice = db.execute("SELECT customer_id FROM invoices WHERE id = ? AND policy_id = ?",
                             (invoice_id, policy_id)).fetchone()
        customer_id = invoice and invoice[0]
    current = account(db, policy_id, business_day(recorded), customer_id)
    if invoice_id is not None:
        invoice = next((i for i in current["invoices"] if i["id"] == invoice_id), None)
        if invoice is None:
            raise ValueError("Die Rechnung gehört nicht zu diesem Vertrag und Kunden.")
        if Decimal(invoice["amount"]) <= 0:
            raise ValueError("Zahlungen lassen sich keiner Gutschrift zuordnen.")
    return _insert(db, policy_id=policy_id, customer_id=current["customer_id"], kind="receipt", amount=str(amount), currency=current["currency"],
                   invoice_id=invoice_id, related_payment_id=None,
                   reference=text_input(reference, "Der Verwendungszweck"), reason=None, recorded_by=actor,
                   recorded_at=recorded, effective_at=_booking_day(effective, recorded))


def check_payout(db, policy_id, amount, recorded, reason, customer_id=None):
    """Prüft eine Auszahlung, bevor ihr Auftrag entsteht. Liefert das Konto des Kunden."""
    amount = positive_amount(amount)
    text_input(reason, "Eine Begründung", required=True)
    current = account(db, policy_id, business_day(recorded), customer_id)
    if amount > Decimal(current["credit"]):
        raise ValueError(f"Es sind höchstens {current['credit']} {current['currency']} Guthaben auszahlbar.")
    return current


def record_payout(db, policy_id, amount, effective, recorded, actor, reason, customer_id, payment_id):
    """Bucht die Auszahlung zu einem vorhandenen Zahlungsauftrag, siehe ``database/payout_store.py``."""
    current = check_payout(db, policy_id, amount, recorded, reason, customer_id)
    return _insert(db, id=payment_id, policy_id=policy_id, customer_id=current["customer_id"], kind="payout", amount=str(-positive_amount(amount)), currency=current["currency"],
                   invoice_id=None, related_payment_id=None, reference=None,
                   reason=text_input(reason, "Eine Begründung", required=True), recorded_by=actor,
                   recorded_at=recorded, effective_at=_booking_day(effective, recorded))


def reverse(db, policy_id, payment_id, kind, effective, recorded, actor, reason):
    """Bucht eine Zahlung vollständig zurück. Teilbeträge werden danach neu erfasst."""
    if kind not in REVERSALS:
        raise ValueError("Bitte Rücklastschrift oder Korrektur auswählen.")
    original = db.execute("SELECT * FROM payments WHERE id = ? AND policy_id = ?", (payment_id, policy_id)).fetchone()
    if original is None:
        raise ValueError("Die Buchung gehört nicht zu diesem Vertrag.")
    if original["related_payment_id"]:
        raise ValueError("Eine Gegenbuchung lässt sich nicht zurückbuchen. Bitte die Zahlung neu erfassen.")
    if kind == "chargeback" and original["kind"] != "receipt":
        raise ValueError("Eine Rücklastschrift ist nur für Zahlungseingänge möglich.")
    if db.execute("SELECT 1 FROM payments WHERE related_payment_id = ?", (payment_id,)).fetchone():
        raise ValueError("Die Buchung wurde bereits zurückgebucht.")
    if effective < original["effective_at"]:
        raise ValueError("Die Gegenbuchung darf nicht vor der ursprünglichen Buchung liegen.")
    return _insert(db, policy_id=policy_id, customer_id=original["customer_id"], kind=kind, amount=str(-Decimal(original["amount"])),
                   currency=original["currency"], invoice_id=original["invoice_id"], related_payment_id=payment_id,
                   reference=None, reason=text_input(reason, "Eine Begründung", required=True), recorded_by=actor,
                   recorded_at=recorded, effective_at=_booking_day(effective, recorded))


_CUSTOMER_PAYMENT = ("id", "kind", "amount", "currency", "effective_at", "invoice_id", "related_payment_id",
                     "reversed", "open")


def customer_view(current):
    """Zahlungsstand ohne interne Angaben wie Begründung und erfassendes Konto."""
    cure = current.get("cure") and {key: value for key, value in current["cure"].items() if key != "reason"}
    return dict(current, cure=cure, payments=[{key: p[key] for key in _CUSTOMER_PAYMENT} for p in current["payments"]])
