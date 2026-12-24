"""Geburtsdatum zu Beitragsberechnungen. Altbestände behalten nur das damals erfasste Alter."""


def apply(db):
    for table in ("application_calculations", "policy_premium_calculations"):
        if "birth_date" not in {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}:
            db.execute(f"ALTER TABLE {table} ADD COLUMN birth_date TEXT")
