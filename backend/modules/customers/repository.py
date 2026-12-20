"""Eindeutige Kundenidentität innerhalb der Antragstransaktion."""
import json
from uuid import uuid4

from .service import FIELDS, identity_parts
from ...database.temporal import utc_now


def get_or_create(db, customer):
    key = json.dumps(identity_parts(customer), ensure_ascii=False, separators=(",", ":"))
    row = db.execute("SELECT id FROM customers WHERE identity_key = ?", (key,)).fetchone()
    if row:
        return row["id"]
    customer_id = str(uuid4())
    db.execute("""
        INSERT INTO customers (id, identity_key, first_name, last_name, street, house_number,
                               postal_code, city, email, recorded_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (customer_id, key, *(customer[field] for field in FIELDS), utc_now()))
    return customer_id


def list_customers(db):
    rows = db.execute("""
        SELECT id, first_name, last_name, street, house_number, postal_code, city, email
        FROM customers ORDER BY last_name, first_name, id
    """).fetchall()
    result = []
    for row in rows:
        policies = [p["id"] for p in db.execute(
            "SELECT id FROM issued_policies WHERE customer_id = ? ORDER BY id", (row["id"],)
        )]
        result.append(dict(row, policy_ids=policies))
    return result
