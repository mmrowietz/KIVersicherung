"""Protokoll zeitgesteuerter Läufe und eine Rechnung je Vertrag und Versicherungsjahr."""
from ..temporal import ensure_temporal


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS job_runs (
            id INTEGER PRIMARY KEY, job TEXT NOT NULL, ruleset TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            finished_at TEXT, checked INTEGER, created INTEGER, failed INTEGER
        );
        CREATE INDEX IF NOT EXISTS job_runs_day ON job_runs(job, effective_at);
        CREATE TABLE IF NOT EXISTS job_run_items (
            id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES job_runs(id),
            policy_id TEXT NOT NULL REFERENCES issued_policies(id), invoice_id TEXT REFERENCES invoices(id),
            outcome TEXT NOT NULL, detail TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS job_run_items_run ON job_run_items(run_id);
        CREATE UNIQUE INDEX IF NOT EXISTS invoices_one_premium_per_period
            ON invoices(policy_id, period_from) WHERE kind = 'premium';
    """)
    ensure_temporal(db, ("job_runs", "job_run_items"))
