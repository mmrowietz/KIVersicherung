"""Zeitspalten und Migrationen für die lokalen fachlichen und technischen Tabellen."""
from .clock import utc_now  # noqa: F401  Von hier beziehen Fachmodule und Migrationen die Uhr.


# Ausdrücke beziehen sich auf die einzufügende bzw. zu migrierende Zeile.
# Fachliche Daten haben im lokalen Modell Tagesauflösung.
BASES = {
    "customers": ("{r}.recorded_at", "substr({r}.recorded_at, 1, 10)"),
    "customer_versions": ("{r}.recorded_at", "{r}.effective_at"),
    "identity_requests": ("{r}.recorded_at", "{r}.effective_at"),
    "identity_candidates": ("{r}.recorded_at", "{r}.effective_at"),
    "identity_decisions": ("{r}.recorded_at", "{r}.effective_at"),
    "customer_merges": ("{r}.recorded_at", "{r}.effective_at"),
    "customer_merge_reversals": ("{r}.recorded_at", "{r}.effective_at"),
    "customer_change_reasons": ("{r}.recorded_at", "{r}.effective_at"),
    "invoices": ("{r}.recorded_at", "{r}.effective_at"),
    "payments": ("{r}.recorded_at", "{r}.effective_at"),
    "payment_frequencies": ("{r}.recorded_at", "{r}.effective_at"),
    "invoice_installments": ("{r}.recorded_at", "{r}.effective_at"),
    "sepa_mandates": ("{r}.recorded_at", "{r}.effective_at"),
    "sepa_mandate_endings": ("{r}.recorded_at", "{r}.effective_at"),
    "dunning_cases": ("{r}.recorded_at", "{r}.effective_at"),
    "dunning_case_items": ("{r}.recorded_at", "{r}.effective_at"),
    "dunning_notices": ("{r}.recorded_at", "{r}.effective_at"),
    "dunning_closures": ("{r}.recorded_at", "{r}.effective_at"),
    "dunning_holds": ("{r}.recorded_at", "{r}.effective_at"),
    "dunning_hold_releases": ("{r}.recorded_at", "{r}.effective_at"),
    "termination_proposals": ("{r}.recorded_at", "{r}.effective_at"),
    "termination_proposal_decisions": ("{r}.recorded_at", "{r}.effective_at"),
    "cancellation_cures": ("{r}.recorded_at", "{r}.effective_at"),
    "cancellation_cure_results": ("{r}.recorded_at", "{r}.effective_at"),
    "withdrawal_instructions": ("{r}.recorded_at", "{r}.effective_at"),
    "withdrawal_declarations": ("{r}.recorded_at", "{r}.effective_at"),
    "withdrawal_supplements": ("{r}.recorded_at", "{r}.effective_at"),
    "withdrawal_decisions": ("{r}.recorded_at", "{r}.effective_at"),
    "withdrawal_results": ("{r}.recorded_at", "{r}.effective_at"),
    "application_information": ("{r}.recorded_at", "{r}.effective_at"),
    "application_consents": ("{r}.recorded_at", "{r}.effective_at"),
    "portal_invitation_orders": ("{r}.recorded_at", "{r}.effective_at"),
    "portal_invitation_results": ("{r}.recorded_at", "{r}.effective_at"),
    "portal_letters": ("{r}.recorded_at", "{r}.effective_at"),
    "conversations": ("{r}.recorded_at", "{r}.effective_at"),
    "conversation_entries": ("{r}.recorded_at", "{r}.effective_at"),
    "conversation_reads": ("{r}.recorded_at", "{r}.effective_at"),
    "disputes": ("{r}.recorded_at", "{r}.effective_at"),
    "dispute_entries": ("{r}.recorded_at", "{r}.effective_at"),
    "dispute_assessments": ("{r}.recorded_at", "{r}.effective_at"),
    "dispute_assessment_points": ("{r}.recorded_at", "{r}.effective_at"),
    "dispute_decisions": ("{r}.recorded_at", "{r}.effective_at"),
    "proceedings": ("{r}.recorded_at", "{r}.effective_at"),
    "proceeding_entries": ("{r}.recorded_at", "{r}.effective_at"),
    "proceeding_deadlines": ("{r}.recorded_at", "{r}.effective_at"),
    "proceeding_deadline_entries": ("{r}.recorded_at", "{r}.effective_at"),
    "proceeding_costs": ("{r}.recorded_at", "{r}.effective_at"),
    "proceeding_reserves": ("{r}.recorded_at", "{r}.effective_at"),
    "proceeding_claim_items": ("{r}.recorded_at", "{r}.effective_at"),
    "proceeding_recovery_items": ("{r}.recorded_at", "{r}.effective_at"),
    "recoveries": ("{r}.recorded_at", "{r}.effective_at"),
    "recovery_statements": ("{r}.recorded_at", "{r}.effective_at"),
    "recovery_statement_items": ("{r}.recorded_at", "{r}.effective_at"),
    "recovery_items": ("{r}.recorded_at", "{r}.effective_at"),
    "recovery_decisions": ("{r}.recorded_at", "{r}.effective_at"),
    "mail_preferences": ("{r}.recorded_at", "{r}.effective_at"),
    "mail_notices": ("{r}.recorded_at", "{r}.effective_at"),
    "mail_codes": ("{r}.recorded_at", "{r}.effective_at"),
    "mail_code_entries": ("{r}.recorded_at", "{r}.effective_at"),
    "mail_returns": ("{r}.recorded_at", "{r}.effective_at"),
    "document_postal_attempts": ("{r}.recorded_at", "{r}.effective_at"),
    "attachments": ("{r}.recorded_at", "{r}.effective_at"),
    "attachment_checks": ("{r}.recorded_at", "{r}.effective_at"),
    "application_intakes": ("{r}.recorded_at", "{r}.effective_at"),
    "application_inquiries": ("{r}.recorded_at", "{r}.effective_at"),
    "application_inquiry_results": ("{r}.recorded_at", "{r}.effective_at"),
    "application_inquiry_attempts": ("{r}.recorded_at", "{r}.effective_at"),
    "application_letters": ("{r}.recorded_at", "{r}.effective_at"),
    "application_start_changes": ("{r}.recorded_at", "{r}.effective_at"),
    "refund_orders": ("{r}.recorded_at", "{r}.effective_at"),
    "refund_accounts": ("{r}.recorded_at", "{r}.effective_at"),
    "refund_results": ("{r}.recorded_at", "{r}.effective_at"),
    "premium_adjustments": ("{r}.recorded_at", "{r}.effective_at"),
    "premium_adjustment_items": ("{r}.recorded_at", "{r}.effective_at"),
    "premium_adjustment_decisions": ("{r}.recorded_at", "{r}.effective_at"),
    "claims": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_statements": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_assignments": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_items": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_item_assessments": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_item_findings": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_item_coverages": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_dialogues": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_dialogue_entries": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_notes": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_reviews": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_decisions": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_advance_requests": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_advance_answers": ("{r}.recorded_at", "{r}.effective_at"),
    "instant_decision_consents": ("{r}.recorded_at", "{r}.effective_at"),
    "decision_reasons": ("{r}.recorded_at", "{r}.effective_at"),
    "decision_reason_states": ("{r}.recorded_at", "{r}.effective_at"),
    "case_preparations": ("{r}.recorded_at", "{r}.effective_at"),
    "case_reasons": ("{r}.recorded_at", "{r}.effective_at"),
    "case_reason_reviews": ("{r}.recorded_at", "{r}.effective_at"),
    **dict.fromkeys(("message_marks", "message_reviews", "message_answers", "reading_runs", "reading_results", "proceeding_letters", "proceeding_letter_findings",
                     "proceeding_letter_checks"), ("{r}.recorded_at", "{r}.effective_at")),
    **dict.fromkeys(("sanctions_lists", "sanctions_entries", "sanctions_refreshes", "sanctions_checks", "sanctions_hits", "sanctions_decisions", "sanctions_reports",
                     "bank_statements", "bank_entries", "bank_reviews", "bank_candidates", "payment_orders", "bank_assignments", "bank_reconciliations", "bank_clearances"),
                    ("{r}.recorded_at", "{r}.effective_at")),
    **dict.fromkeys(("claim_analysis_runs", "claim_analysis_results", "claim_analysis_findings", "claim_analysis_coverage_terms", "claim_analysis_reviews"),
                    ("{r}.recorded_at", "{r}.effective_at")),
    **dict.fromkeys(("claim_demands", "claim_demand_items", "claim_rule_checks", "claim_hints", "claim_hint_reviews"), ("{r}.recorded_at", "{r}.effective_at")),
    **dict.fromkeys(("online_death_reports", "online_death_report_files", "online_death_report_results", "policy_transfers",
                     "policy_transfer_steps", "policy_transfer_attempts"), ("{r}.recorded_at", "{r}.effective_at")),
    "claim_reserves": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_payments": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_payment_decisions": ("{r}.recorded_at", "{r}.effective_at"),
    "claim_repayments": ("{r}.recorded_at", "{r}.effective_at"),
    "job_runs": ("{r}.recorded_at", "{r}.effective_at"),
    "job_run_items": ("{r}.recorded_at", "{r}.effective_at"),
    "invoice_segments": ("{r}.recorded_at", "{r}.period_from"),
    "documents": ("{r}.recorded_at", "{r}.effective_at"),
    "action_decision_closures": ("{r}.recorded_at", "{r}.effective_at"),
    "document_deliveries": ("{r}.recorded_at", "{r}.effective_at"),
    "document_delivery_attempts": ("{r}.recorded_at", "{r}.effective_at"),
    "document_delivery_decisions": ("{r}.recorded_at", "{r}.effective_at"),
    "document_proof_letters": ("{r}.recorded_at", "{r}.effective_at"),
    "document_receipts": ("{r}.recorded_at", "{r}.received_on"),
    "automation_owners": ("{r}.recorded_at", "{r}.effective_at"),
    "automation_switches": ("{r}.recorded_at", "{r}.effective_at"),
    "automation_releases": ("{r}.recorded_at", "{r}.effective_at"),
    "automation_samples": ("{r}.recorded_at", "{r}.effective_at"),
    "automation_sample_results": ("{r}.recorded_at", "{r}.effective_at"),
    "automation_reports": ("{r}.recorded_at", "{r}.effective_at"),
    **dict.fromkeys(("governance_resolutions", "governance_votes", "governance_notices", "incidents", "incident_assessments", "incident_measures", "incident_submissions",
                     "incident_notices", "incident_recipients", "incident_reminders", "incident_closures", "backups", "backup_tests", "backup_removals", "system_registers",
                     "service_providers", "privacy_setup", "privacy_documents", "privacy_advice",
                     "product_adoptions", "product_dossiers", "product_opinions", "product_stops", "product_metrics",
                     "disclosure_cases", "disclosure_hearings", "disclosure_answers", "disclosure_decisions", "disclosure_results", "risk_end_reports",
                     "claim_large_losses", "annuities", "annuity_decisions", "annuity_reserves", "annuity_approvals", "annuity_payments", "annuity_reviews",
                     "experts", "expert_endings", "expert_commissions", "expert_results", "expert_invoices",
                     "claim_third_parties", "recourse_checks", "recourse_cases", "recourse_decisions", "recourse_answers", "recourse_receipts", "claim_hint_tallies", "claim_hint_switches"), ("{r}.recorded_at", "{r}.effective_at")),
    "supervisory_reports": ("{r}.recorded_at", "{r}.effective_at"),
    "supervisory_report_decisions": ("{r}.recorded_at", "{r}.effective_at"),
    "portal_confirmation_codes": ("{r}.recorded_at", "{r}.effective_at"),
    "portal_confirmation_entries": ("{r}.recorded_at", "{r}.effective_at"),
    "security_notices": ("{r}.recorded_at", "{r}.effective_at"),
    "customer_letters": ("{r}.recorded_at", "{r}.effective_at"),
    "rule_decisions": ("{r}.recorded_at", "{r}.effective_at"),
    "worklist_deputies": ("{r}.recorded_at", "{r}.effective_at"),
    "worklist_reminders": ("{r}.recorded_at", "{r}.effective_at"),
    "premium_adjustment_approvals": ("{r}.recorded_at", "{r}.effective_at"),
    "customer_privacy_requests": ("{r}.recorded_at", "{r}.effective_at"),
    "customer_privacy_measures": ("{r}.recorded_at", "{r}.effective_at"),
    "customer_privacy_measure_endings": ("{r}.recorded_at", "{r}.effective_at"),
    "erasure_runs": ("{r}.recorded_at", "{r}.effective_at"),
    "erasure_run_decisions": ("{r}.recorded_at", "{r}.effective_at"),
    "erasure_items": ("{r}.recorded_at", "{r}.effective_at"),
    "erasure_results": ("{r}.recorded_at", "{r}.effective_at"),
    "policy_change_withdrawals": ("{r}.recorded_at", "{r}.effective_at"),
    "change_types": ("{r}.recorded_at", "{r}.effective_at"),
    "change_cases": ("{r}.recorded_at", "{r}.effective_at"),
    "change_effects": ("{r}.recorded_at", "{r}.effective_at"),
    "change_reviews": ("{r}.recorded_at", "{r}.effective_at"),
    "policy_changes": ("{r}.recorded_at", "{r}.effective_at"),
    "policy_premium_calculations": ("{r}.recorded_at", "{r}.effective_at"),
    "policy_change_evaluations": ("{r}.recorded_at", "{r}.effective_at"),
    "application_calculations": ("{r}.recorded_at", "{r}.effective_at"),
    "application_decisions": ("{r}.recorded_at", "{r}.effective_at"),
    "customer_assignments": ("{r}.recorded_at", "{r}.effective_at"),
    "premium_calculations": ("{r}.calculated_at", "substr({r}.calculated_at, 1, 10)"),
    "applications": ("{r}.recorded_at", "{r}.effective_at"),
    "offers": ("{r}.recorded_at", "{r}.effective_at"),
    "offer_acceptances": ("{r}.recorded_at", "{r}.effective_at"),
    "issued_policies": (
        "COALESCE((SELECT recorded_at FROM policy_versions WHERE policy_id = {r}.id AND change_key = 'issue' ORDER BY id LIMIT 1), "
        "(SELECT recorded_at FROM applications WHERE id = {r}.application_id))",
        "(SELECT effective_at FROM applications WHERE id = {r}.application_id)",
    ),
    "policy_versions": ("{r}.recorded_at", "{r}.effective_at"),
    "policy_snapshots": (
        "{r}.recorded_at",
        "COALESCE(CASE WHEN json_valid({r}.snapshot) THEN json_extract({r}.snapshot, '$.effective_at') END, substr({r}.recorded_at, 1, 10))",
    ),
    "domain_events": ("{r}.recorded_at", "COALESCE(date({r}.occurred_at), substr({r}.recorded_at, 1, 10))"),
    "event_outbox": (
        "COALESCE({r}.processed_at, (SELECT recorded_at FROM domain_events WHERE id = {r}.event_id))",
        "(SELECT business_valid_from FROM domain_events WHERE id = {r}.event_id)",
    ),
    "event_outbox_history": (
        "(SELECT recorded_at FROM domain_events WHERE id = {r}.event_id)",
        "(SELECT business_valid_from FROM domain_events WHERE id = {r}.event_id)",
    ),
    "action_decisions": (
        "{r}.decided_at",
        "(SELECT business_valid_from FROM domain_events WHERE id = {r}.event_id)",
    ),
}
# Nur noch für ältere Migrationen: v026 und v027 führen diese Tabellen zusammen.
BASES.update({name: ("{r}.recorded_at", "{r}.effective_at") for name in (
    "customer_death_reports", "customer_death_retractions", "customer_death_contracts", "customer_death_measures",
    "policy_holder_requests", "policy_tariff_requests", "policy_renewals", "policy_premium_adjustments", "termination_requests")})
