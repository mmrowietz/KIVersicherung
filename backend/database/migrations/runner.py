"""Versionierte Migrationen. Der Stand steht in PRAGMA user_version."""
import sqlite3
import threading
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone

from . import v001_baseline, v002_birth_date, v003_billing_documents, v004_contract_customer, v005_invoice_segments, v006_job_runs, v007_payments, v008_dunning, v009_insurer_termination, v010_customer_birth_date, v011_payment_plans, v012_policy_holders, v013_death_reports, v014_privacy, v015_renewals, v016_tariff_changes, v017_premium_adjustments, v018_claims, v019_claim_decisions, v020_claim_reserves, v021_claim_payments, v022_insurance_tax, v023_document_deliveries, v024_event_reviews, v025_offers, v026_change_types, v027_change_reviews, v028_cancellation_cures, v029_withdrawals, v030_customer_termination, v031_application_conclusion, v032_pre_contract_information, v033_portal_access, v034_conversations, v035_disputes, v036_dispute_decisions, v037_mail_hints, v038_proceedings, v039_defences, v040_recoveries, v041_claim_coverages, v042_mail_addresses, v043_recovery_statements, v044_statutory_rights, v045_instant_decision_consents, v046_decision_reasons, v047_statutory_deviations, v048_automation_oversight, v049_worklist, v050_followups, v051_portal_self_service, v052_claim_analyses, v053_supervisory_reports, v054_prepared_mail, v055_payment_traffic, v056_small_claims, v057_online_cases, v058_governance, v059_incidents, v060_it_operations, v061_data_protection, v062_product_approval, v063_disclosure, v064_injuries, v065_recourse

MIGRATIONS = (v001_baseline, v002_birth_date, v003_billing_documents, v004_contract_customer,
              v005_invoice_segments, v006_job_runs, v007_payments, v008_dunning, v009_insurer_termination, v010_customer_birth_date,
              v011_payment_plans, v012_policy_holders, v013_death_reports, v014_privacy, v015_renewals,
              v016_tariff_changes, v017_premium_adjustments, v018_claims, v019_claim_decisions, v020_claim_reserves, v021_claim_payments, v022_insurance_tax, v023_document_deliveries, v024_event_reviews, v025_offers, v026_change_types,
              v027_change_reviews, v028_cancellation_cures, v029_withdrawals, v030_customer_termination,
              v031_application_conclusion, v032_pre_contract_information, v033_portal_access, v034_conversations, v035_disputes,
              v036_dispute_decisions, v037_mail_hints, v038_proceedings, v039_defences, v040_recoveries, v041_claim_coverages, v042_mail_addresses, v043_recovery_statements, v044_statutory_rights,
              v045_instant_decision_consents, v046_decision_reasons, v047_statutory_deviations, v048_automation_oversight,
              v049_worklist, v050_followups, v051_portal_self_service, v052_claim_analyses, v053_supervisory_reports, v054_prepared_mail, v055_payment_traffic, v056_small_claims, v057_online_cases, v058_governance, v059_incidents, v060_it_operations, v061_data_protection, v062_product_approval, v063_disclosure, v064_injuries, v065_recourse)
LATEST = len(MIGRATIONS)
_lock = threading.Lock()


def version(db):
    return db.execute("PRAGMA user_version").fetchone()[0]


def _backup(db, path, current):
    """Sichert einen vorhandenen Bestand, bevor sein Schema geändert wird."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table'").fetchone():
        return
    directory = path.parent / "backups"
    directory.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    with closing(sqlite3.connect(directory / f"{path.stem}-v{current}-{stamp}.db")) as copy:
        db.backup(copy)


def _dangling(db):
    """Zahl der Verweise ins Leere je Tabelle und Ziel."""
    return Counter((row[0], row[2]) for row in db.execute("PRAGMA foreign_key_check"))


def _run(db, number, migration):
    """Ersetzt eine Migration Tabellen, auf die andere verweisen, ruhen die Fremdschlüssel.

    Vor dem Speichern darf es nicht mehr Verweise ins Leere geben als zuvor. Alte Fehler halten die Aktualisierung nicht auf.
    """
    rebuilds = getattr(migration, "REBUILDS_REFERENCED_TABLES", False)
    if rebuilds:
        db.execute("PRAGMA foreign_keys = OFF")  # Wirkt nur außerhalb einer Transaktion.
    try:
        former = _dangling(db) if rebuilds else None
        migration.apply(db)
        if rebuilds and _dangling(db) - former:
            raise sqlite3.IntegrityError(f"Migration {number} hinterlässt ungültige Verweise.")
        db.execute(f"PRAGMA user_version = {number}")
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        if rebuilds:
            db.execute("PRAGMA foreign_keys = ON")


def migrate(db, path):
    if version(db) >= LATEST:
        return
    with _lock:
        current = version(db)
        if current >= LATEST:
            return
        _backup(db, path, current)
        for number, migration in enumerate(MIGRATIONS[current:], current + 1):
            _run(db, number, migration)
