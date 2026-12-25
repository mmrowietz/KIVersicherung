"""Einschränkung der Verarbeitung, Löschsperre und Ersuchen. Maßnahmen gelten für alle zusammengeführten Datensätze."""
import json

from . import erasure_journal
from .. import deaths, identity
from ....database.clock import business_day

KINDS = ("restriction", "hold")


def _insert(db, table, values):
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
                      tuple(values.values())).lastrowid


def active(db, customer_id, kind):
    """Geltende Maßnahme oder ``None``."""
    if not customer_id:
        return None
    members = identity.members(db, customer_id)
    row = db.execute(f"""
        SELECT * FROM customer_privacy_measures m WHERE kind = ? AND customer_id IN ({', '.join('?' for _ in members)})
          AND NOT EXISTS (SELECT 1 FROM customer_privacy_measure_endings e WHERE e.measure_id = m.id) ORDER BY id LIMIT 1
    """, (kind, *members)).fetchone()
    return dict(row) if row else None


def restricted_dates(db):
    """Beginn je Kunde mit eingeschränkter Verarbeitung."""
    return {identity.canonical(db, row["customer_id"]): row["effective_at"] for row in db.execute("""
        SELECT customer_id, effective_at FROM customer_privacy_measures m WHERE kind = 'restriction'
          AND NOT EXISTS (SELECT 1 FROM customer_privacy_measure_endings e WHERE e.measure_id = m.id)
    """).fetchall()}


def place(db, customer_id, kind, reason, actor, recorded):
    if kind not in KINDS:
        raise ValueError("Unbekannte Maßnahme.")
    if active(db, customer_id, kind):
        raise ValueError("Diese Maßnahme gilt bereits.")
    return _insert(db, "customer_privacy_measures", {
        "customer_id": customer_id, "kind": kind, "reason": reason, "recorded_by": actor, "recorded_at": recorded,
        "effective_at": business_day(recorded)})


def lift(db, customer_id, kind, reason, actor, recorded):
    measure = active(db, customer_id, kind) if kind in KINDS else None
    if not measure:
        raise ValueError("Diese Maßnahme gilt nicht.")
    _insert(db, "customer_privacy_measure_endings", {
        "measure_id": measure["id"], "reason": reason, "recorded_by": actor, "recorded_at": recorded,
        "effective_at": business_day(recorded)})


def record_request(db, customer_id, kind, outcome, ruleset, reason, details, actor, recorded):
    return _insert(db, "customer_privacy_requests", {
        "customer_id": customer_id, "kind": kind, "outcome": outcome, "ruleset": ruleset, "reason": reason,
        "details": json.dumps(details, ensure_ascii=False, sort_keys=True), "recorded_by": actor, "recorded_at": recorded,
        "effective_at": business_day(recorded)})


def overview(db, customer_id):
    members = identity.members(db, customer_id)
    marks = ", ".join("?" for _ in members)
    return {
        "measures": [dict(row) for row in db.execute(f"""
            SELECT m.kind, m.reason, m.recorded_by, m.recorded_at, e.reason AS lift_reason, e.recorded_by AS lifted_by,
                   e.recorded_at AS lifted_at
            FROM customer_privacy_measures m LEFT JOIN customer_privacy_measure_endings e ON e.measure_id = m.id
            WHERE m.customer_id IN ({marks}) ORDER BY m.id
        """, members)],
        "requests": [dict(row, details=json.loads(row["details"])) for row in db.execute(f"""
            SELECT kind, outcome, ruleset, reason, details, recorded_by, recorded_at FROM customer_privacy_requests
            WHERE customer_id IN ({marks}) ORDER BY id
        """, members)]}


def require_not_erased(db, customer_id):
    if customer_id and erasure_journal.customer_erased(db, customer_id):
        raise ValueError("Die Daten dieses Kunden wurden gelöscht.")


def require_unrestricted(db, customer_id):
    require_not_erased(db, customer_id)
    if active(db, customer_id, "restriction"):
        raise ValueError("Die Verarbeitung der Daten dieses Kunden ist eingeschränkt. Bitte zuerst die Einschränkung aufheben.")


def require_open(db, customer_id):
    """Änderungen sind nach Löschung, bei eingeschränkter Verarbeitung und während einer Todesfallmeldung gesperrt."""
    require_unrestricted(db, customer_id)
    deaths.require_none(db, customer_id)


def portal_locked(db, customer_id):
    return bool(customer_id) and (deaths.restricted_since(db, "portal", customer_id) is not None
                                  or active(db, customer_id, "restriction") is not None
                                  or erasure_journal.customer_erased(db, customer_id))
