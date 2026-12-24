"""Zahlungsjournal und offene Posten eines Vertrags.

Buchungen sind unveränderlich. Welche Zahlung welche Rechnung ausgleicht, wird bei jeder Abfrage aus
Rechnungen und Buchungen abgeleitet und nicht gespeichert. Beträge sind aus Sicht des Versicherers:
positiv sind Zahlungseingänge, negativ Auszahlungen und zurückgebuchte Eingänge.
"""
import re
from datetime import date
from decimal import Decimal
from uuid import uuid4

ALLOCATION_RULESET = "allocation-demo-v1"
DEFAULT_CURRENCY = "EUR"
REVERSALS = ("chargeback", "correction")
MAX_TEXT = 200
ZERO = Decimal("0.00")
_AMOUNT = re.compile(r"[0-9]{1,9}(\.[0-9]{1,2})?")


def _amount(value):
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
    # Der Kalendertag vor Ort kann dem UTC-Tag der Erfassung voraus sein.
    if value > max(recorded[:10], date.today().isoformat()):
        raise ValueError("Das Buchungsdatum darf nicht in der Zukunft liegen.")
    return value


def _rows(db, policy_id):
    if not db.execute("SELECT 1 FROM issued_policies WHERE id = ?", (policy_id,)).fetchone():
        raise ValueError("Police nicht gefunden.")
    invoices = [dict(row) for row in db.execute("""
        SELECT id, number, kind, recorded_at, due_date, period_from, period_to, amount, currency
        FROM invoices WHERE policy_id = ? ORDER BY recorded_at, rowid
    """, (policy_id,))]
    payments = [dict(row) for row in db.execute("""
        SELECT id, kind, amount, currency, invoice_id, related_payment_id, reference, reason,
               recorded_by, recorded_at, effective_at
        FROM payments WHERE policy_id = ? ORDER BY recorded_at, rowid
    """, (policy_id,))]
    return invoices, payments


def _entries(invoices, payments):
    """Forderungen (positiv) und Guthaben (negativ) in der Reihenfolge ihrer Erfassung."""
    reversed_ids = {p["related_payment_id"] for p in payments if p["related_payment_id"]}
    entries = [{"id": i["id"], "type": "invoice", "open": Decimal(i["amount"]), "due": i["due_date"],
                "recorded_at": i["recorded_at"], "period": i["period_from"], "target": None} for i in invoices]
    # Eine Buchung und ihre Gegenbuchung heben sich auf und nehmen an der Verrechnung nicht teil.
    entries += [{"id": p["id"], "type": "payment", "open": -Decimal(p["amount"]), "due": p["effective_at"],
                 "recorded_at": p["recorded_at"], "period": None, "target": p["invoice_id"]}
                for p in payments if p["id"] not in reversed_ids and not p["related_payment_id"]]
    return sorted(entries, key=lambda entry: entry["recorded_at"])


def _preferred(credit, charge):
    """Zahlungen gleichen zuerst die angegebene Rechnung aus, Gutschriften zuerst ihren Zeitraum."""
    if credit["target"]:
        return charge["id"] == credit["target"]
    return credit["period"] is not None and credit["period"] == charge["period"]


def _allocate(entries):
    """Verrechnet jeden Eintrag sofort, danach bleiben nie Forderung und Guthaben zugleich offen."""
    allocations, seen = [], []
    for entry in entries:
        is_charge = entry["open"] > 0
        others = [other for other in seen if other["open"] and (other["open"] > 0) != is_charge]
        others.sort(key=lambda other: (
            not (_preferred(other, entry) if is_charge else _preferred(entry, other)), other["due"]))
        for other in others:
            charge, credit = (entry, other) if is_charge else (other, entry)
            amount = min(charge["open"], -credit["open"])
            if not amount:
                break
            charge["open"] -= amount
            credit["open"] += amount
            allocations.append({"charge_type": charge["type"], "charge_id": charge["id"],
                                "credit_type": credit["type"], "credit_id": credit["id"], "amount": str(amount)})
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