COLUMNS = ("technical_valid_from", "technical_valid_to", "business_valid_from", "business_valid_to")


def _stamp(expression):
    # SQLite strftime rundet Sekundenbruchteile. Diese bleiben hier separat erhalten.
    zone = "CASE WHEN substr(x, -6, 1) IN ('+', '-') THEN substr(x, -6) WHEN substr(x, -1) = 'Z' THEN 'Z' ELSE '' END"
    digits = "min(6, length(x) - 20 - CASE WHEN substr(x, -6, 1) IN ('+', '-') THEN 6 WHEN substr(x, -1) = 'Z' THEN 1 ELSE 0 END)"
    return f"""(SELECT COALESCE(
        strftime('%Y-%m-%dT%H:%M:%S', substr(x, 1, 19) || ({zone})) || '.' ||
        CASE WHEN substr(x, 20, 1) = '.' THEN
            substr(substr(x, 21, max(0, {digits})) || '000000', 1, 6)
        ELSE '000000' END || '+00:00',
        strftime('%Y-%m-%dT%H:%M:%f', 'now') || '000+00:00'
    ) FROM (SELECT {expression} AS x))"""


def ensure_temporal(db, names):
    """Erweitert vorhandene Tabellen und befüllt sie aus ihren Zeitquellen."""
    db.execute("SAVEPOINT temporal_migration")
    try:
        _ensure_temporal(db, names)
    except Exception:
        db.execute("ROLLBACK TO temporal_migration")
        db.execute("RELEASE temporal_migration")
        raise
    db.execute("RELEASE temporal_migration")


