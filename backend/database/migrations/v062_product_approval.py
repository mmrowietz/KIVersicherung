"""Produkt- und Tariffreigabe. Versionen, die schon verkauft werden, übernimmt die Migration bis zur ersten Prüfung."""
from .v035_disputes import _finalize
from ..temporal import ensure_temporal, utc_now

_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_KEY = "product_id TEXT NOT NULL, version TEXT NOT NULL"
_TABLES = {
    "product_adoptions": f"id INTEGER PRIMARY KEY, {_KEY}, fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64), {_TIME}, UNIQUE (product_id, version)",
    "product_dossiers": f"""
        id INTEGER PRIMARY KEY, {_KEY}, fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64), content TEXT NOT NULL CHECK (json_valid(content)),
        facts TEXT NOT NULL CHECK (json_valid(facts)), tariff TEXT NOT NULL CHECK (json_valid(tariff)), metrics TEXT NOT NULL CHECK (json_valid(metrics)),
        sha256 TEXT NOT NULL UNIQUE CHECK (length(sha256) = 64), ruleset TEXT NOT NULL, {_TIME}""",
    "product_opinions": f"""
        id INTEGER PRIMARY KEY, dossier_id INTEGER NOT NULL UNIQUE REFERENCES product_dossiers(id), outcome TEXT NOT NULL CHECK (outcome IN ('suitable', 'concerns')),
        text TEXT NOT NULL CHECK (length(text) > 0), {_TIME}""",
    "product_stops": f"id INTEGER PRIMARY KEY, {_KEY}, reason TEXT NOT NULL CHECK (length(reason) > 0), {_TIME}",
    "product_metrics": f"""
        id INTEGER PRIMARY KEY, product_id TEXT NOT NULL, period_start TEXT NOT NULL, period_end TEXT NOT NULL, content TEXT NOT NULL CHECK (json_valid(content)),
        deviating INTEGER NOT NULL CHECK (deviating IN (0, 1)), ruleset TEXT NOT NULL, {_TIME}, UNIQUE (product_id, period_end)""",
}


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for table, columns in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, tuple(_TABLES))
    for table in _TABLES:
        _finalize(db, table, set(), "Product approval record is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Product approval record is final'); END")
    from ...modules.product_approval import dossier  # Lädt Fachmodule, die selbst auf den Bestand zugreifen
    from ...modules.products.catalog import NEW_BUSINESS_VERSIONS
    from ..clock import business_day

    recorded = utc_now()
    for product, version in sorted(NEW_BUSINESS_VERSIONS):
        db.execute("INSERT OR IGNORE INTO product_adoptions (product_id, version, fingerprint, recorded_by, recorded_at, effective_at) VALUES (?, ?, ?, 'system', ?, ?)",
                   (product, version, dossier.fingerprint(product, version), recorded, business_day(recorded)))
