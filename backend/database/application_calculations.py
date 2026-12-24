"""Flache, historisierte Tarifberechnungen zu einem Antrag."""
import json


def create_table(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS application_calculations (
            id INTEGER PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            product_id TEXT NOT NULL, product_version TEXT NOT NULL,
            postal_code TEXT NOT NULL, age INTEGER NOT NULL, family TEXT NOT NULL, children INTEGER NOT NULL,
            damage_cost TEXT NOT NULL, fixed_cost TEXT NOT NULL, premium TEXT NOT NULL,
            currency TEXT NOT NULL, period TEXT NOT NULL, contents TEXT, example INTEGER, extra TEXT
        )
    """)
    # Die Übernahme von Altbeständen schreibt bereits mit dem aktuellen Spaltensatz.
    if "birth_date" not in {row[1] for row in db.execute("PRAGMA table_info(application_calculations)")}:
        db.execute("ALTER TABLE application_calculations ADD COLUMN birth_date TEXT")
    db.execute("CREATE INDEX IF NOT EXISTS application_calculations_history ON application_calculations(application_id, recorded_at, id)")


def insert(db, application_id, recorded, effective, inputs, quote, end=None):
    known = {"product", "version", "damage_cost", "fixed_cost", "premium", "currency", "period", "contents", "example"}
    extra = {key: value for key, value in quote.items() if key not in known}
    return db.execute("""
        INSERT INTO application_calculations
        (application_id, recorded_at, effective_at, business_valid_to, product_id, product_version,
         postal_code, age, family, children, damage_cost, fixed_cost, premium, currency, period, contents, example, extra, birth_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (application_id, recorded, effective, end, quote["product"], quote["version"],
          inputs["postal_code"], inputs["age"], inputs["family"], inputs["children"],
          quote["damage_cost"], quote["fixed_cost"], quote["premium"], quote["currency"], quote["period"],
          json.dumps(quote["contents"], ensure_ascii=False) if "contents" in quote else None,
          int(quote["example"]) if "example" in quote else None,
          json.dumps(extra, ensure_ascii=False) if extra else None,
          inputs.get("birth_date"))).lastrowid


def unpack(row):
    inputs = {key: row[key] for key in ("postal_code", "age", "family", "children")}
    if row["birth_date"]:
        inputs["birth_date"] = row["birth_date"]
    quote = {"product": row["product_id"], "version": row["product_version"],
             **{key: row[key] for key in ("damage_cost", "fixed_cost", "premium", "currency", "period")}}
    if row["contents"] is not None:
        quote["contents"] = json.loads(row["contents"])
    if row["example"] is not None:
        quote["example"] = bool(row["example"])
    if "adjustment_factor" in row.keys() and row["adjustment_factor"]:  # Nur bei Verträgen im Bestand
        quote["adjustment_factor"] = row["adjustment_factor"]
    if row["extra"]:
        quote.update(json.loads(row["extra"]))
    return {"id": row["id"], "recorded_at": row["recorded_at"], "inputs": inputs, "quote": quote}


def latest(db, application_id):
    row = db.execute("""
        SELECT * FROM application_calculations WHERE application_id = ?
        ORDER BY recorded_at DESC, id DESC LIMIT 1
    """, (application_id,)).fetchone()
    if row is None:
        raise ValueError("Für den Antrag fehlt eine Beitragsberechnung.")
    return unpack(row)


def by_id(db, calculation_id):
    row = db.execute("SELECT * FROM application_calculations WHERE id = ?", (calculation_id,)).fetchone()
    if row is None:
        raise ValueError("Beitragsberechnung nicht gefunden.")
    return unpack(row)


def history(db, application_id):
    rows = db.execute("""
        SELECT * FROM application_calculations WHERE application_id = ? ORDER BY recorded_at, id
    """, (application_id,)).fetchall()
    return [dict(unpack(row), **{key: row[key] for key in
                                ("technical_valid_from", "technical_valid_to", "business_valid_from", "business_valid_to")})
            for row in rows]


def migrate_legacy(db):
    columns = {row["name"] for row in db.execute("PRAGMA table_info(applications)")}
    if not {"inputs", "quote"} <= columns:
        return
    db.execute("SAVEPOINT flat_calculations")
    try:
        for row in db.execute("SELECT * FROM applications").fetchall():
            if not db.execute("SELECT 1 FROM application_calculations WHERE application_id = ?", (row["id"],)).fetchone():
                insert(db, row["id"], row["recorded_at"], row["effective_at"],
                       json.loads(row["inputs"]), json.loads(row["quote"]), row["effective_until"])
        db.execute("ALTER TABLE applications DROP COLUMN inputs")
        db.execute("ALTER TABLE applications DROP COLUMN quote")
    except Exception:
        db.execute("ROLLBACK TO flat_calculations")
        db.execute("RELEASE flat_calculations")
        raise
    db.execute("RELEASE flat_calculations")