def _ensure_temporal(db, names):
    migrated = set()
    for name in names:
        columns = {row[1] for row in db.execute(f'PRAGMA table_info("{name}")')}
        if not columns:
            continue
        newly_added = "technical_valid_from" not in columns
        if newly_added:
            migrated.add(name)
        for column in COLUMNS:
            if column not in columns:
                db.execute(f'ALTER TABLE "{name}" ADD COLUMN "{column}" TEXT')
        technical, business = BASES[name]
        technical = _stamp(technical.format(r="r"))
        business = business.format(r="r")
        if newly_added and name == "event_outbox":
            # Bereits verarbeitete Altzeilen besitzen einen bekannten Wechselzeitpunkt.
            db.execute(f"""
                INSERT INTO event_outbox_history
                (event_id, processed_at, technical_valid_from, technical_valid_to, business_valid_from)
                SELECT o.event_id, NULL, d.technical_valid_from, {_stamp("o.processed_at")}, d.business_valid_from
                FROM event_outbox o JOIN domain_events d ON d.id = o.event_id
                WHERE o.processed_at IS NOT NULL
            """)
        if newly_added:
            db.execute(f"""
                UPDATE "{name}" AS r SET technical_valid_from = {technical},
                    business_valid_from = COALESCE({business}, substr({technical}, 1, 10))
                WHERE technical_valid_from IS NULL OR business_valid_from IS NULL
            """)
        technical_new, business_new = BASES[name]
        technical_new = _stamp(technical_new.format(r="NEW"))
        business_new = business_new.format(r="NEW")
        db.execute(f"""
            CREATE TRIGGER IF NOT EXISTS temporal_insert_{name}
            AFTER INSERT ON "{name}"
            WHEN NEW.technical_valid_from IS NULL OR NEW.business_valid_from IS NULL
            BEGIN
                UPDATE "{name}" SET
                    technical_valid_from = COALESCE(NEW.technical_valid_from, {technical_new}),
                    business_valid_from = COALESCE(NEW.business_valid_from, {business_new}, substr({technical_new}, 1, 10))
                WHERE rowid = NEW.rowid;
            END
        """)
    if "policy_versions" in names:
        if "policy_versions" in migrated:
            db.execute("""
            UPDATE policy_versions AS v SET technical_valid_to = (
                SELECT n.technical_valid_from FROM policy_versions n
                WHERE n.policy_id = v.policy_id AND n.change_key = v.change_key
                  AND (n.recorded_at > v.recorded_at OR (n.recorded_at = v.recorded_at AND n.id > v.id))
                ORDER BY n.recorded_at, n.id LIMIT 1
            ) WHERE technical_valid_to IS NULL
            """)
        db.execute("""
            CREATE TRIGGER IF NOT EXISTS temporal_close_policy_version
            AFTER INSERT ON policy_versions
            BEGIN
                UPDATE policy_versions SET technical_valid_to = NEW.recorded_at
                WHERE policy_id = NEW.policy_id AND change_key = NEW.change_key
                  AND id <> NEW.id AND technical_valid_to IS NULL;
            END
        """)
