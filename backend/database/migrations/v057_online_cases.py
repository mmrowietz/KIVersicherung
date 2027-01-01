"""Todesfall online melden und Vertrag im Portal übertragen.

Meldungen, Einladungen und jeder Schritt bleiben stehen. Der Stand ergibt sich aus dem letzten Eintrag.
"""
from .v035_disputes import _finalize
from ..temporal import ensure_temporal

_TIME = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL"
_PERSON = "contact_first_name TEXT NOT NULL, contact_last_name TEXT NOT NULL, contact_street TEXT NOT NULL, contact_house_number TEXT NOT NULL, " \
          "contact_postal_code TEXT NOT NULL, contact_city TEXT NOT NULL"
_CONTACT = {"contact_first_name", "contact_last_name", "contact_street", "contact_house_number", "contact_postal_code", "contact_city"}
# Angaben zu Personen darf nur ein Löschlauf ersetzen.
_TABLES = {
    "online_death_reports": (f"""
        id TEXT PRIMARY KEY, contract_number TEXT NOT NULL, last_name TEXT NOT NULL, birth_date TEXT NOT NULL, date_of_death TEXT NOT NULL,
        {_PERSON}, relation TEXT NOT NULL, customer_id TEXT REFERENCES customers(id), policy_id TEXT REFERENCES issued_policies(id),
        held INTEGER NOT NULL CHECK (held IN (0, 1)), ruleset TEXT NOT NULL, {_TIME}""", _CONTACT | {"contract_number", "last_name", "birth_date", "date_of_death", "relation", "recorded_by"}),
    "online_death_report_files": (f"""
        file_id TEXT PRIMARY KEY, report_id TEXT NOT NULL UNIQUE REFERENCES online_death_reports(id), file_name TEXT NOT NULL,
        media_type TEXT NOT NULL, size INTEGER NOT NULL CHECK (size > 0), sha256 TEXT NOT NULL, scanner TEXT, ruleset TEXT NOT NULL, {_TIME}""",
        {"file_name", "sha256", "recorded_by"}),
    "online_death_report_results": (f"""
        report_id TEXT PRIMARY KEY REFERENCES online_death_reports(id), outcome TEXT NOT NULL CHECK (outcome IN ('confirmed', 'dismissed')),
        reason TEXT NOT NULL, case_id INTEGER REFERENCES change_cases(id), {_TIME}""", {"reason"}),
    "policy_transfers": (f"""
        id TEXT PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id), previous_customer_id TEXT NOT NULL REFERENCES customers(id),
        salt TEXT NOT NULL, code_hash TEXT NOT NULL, valid_until TEXT NOT NULL, ruleset TEXT NOT NULL, {_TIME}""", {"salt", "code_hash", "recorded_by"}),
    "policy_transfer_steps": (f"""
        id INTEGER PRIMARY KEY, transfer_id TEXT NOT NULL REFERENCES policy_transfers(id),
        state TEXT NOT NULL CHECK (state IN ('consented', 'rejected', 'referred', 'withdrawn', 'expired', 'executed', 'closed')),
        party TEXT NOT NULL CHECK (party IN ('previous', 'new', 'rule', 'staff')), customer_id TEXT REFERENCES customers(id), person TEXT,
        family TEXT, children INTEGER, takes_effect TEXT, premium TEXT, currency TEXT, information_id TEXT REFERENCES application_information(id),
        overridden INTEGER NOT NULL DEFAULT 0, reason TEXT NOT NULL, ruleset TEXT NOT NULL, {_TIME}""", {"person", "reason", "recorded_by"}),
    "policy_transfer_attempts": (f"""
        id INTEGER PRIMARY KEY, transfer_id TEXT NOT NULL REFERENCES policy_transfers(id), {_TIME}""", {"recorded_by"}),
}
TABLES = tuple(_TABLES)
_INDEXES = (("online_death_reports", "customer_id"), ("online_death_reports", "effective_at"), ("policy_transfers", "policy_id"),
            ("policy_transfers", "previous_customer_id"), ("policy_transfer_steps", "transfer_id"), ("policy_transfer_steps", "customer_id"),
            ("policy_transfer_attempts", "transfer_id"))


def apply(db):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    for table, (columns, _) in _TABLES.items():
        db.execute(f"CREATE TABLE IF NOT EXISTS {table} ({columns})")
    ensure_temporal(db, TABLES)
    for table, (_, personal) in _TABLES.items():
        _finalize(db, table, personal, "Online case record is final")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_stay BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'Online case record is final'); END")
    for table, column in _INDEXES:
        db.execute(f"CREATE INDEX IF NOT EXISTS {table}_{column} ON {table}({column})")
