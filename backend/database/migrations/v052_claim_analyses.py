"""Auswertungen von Schadenangaben mit KI: Eingabe, Ergebnis, Vorschläge mit Fundstelle und Prüfung durch eine Person."""
from .v035_disputes import _finalize
from ..temporal import ensure_temporal

_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
# Texte und die Prüfsumme der Eingabe darf nur ein Löschlauf ersetzen.
_TABLES = {
    "claim_analysis_runs": (f"""
        id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL REFERENCES claims(id), ruleset TEXT NOT NULL, input TEXT NOT NULL,
        input_sha256 TEXT NOT NULL CHECK (length(input_sha256) = 64), invented INTEGER NOT NULL CHECK (invented = 1), {_TIME}""", {"input", "input_sha256"}),
    "claim_analysis_results": (f"""
        run_id INTEGER PRIMARY KEY REFERENCES claim_analysis_runs(id),
        outcome TEXT NOT NULL CHECK (outcome IN ('completed', 'partial', 'rejected_output', 'failed')),
        extraction_model TEXT NOT NULL, coverage_model TEXT NOT NULL, milliseconds INTEGER NOT NULL CHECK (milliseconds >= 0), detail TEXT, {_TIME},
        CHECK (outcome = 'completed' OR detail IS NOT NULL)""", {"detail"}),
    "claim_analysis_findings": (f"""
        id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES claim_analysis_runs(id), item_id INTEGER NOT NULL REFERENCES claim_items(id),
        code TEXT NOT NULL, value TEXT NOT NULL, confidence TEXT NOT NULL CHECK (confidence IN ('low', 'medium', 'high')),
        source TEXT, start INTEGER CHECK (start >= 0), length INTEGER CHECK (length > 0), explanation TEXT, open_questions TEXT, {_TIME},
        UNIQUE (run_id, item_id, code),
        CHECK ((source IS NULL) = (start IS NULL) AND (source IS NULL) = (length IS NULL)),
        CHECK (code = 'coverage_opinion' OR value = 'not_stated' OR source IS NOT NULL),
        CHECK ((code = 'coverage_opinion') = (explanation IS NOT NULL))""", {"explanation", "open_questions"}),
    "claim_analysis_coverage_terms": (f"""
        id INTEGER PRIMARY KEY, finding_id INTEGER NOT NULL REFERENCES claim_analysis_findings(id), term_id TEXT NOT NULL, product_version TEXT NOT NULL,
        start INTEGER NOT NULL CHECK (start >= 0), length INTEGER NOT NULL CHECK (length > 0),
        effect TEXT NOT NULL CHECK (effect IN ('supports', 'limits', 'excludes')), reasoning TEXT NOT NULL, {_TIME}""", {"reasoning"}),
    "claim_analysis_reviews": (f"""
        id INTEGER PRIMARY KEY, finding_id INTEGER NOT NULL REFERENCES claim_analysis_findings(id),
        outcome TEXT NOT NULL CHECK (outcome IN ('accepted', 'corrected', 'rejected')), value TEXT, reason TEXT, {_TIME},
        CHECK ((outcome = 'corrected') = (value IS NOT NULL)), CHECK (outcome = 'accepted' OR reason IS NOT NULL)""", {"reason"}),
}


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for table, (columns, _) in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, tuple(_TABLES))
    for table, (_, personal) in _TABLES.items():
        _finalize(db, table, personal, "Claim analysis is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Claim analysis is final'); END")
    db.execute("CREATE INDEX IF NOT EXISTS claim_analysis_runs_claim ON claim_analysis_runs(claim_id)")
    db.execute("CREATE INDEX IF NOT EXISTS claim_analysis_coverage_terms_finding ON claim_analysis_coverage_terms(finding_id)")
    db.execute("CREATE INDEX IF NOT EXISTS claim_analysis_reviews_finding ON claim_analysis_reviews(finding_id)")