def account(db, policy_id, today):
    """Offene Posten, Buchungen und Verrechnung. ``balance`` ist positiv, wenn der Kunde noch zahlen muss."""
    invoices, payments = _rows(db, policy_id)
    entries = _entries(invoices, payments)
    allocations = _allocate(entries)
    open_by_id = {entry["id"]: entry["open"] for entry in entries}
    reversed_ids = {p["related_payment_id"] for p in payments if p["related_payment_id"]}
    billed = sum((Decimal(i["amount"]) for i in invoices), ZERO)
    paid = sum((Decimal(p["amount"]) for p in payments), ZERO)
    balance = billed - paid
    return {
        "policy_id": policy_id, "as_of": today, "ruleset": ALLOCATION_RULESET,
        "currency": invoices[-1]["currency"] if invoices else DEFAULT_CURRENCY,
        "billed": str(billed), "paid": str(paid), "balance": str(balance),
        "overdue": str(sum((e["open"] for e in entries if e["open"] > 0 and e["due"] < today), ZERO)),
        "credit": str(max(-balance, ZERO)),
        "invoices": [dict(i, open=str(open_by_id[i["id"]]),
                          status=_status(Decimal(i["amount"]), open_by_id[i["id"]], i["due_date"], today))
                     for i in invoices],
        "payments": [dict(p, reversed=p["id"] in reversed_ids, open=str(open_by_id.get(p["id"], ZERO))) for p in payments],
        "allocations": allocations,
    }


def _insert(db, **values):
    values["id"] = str(uuid4())
    db.execute(f"INSERT INTO payments ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
               tuple(values.values()))
    return values


def record_receipt(db, policy_id, amount, effective, recorded, actor, invoice_id=None, reference=None):
    amount = _amount(amount)
    current = account(db, policy_id, recorded[:10])
    if invoice_id is not None:
        invoice = next((i for i in current["invoices"] if i["id"] == invoice_id), None)
        if invoice is None:
            raise ValueError("Die Rechnung gehört nicht zu diesem Vertrag.")
        if Decimal(invoice["amount"]) <= 0:
            raise ValueError("Zahlungen lassen sich keiner Gutschrift zuordnen.")
    return _insert(db, policy_id=policy_id, kind="receipt", amount=str(amount), currency=current["currency"],
                   invoice_id=invoice_id, related_payment_id=None,
                   reference=text_input(reference, "Der Verwendungszweck"), reason=None, recorded_by=actor,
                   recorded_at=recorded, effective_at=_booking_day(effective, recorded))


def record_payout(db, policy_id, amount, effective, recorded, actor, reason):
    amount = _amount(amount)
    current = account(db, policy_id, recorded[:10])
    if amount > Decimal(current["credit"]):
        raise ValueError(f"Es sind höchstens {current['credit']} {current['currency']} Guthaben auszahlbar.")
    return _insert(db, policy_id=policy_id, kind="payout", amount=str(-amount), currency=current["currency"],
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
    return _insert(db, policy_id=policy_id, kind=kind, amount=str(-Decimal(original["amount"])),
                   currency=original["currency"], invoice_id=original["invoice_id"], related_payment_id=payment_id,
                   reference=None, reason=text_input(reason, "Eine Begründung", required=True), recorded_by=actor,
                   recorded_at=recorded, effective_at=_booking_day(effective, recorded))


_CUSTOMER_PAYMENT = ("id", "kind", "amount", "currency", "effective_at", "invoice_id", "related_payment_id",
                     "reversed", "open")


def customer_view(current):
    """Zahlungsstand ohne interne Angaben wie Begründung und erfassendes Konto."""
    return dict(current, payments=[{key: p[key] for key in _CUSTOMER_PAYMENT} for p in current["payments"]])
