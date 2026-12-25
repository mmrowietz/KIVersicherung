"""Regeln und Aufträge für den Zugang zum Kundenportal. Codes und Konten liegen getrennt in ``backend/auth``."""
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import uuid4

from . import identity
from ...database.clock import business_day


@dataclass(frozen=True)
class PortalAccessRules:
    version: str
    code_days: int  # So lange gilt ein Code
    attempts: int  # Fehlversuche, nach denen er nicht mehr gilt
    requests: int  # Schreiben auf Anfrage je Kunde im Zeitraum
    request_days: int
    notice_days: int  # Nach einer Anschriftenänderung geht so lange ein Hinweis an die bisherige Anschrift

    def __post_init__(self):
        if not self.version or min(self.code_days, self.attempts, self.requests, self.request_days, self.notice_days) < 1:
            raise ValueError("Regelversion und positive Fristen und Grenzen werden benötigt.")

    def expires_on(self, today):
        return str(date.fromisoformat(today) + timedelta(days=self.code_days))


RULES = PortalAccessRules("portal-access-demo-v1", code_days=30, attempts=5, requests=3, request_days=30, notice_days=30)


def _insert(db, table, values, recorded):
    values = {**values, "recorded_at": recorded, "effective_at": business_day(recorded)}
    db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))


def order(db, policy_id, customer_id, occasion, recorded):
    """Merkt ein Schreiben mit Code vor. ``contract`` gibt es je Vertrag einmal, ``request`` auf Wunsch des Kunden."""
    order_id = str(uuid4())
    _insert(db, "portal_invitation_orders", {"id": order_id, "policy_id": policy_id, "customer_id": customer_id, "occasion": occasion,
                                             "ruleset": RULES.version}, recorded)
    return order_id


def finish(db, order_id, outcome, recorded):
    _insert(db, "portal_invitation_results", {"order_id": order_id, "outcome": outcome, "ruleset": RULES.version}, recorded)


def due(db, policy_id=None):
    return [row[0] for row in db.execute("""
        SELECT id FROM portal_invitation_orders o WHERE NOT EXISTS (SELECT 1 FROM portal_invitation_results r WHERE r.order_id = o.id)
          AND (? IS NULL OR policy_id = ?) ORDER BY recorded_at, id
    """, (policy_id, policy_id))]


def find(db, order_id):
    """Offener Auftrag oder ``None``."""
    return db.execute("""
        SELECT * FROM portal_invitation_orders o WHERE id = ? AND NOT EXISTS (SELECT 1 FROM portal_invitation_results r WHERE r.order_id = o.id)
    """, (order_id,)).fetchone()


def may_request(db, customer_id, today):
    members = identity.members(db, customer_id)
    since = str(date.fromisoformat(today) - timedelta(days=RULES.request_days))
    return db.execute(f"""
        SELECT COUNT(*) FROM portal_invitation_orders o LEFT JOIN portal_invitation_results r ON r.order_id = o.id
        WHERE o.occasion = 'request' AND o.effective_at > ? AND (r.outcome IS NULL OR r.outcome = 'sent')
          AND o.customer_id IN ({', '.join('?' for _ in members)})
    """, (since, *members)).fetchone()[0] < RULES.requests


def of_customer(db, members):
    marks = ", ".join("?" for _ in members)
    orders = [dict(row) for row in db.execute(f"""
        SELECT o.id, o.policy_id, o.occasion, o.recorded_at, r.outcome FROM portal_invitation_orders o
        LEFT JOIN portal_invitation_results r ON r.order_id = o.id WHERE o.customer_id IN ({marks}) ORDER BY o.recorded_at DESC, o.id
    """, members)]
    letters = [dict(row) for row in db.execute(f"""
        SELECT id, order_id, kind, title, content, recorded_at FROM portal_letters WHERE customer_id IN ({marks}) ORDER BY recorded_at DESC, id
    """, members)]
    return orders, letters
