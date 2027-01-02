"""Zahlungsaufträge: ein Auftrag je ausgehender Zahlung mit Empfänger und Nummer der Sanktionsprüfung. Es fließt kein Geld.

Die Nummer steht später als Ende-zu-Ende-Kennung im Auftrag an die Bank und kommt im Kontoauszug zurück.
"""
import re
from uuid import uuid4

from ..customers import identity
from ...database.clock import business_day

KINDS = {"premium": "Guthaben", "claim": "Schadenzahlung", "bank_return": "Rücküberweisung", "annuity": "Rente", "expert": "Honorar"}
NUMBER = re.compile(r"KIVZ[0-9A-F]{16}")


def create(db, kind, recipient, amount, currency, check_id, actor, recorded, **link):
    """``link`` nennt genau eine Buchung, Schadenzahlung, Bankbuchung, Rentenrate oder Rechnung, dazu Kunde, Vertrag und IBAN, soweit bekannt."""
    values = {"id": str(uuid4()), "number": "KIVZ" + uuid4().hex[:16].upper(), "kind": kind, "recipient": recipient, "amount": str(amount), "currency": currency,
              "check_id": check_id, **link, "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    db.execute(f"INSERT INTO payment_orders ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))
    return values


def by_number(db, number):
    return db.execute("SELECT * FROM payment_orders WHERE number = ?", (number,)).fetchone()


def outcome(db, order_id):
    """Was die Bank zu diesem Auftrag meldete: ``confirmed`` und ``returned_payout``."""
    return {row[0] for row in db.execute("SELECT outcome FROM bank_assignments WHERE order_id = ? AND outcome IN ('confirmed', 'returned_payout')", (order_id,))}


def returned_ibans(db, customer_id):
    """Konten, an die eine Auszahlung an diese Person nicht ankam."""
    return {row["iban"] for row in db.execute("""
        SELECT o.iban, o.customer_id FROM payment_orders o JOIN bank_assignments a ON a.order_id = o.id AND a.outcome = 'returned_payout'
        WHERE o.iban IS NOT NULL AND o.customer_id IS NOT NULL""").fetchall() if identity.canonical(db, row["customer_id"]) == identity.canonical(db, customer_id)}
