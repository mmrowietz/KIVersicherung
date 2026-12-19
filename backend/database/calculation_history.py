"""Lokale Historie für Beitragsberechnungen."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "calculations.db"


def record_calculation(inputs: dict, result: dict, path: Path = DEFAULT_PATH) -> int:
    """Speichert jede Berechnung als eigenen Datensatz."""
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
        cursor = connection.execute("""
            INSERT INTO premium_calculations
            (calculated_at, product_id, product_version, postal_code, age, family, children,
             damage_cost, fixed_cost, premium, currency, period)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (datetime.now(timezone.utc).isoformat(), result["product"], result["version"],
              inputs["postal_code"], inputs["age"], inputs["family"], inputs["children"],
              result["damage_cost"], result["fixed_cost"], result["premium"],
              result["currency"], result["period"]))
        return cursor.lastrowid
