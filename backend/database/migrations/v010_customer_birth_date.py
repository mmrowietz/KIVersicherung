"""Geburtsdatum am Kunden. Altwerte werden nur übernommen, wenn alle Anträge dasselbe Datum nennen."""
from ...modules.customers import identity
from ..temporal import utc_now


def apply(db):
    identity.ensure_birth_date(db)
    if "birth_date" not in {row[1] for row in db.execute("PRAGMA table_info(policy_changes)")}:
        db.execute("ALTER TABLE policy_changes ADD COLUMN birth_date TEXT")
    db.execute("""
        UPDATE identity_requests SET birth_date = (
            SELECT c.birth_date FROM application_calculations c WHERE c.application_id = identity_requests.application_id
            ORDER BY c.recorded_at DESC, c.id DESC LIMIT 1
        ) WHERE birth_date IS NULL
    """)
    recorded = utc_now()
    for row in db.execute("""
        SELECT a.customer_id, MIN(c.birth_date) AS birth_date
        FROM applications a JOIN application_calculations c ON c.application_id = a.id
        WHERE a.customer_id IS NOT NULL AND c.birth_date IS NOT NULL
        GROUP BY a.customer_id HAVING COUNT(DISTINCT c.birth_date) = 1
    """).fetchall():
        identity.set_birth_date(db, row["customer_id"], row["birth_date"],
                                "Aus den vorhandenen Anträgen übernommen.", recorded)
