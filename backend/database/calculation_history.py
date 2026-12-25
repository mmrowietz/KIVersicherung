"""Lokale Historie für Beitragsberechnungen."""

import sqlite3
from contextlib import closing
from pathlib import Path
from .paths import calculations_path
from .clock import business_day
from .temporal import ensure_temporal, utc_now

def migrate_existing(path=None):
    path = path or calculations_path()
    if path.is_file():
        with closing(sqlite3.connect(path)) as db:
            ensure_temporal(db, ("premium_calculations",))
            db.commit()


def record_calculation(inputs: dict, result: dict, path: Path | None = None) -> int:
    """Speichert jede Berechnung als eigenen Datensatz."""
    path = path or calculations_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS premium_calculations (
                id INTEGER PRIMARY KEY,
                calculated_at TEXT NOT NULL,
                product_id TEXT NOT NULL,
                product_version TEXT NOT NULL,
                postal_code TEXT NOT NULL,
                age INTEGER NOT NULL,
                family TEXT NOT NULL,
                children INTEGER NOT NULL,
                damage_cost TEXT NOT NULL,
                fixed_cost TEXT NOT NULL,
                premium TEXT NOT NULL,
                currency TEXT NOT NULL,
                period TEXT NOT NULL
            )
        """)
        ensure_temporal(connection, ("premium_calculations",))
        calculated = utc_now()
        cursor = connection.execute("""
            INSERT INTO premium_calculations
            (calculated_at, business_valid_from, product_id, product_version, postal_code, age, family, children,
             damage_cost, fixed_cost, premium, currency, period)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (calculated, business_day(calculated), result["product"], result["version"],
              inputs["postal_code"], inputs["age"], inputs["family"], inputs["children"],
              result["damage_cost"], result["fixed_cost"], result["premium"],
              result["currency"], result["period"]))
        return cursor.lastrowid
