"""Eindeutige Kundenidentität innerhalb der Antragstransaktion."""
from uuid import uuid4

from .service import FIELDS, identity_parts
from ...database.clock import business_day, today
from ...database.temporal import utc_now


def create_customer(db, customer, effective):
    from . import identity
    parts = identity_parts(customer)
    customer_id = str(uuid4())
    recorded = utc_now()
    columns = ", ".join("norm_" + field for field in FIELDS)
    db.execute(f"""
        INSERT INTO customers (id, identity_key, first_name, last_name, street, house_number,
                               postal_code, city, email, recorded_at, business_valid_from, {columns})
        VALUES ({', '.join('?' for _ in range(11 + len(FIELDS)))})
    """, (customer_id, customer_id, *(customer[field] for field in FIELDS), recorded, business_day(recorded), *parts))
    identity.add_version(db, customer_id, customer, effective)
    return customer_id


def get_or_create(db, customer, effective):
    from . import identity
    matches = identity.candidates(db, customer)
    if len(matches) == 1 and next(iter(matches.values())) == "exact":
        return next(iter(matches))
    if matches:
        raise ValueError("Die Kundenidentität muss zuerst geprüft werden.")
    return create_customer(db, customer, effective)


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
    recorded = utc_now()
    columns = ", ".join("norm_" + field for field in FIELDS)
    db.execute("DROP INDEX IF EXISTS customers_identity")
    db.execute("CREATE INDEX IF NOT EXISTS customers_identity_lookup ON customers (" + columns + ")")


def list_customers(db):
    from . import identity
    from .privacy.erasure_journal import erased_customers
    from ..policies import holders
    owned, erased = {}, erased_customers(db)
    for policy_id, customer_id in holders.current(db, today()):
        owned.setdefault(identity.canonical(db, customer_id), []).append(policy_id)
    rows = db.execute("""
        SELECT id, first_name, last_name, street, house_number, postal_code, city, email
        FROM customers ORDER BY last_name, first_name, id
    """).fetchall()
    result = []
    for row in rows:
        root = identity.canonical(db, row["id"])
        current = identity.version_at(db, root)
        if root != row["id"] or root in erased:
            continue
        result.append(dict(row, **(current or {"birth_date": None}), policy_ids=owned.get(root, [])))
    return result
