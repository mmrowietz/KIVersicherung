"""Eindeutige Kundenidentität innerhalb der Antragstransaktion."""
from uuid import uuid4

from .service import FIELDS, identity_parts
from ...database.temporal import utc_now


def get_or_create(db, customer):
    parts = identity_parts(customer)
    conditions = " AND ".join("norm_" + field + " = ?" for field in FIELDS)
    row = db.execute("SELECT id FROM customers WHERE " + conditions, parts).fetchone()
    if row:
        return row["id"]
    customer_id = str(uuid4())
    columns = ", ".join("norm_" + field for field in FIELDS)
    db.execute(f"""
        INSERT INTO customers (id, identity_key, first_name, last_name, street, house_number,
                               postal_code, city, email, recorded_at, {columns})
        VALUES ({', '.join('?' for _ in range(10 + len(FIELDS)))})
    """, (customer_id, customer_id, *(customer[field] for field in FIELDS), utc_now(), *parts))
    return customer_id


def migrate_identity(db):
    existing = {row["name"] for row in db.execute("PRAGMA table_info(customers)")}
    missing = [field for field in FIELDS if "norm_" + field not in existing]
    if missing:
        db.execute("SAVEPOINT customer_identity")
        try:
            for field in missing:
                db.execute("ALTER TABLE customers ADD COLUMN norm_" + field + " TEXT")
            for row in db.execute("SELECT * FROM customers").fetchall():
                values = identity_parts(row)
                assignments = ", ".join("norm_" + field + " = ?" for field in FIELDS)
                db.execute("UPDATE customers SET " + assignments + ", identity_key = id WHERE id = ?",
                           (*values, row["id"]))
            db.execute("RELEASE customer_identity")
        except Exception:
            db.execute("ROLLBACK TO customer_identity")
            db.execute("RELEASE customer_identity")
            raise
    columns = ", ".join("norm_" + field for field in FIELDS)
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS customers_identity ON customers (" + columns + ")")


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
