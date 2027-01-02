"""Vollständiger Vorgangskatalog: Vorgänge der Produkte und übergreifende Vorgänge, je mit Auslösern und Prozess.

Jede schreibende Route und jeder Tageslauf nennt hier seine Vorgänge. ``tests/test_vorgangspfade.py`` prüft das.
"""
from ..api.channels import ROUTES
from ..jobs import daily
from ..modules.policies.change_types import DISCLOSURE
from ..modules.products import presentation
from . import general_events, staff_tasks
from .catalog import process_catalog

AREAS = {"public": "Öffentlicher Auftritt", "customer": "Kundenportal", "technical": "Technischer Arbeitsplatz", "internal": "Interne Steuerung", "admin": "Kontenverwaltung"}
_CANCELLATIONS = ("payment_default", "first_premium_rescission", "insurer_ordinary", "insurer_after_claim")
_DEATH = ("policyholder_death", "policyholder_death_continuation")
_AFTER = ("contract_issue", "application_rejection", "start_confirmation_request", "application_refusal", "portal_invitation")  # Schritte des automatischen Abschlusses
_SUBMISSION = ("application_submission", "identity_proof_request", "identity_proof_expiry", *_AFTER)
_CONFIRMATION = ("identity_proof_result", "start_confirmation", *_AFTER)
_SCREENED = ("sanctions_list_update", "sanctions_screening")  # Vor jeder Zahlung
_SMALL_CLAIM = ("claim_grant_check", "claim_review", "claim_decision", "claim_payment_proposal", "claim_payment_approval")  # Regel für kleine Schäden
_BANK = ("bank_entry_assignment", "payment_receipt", "payment_reversal", "claim_repayment", "payment_default_cure", "refund_order", "insurer_message")
_WITHDRAWAL = ("withdrawal_declaration", "application_withdrawal")
# Abhilfen, die eine Entscheidung über einen Einspruch im selben Schritt ausführt
_REMEDIES = ("invoice_waiver", "dunning_hold_placement", "premium_adjustment_reversal", "cancellation_withdrawal", "customer_cancellation",
             "special_cancellation", "customer_after_claim", "application_withdrawal", "claim_review", "claim_decision", "claim_reassignment", *_AFTER)

# Behandlung einer schreibenden Route und die Vorgänge, die sie auslösen kann.
ROUTE_EVENTS = {
    "quote": ("premium_calculation",), "demo_premium": ("premium_calculation",),
    "application_information": ("application_information", "premium_calculation"), "offer_information": ("application_information",),
    "public_application": _SUBMISSION, "application": _SUBMISSION,
    "public_offer": ("offer_creation",), "offer": ("offer_creation",),
    "accept_public_offer": ("offer_acceptance", *_SUBMISSION), "accept_offer": ("offer_acceptance", *_SUBMISSION),
    "confirm_application": _CONFIRMATION, "confirm_own_application": _CONFIRMATION,
    "issue": ("application_assessment", *_AFTER), "revoke": ("application_withdrawal",),
    "public_withdrawal": _WITHDRAWAL, "withdraw_contract": _WITHDRAWAL,
    "supplement_withdrawal": ("withdrawal_supplement", "application_withdrawal"), "name_refund_account": ("refund_account",),
    "request_access_code": ("portal_code_request",), "activate_access": ("portal_activation",), "link_contract": ("portal_contract_link",),
    "request_portal_confirmation": ("portal_confirmation_request",), "enter_portal_confirmation": ("portal_confirmation",), "request_duplicate_code": ("portal_code_request", "customer_message"),
    "disclose_own_data": ("customer_disclosure", "customer_message"), "request_own_erasure": ("erasure_request", "customer_message"),
    "request_own_restriction": ("processing_restriction", "customer_message"),
    "preview_own_birth_date": ("birth_date_preview",), "attach_birth_date_proof": ("customer_message", "file_upload"),
    "correct_own_birth_date": ("birth_date_correction", "customer_message", "conversation_closure"),
    "assign": ("application_assignment",), "resolve_identity": ("identity_resolution", "inquiry_closure", *_AFTER),
    "cancel": ("customer_cancellation",), "cancel_after_increase": ("special_cancellation",),
    "cancel_after_claim": ("customer_after_claim",), "cancel_after_disclosure": ("customer_after_disclosure",), "report_risk_end": ("risk_lapsed", "double_insurance"),
    "open_disclosure_case": ("disclosure_case_opening",), "answer_disclosure": ("disclosure_answer",), "record_disclosure_answer": ("disclosure_answer",),
    "decide_disclosure_case": ("disclosure_decision", "disclosure_contest", "risk_increase_termination", "disclosure_adjustment"),
    "sign_disclosure_letter": ("disclosure_dispatch", "disclosure_rescission", "disclosure_termination", "disclosure_adjustment"),
    "change_policy": ("household_change",), "change_tariff": ("tariff_change",),
    "change_payment_frequency": ("payment_frequency_change",), "grant_mandate": ("mandate_grant",), "revoke_mandate": ("mandate_revocation",),
    "request_payment_deferral": ("payment_deferral", "customer_message"),
    "withdraw_cancellation": ("cancellation_withdrawal",), "withdraw_own_cancellation": ("cancellation_withdrawal",),
    "change_holder": ("policyholder_change",), "insurer_cancel": _CANCELLATIONS,
    "reject_termination_proposal": ("termination_proposal_rejection",),
    "propose_decision_reason": ("decision_reason_proposal",), "release_decision_reason": ("decision_reason_release",),
    "reject_decision_reason": ("decision_reason_rejection",), "retire_decision_reason": ("decision_reason_retirement",), "dismiss_reason_gap": ("reason_gap_dismissal",),
    "record_payment": ("payment_receipt", "payment_default_cure", "refund_order"), "record_payout": ("payment_payout", *_SCREENED), "reverse_payment": ("payment_reversal",),
    "place_dunning_hold": ("dunning_hold_placement",), "release_dunning_hold": ("dunning_hold_release",),
    "preview_adjustment": ("adjustment_preview",), "approve_adjustment": ("adjustment_approval",), "reject_adjustment": ("adjustment_rejection",),
    "assign_process_owner": ("automation_owner_assignment",), "pause_process": ("automation_pause",), "resume_process": ("automation_resume",),
    "release_process_rules": ("automation_rule_release",), "review_process_sample": ("automation_sample_review",),
    "propose_resolution": ("board_resolution_proposal",), "vote_resolution": ("board_resolution_vote",), "notify_resolution": ("key_function_notice",),
    "report_incident": ("incident_report",), "assess_incident": ("incident_assessment",), "add_incident_measure": ("incident_measure",),
    "submit_incident_report": ("incident_submission",), "notify_incident_customers": ("incident_customer_notice",), "waive_incident_notice": ("incident_notice_waiver",),
    "close_incident": ("incident_closure",), "assess_provider": ("provider_assessment",),
    "save_privacy_document": ("privacy_record_save",), "advise_privacy_document": ("privacy_advice",), "submit_privacy_document": ("board_resolution_proposal",),
    "save_product_dossier": ("product_dossier_save",), "give_product_opinion": ("product_opinion",), "submit_product_dossier": ("board_resolution_proposal",), "stop_product_sale": ("product_sale_stop",),
    "assign_worklist_deputy": ("worklist_deputy_assignment",),
    "set_ai_switch": ("ai_switch_change",), "set_ai_budget": ("ai_budget_change",),
    "assign_ai_model": ("ai_assignment_change",), "release_ai_path": ("ai_path_release",), "revoke_ai_path": ("ai_path_revocation",),
    "start_cross_test": ("cross_test_run",), "resume_cross_test": ("cross_test_run",), "judge_cross_test_case": ("cross_test_verdict",),
    "adopt_cross_test": ("cross_test_adoption",), "start_ai_measurement": ("model_check",), "decide_ai_release": ("ai_model_release", "ai_model_revocation"),
    "report_claim": ("claim_report", "instant_decision_change"), "supplement_claim": ("claim_supplement",), "add_claim_item": ("claim_item_report",),
    "add_claim_note": ("claim_note",), "assign_claim": ("claim_reassignment",), "start_claim_review": ("claim_review",),
    "answer_claim_question": ("claim_dialogue_answer",), "complete_claim_dialogue": ("claim_dialogue_completion",),
    "confirm_claim_coverage": ("claim_coverage_assignment",),
    "start_claim_analysis": ("claim_analysis",), "review_claim_analysis": ("claim_analysis_review",),
    "request_claim_advance": ("claim_advance_request",), "answer_claim_advance": ("claim_advance_decision",),
    "admit_health_staff": ("health_staff_admission",), "open_health_case": ("health_case_opening",), "add_health_entry": ("health_entry",), "change_health_members": ("health_member_change",),
    "add_health_consent": ("health_consent_record",), "withdraw_health_consent": ("health_consent_withdrawal",), "attach_health_document": ("health_document",),
    "submit_large_loss": ("board_resolution_proposal",), "propose_annuity": ("annuity_proposal",), "change_annuity": ("annuity_change",), "confirm_annuity_reserve": ("annuity_reserve",),
    "decide_annuity": ("annuity_decision",), "review_annuity": ("annuity_review",), "admit_expert": ("expert_admission",), "end_expert": ("expert_ending",),
    "preview_commission": (), "commission_expert": ("expert_commissioning",),  # Die Vorschau speichert nichts.
    "record_expert_result": ("expert_result",), "record_expert_invoice": ("expert_invoice", *_SCREENED),
    "decide_claim": ("claim_decision", "claim_payment_proposal"), "propose_claim_payment": ("claim_payment_proposal",),
    "approve_claim_payment": ("claim_payment_approval", *_SCREENED), "reject_claim_payment": ("claim_payment_rejection",),
    "record_claim_repayment": ("claim_repayment",),
    "confirm_claim_demand": ("claim_demand", *_SMALL_CLAIM, *_SCREENED), "review_claim_hint": ("claim_hint_review",), "switch_claim_hint": ("claim_hint_switch",),
    "report_own_claim_party": ("claim_party_report",), "report_claim_party": ("claim_party_report",), "demand_recourse": ("recourse_demand",), "drop_recourse": ("recourse_drop",),
    "answer_recourse": ("recourse_answer",), "receive_recourse": ("recourse_receipt",),
    "start_conversation": ("customer_message", "insurer_message"), "send_message": ("customer_message", "insurer_message"),
    "request_mail_code": ("mail_code_request",), "confirm_mail_address": ("mail_confirmation",), "record_mail_return": ("mail_return",),
    "change_own_mail_settings": ("mail_preference_change",), "change_customer_mail_settings": ("mail_preference_change",),
    "change_own_instant_decision": ("instant_decision_change",), "change_claim_instant_decision": ("instant_decision_change",), "withdraw_instant_decision": ("instant_decision_change",),
    "read_conversation": ("conversation_reading",), "note_conversation": ("conversation_note",),
    "assign_conversation": ("conversation_assignment",), "close_conversation": ("conversation_closure",),
    "review_message": ("conversation_review",), "start_message_triage": ("message_triage",),
    "import_bank_statement": ("bank_statement_import", *_BANK), "assign_bank_entry": ("bank_entry_resolution", "payment_receipt", "payment_reversal", "claim_repayment", "payment_default_cure", "refund_order"),
    "explain_bank_entry": ("bank_entry_resolution",), "return_bank_entry": ("bank_entry_return", *_SCREENED), "clear_bank_deviation": ("bank_deviation_clearance",),
    "decide_sanctions_hit": ("sanctions_hit_decision",), "report_sanctions_hit": ("sanctions_report_submission",),
    "add_letter": ("proceeding_letter",), "adopt_finding": ("proceeding_letter_check", "deadline_entry"), "dismiss_finding": ("proceeding_letter_check",),
    "close_letter": ("proceeding_letter_check",), "start_letter_reading": ("letter_reading",),
    "file_dispute": ("dispute_filing", "dispute_decision"), "supplement_dispute": ("dispute_supplement",), "withdraw_dispute": ("dispute_withdrawal",),
    "assign_dispute": ("dispute_assignment",), "question_dispute": ("dispute_question",), "extend_dispute": ("dispute_interim_notice",),
    "assess_dispute": ("dispute_assessment",), "decide_dispute": ("dispute_decision", *_REMEDIES),
    "open_proceeding": ("proceeding_opening",), "open_defence": ("claim_defence",), "note_proceeding": ("proceeding_note",), "assign_proceeding": ("proceeding_assignment",),
    "record_proceeding_result": ("proceeding_result",), "record_proceeding_effect": ("proceeding_effect", "proceeding_implementation", "claim_review", "claim_decision", "claim_payment_proposal"),
    "implement_proceeding": ("proceeding_implementation", "claim_reclaim_waiver", *_REMEDIES), "appeal_proceeding": ("proceeding_appeal",),
    "propose_recovery": ("recovery_proposal",), "approve_recovery": ("recovery_approval",), "reject_recovery": ("recovery_rejection",),
    "withdraw_recovery": ("recovery_withdrawal",), "file_recovery": ("recovery_filing",),
    "record_proceeding_cost": ("proceeding_cost",), "enter_deadline": ("deadline_entry",), "confirm_deadline": ("deadline_confirmation",),
    "complete_deadline": ("deadline_completion",), "cancel_deadline": ("deadline_cancellation",),
    "attach_to_conversation": ("file_upload",), "attach_to_claim": ("file_upload",),
    "close_event_review": ("event_review_closure",), "retry_delivery": ("delivery_retry",), "close_delivery": ("delivery_closure",),
    "change_own_customer": ("customer_change", "address_change"), "change_customer": ("customer_change", "address_change"),
    "merge": ("customer_merge",), "reverse_merge": ("customer_merge_reversal",), "correct_birth_date": ("birth_date_correction",),
    "report_death": (*_DEATH, "death_report_confirmation"),
    "report_death_online": ("death_report_intake",), "attach_death_certificate": ("death_report_certificate",),
    "dismiss_death_report": ("death_report_dismissal",),
    "policy_transfer_invite": ("policy_transfer_invitation",), "policy_transfer_withdraw": ("policy_transfer_withdrawal",),
    "look_transfer": (), "look_own_transfer": (),  # Liest nur, gespeichert wird höchstens ein Fehlversuch.
    "preview_transfer": ("application_information", "policy_transfer_consent"),
    "preview_own_transfer": ("application_information", "policy_transfer_consent"),
    "consent_transfer": ("policy_transfer_consent",), "consent_own_transfer": ("policy_transfer_consent",),
    "review_transfer": ("policy_transfer_review_request",), "resolve_transfer": ("policy_transfer_decision",),
    "revoke_transfer": ("policy_transfer_withdrawal",), "revoke_own_transfer": ("policy_transfer_withdrawal",),
    "retract_death": ("policyholder_death_retraction",),
    "disclose_customer": ("customer_disclosure",), "request_erasure": ("erasure_request",),
    "place_privacy_measure": ("processing_restriction", "erasure_hold_placement"),
    "lift_privacy_measure": ("processing_release", "erasure_hold_release"),
    "assess": ("compliance_assessment",),
    "classify_position": ("position_classification",), "release_classification": ("position_classification_release",),
    "propose_interpretation": ("legal_interpretation_proposal",), "release_interpretation": ("legal_interpretation_release",),
    "reject_interpretation": ("legal_interpretation_rejection",),
    "start_legal_updates": ("legal_source_update", "legal_decision_withdrawal"),
    "set_legal_fetch_rates": ("legal_fetch_rate_change",),
    "release_elements": ("element_catalogue_release",), "add_experiment": ("experiment_registration",), "add_experiment_kind": ("experiment_kind_approval",), "approve_experiment_kind": ("experiment_kind_approval",), "revoke_experiment_kind": ("experiment_kind_revocation",), "approve_experiment": ("experiment_approval",),
    "start_experiment": ("experiment_start",), "shut_down_experiment": ("experiment_shutdown",), "evaluate_experiment": ("experiment_evaluation",),
    "observe_experience": ("experience_observation",), "object_to_experiments": ("experiment_objection",),
    "add_claim_sample": ("claim_sample_creation",), "add_benefit_idea": ("benefit_idea",), "simulate_benefit": ("benefit_simulation",),
    "add_tariff_sample": ("tariff_sample_creation",), "estimate_benefit_prices": ("benefit_price_estimation",),
    "add_market_source": ("market_source_registration",), "review_market_source": ("market_source_review",),
    "add_market_product": ("market_capture",), "add_market_value": ("market_capture",),
    "add_market_page": ("market_page_registration",), "fetch_market_page": ("market_fetch", "market_tariff_recognition"), "check_market_page": ("market_page_check",),
    "add_market_place_sources": ("market_place_registration",), "fetch_market_source": ("market_fetch", "market_tariff_recognition"),
    "decide_market_tariff": ("market_tariff_decision", "market_capture", "market_page_registration", "market_provider_link"),
    "add_market_values": ("market_capture", "market_page_check"), "link_market_provider": ("market_provider_link",),
    "fetch_market_register": ("market_fetch", "market_register_import"),
    "import_market_captures": ("market_source_registration", "market_source_review", "market_capture", "market_provider_import"),
    "save_process_draft": ("process_draft",), "create_review": ("compliance_review",), "create_termination_reviews": ("compliance_review",), "propose_finding": ("compliance_finding_proposal",),
    "create_automation_reviews": ("compliance_review",), "order_agent_review": ("agent_order",), "order_agent_interpretation": ("agent_order",),
    "release_finding": ("compliance_approval",), "reject_finding": ("compliance_rejection",),
    "release_opinion": ("legal_opinion_release",), "reject_opinion": ("legal_opinion_rejection",),
    "create_report": ("supervisory_report_draft",), "approve_report": ("supervisory_report_approval",), "return_report": ("supervisory_report_return",),
    "import_personnel": ("personnel_import",),
    "create_account": ("account_creation",), "change_account_roles": ("account_role_change",), "confirm_account_right": ("account_right_request", "account_right_grant"), "disable_account": ("account_disabling",),
    "enable_account": ("account_enabling",), "reset_account_password": ("password_reset",), "reset_account_second_factor": ("second_factor_reset_request", "second_factor_reset"),
    "preview_erasure": ("erasure_preview",), "approve_erasure": ("erasure_approval",), "reject_erasure": ("erasure_rejection",),
}
JOB_EVENTS = {
    daily.CONCLUSION_JOB: ("application_assessment", "identity_match", "identity_proof_request", "identity_proof_expiry", "start_confirmation_expiry", "inquiry_closure", *_AFTER),
    daily.ACCESS_JOB: ("portal_invitation", "portal_code_request", "portal_code_expiry"),
    daily.TRANSFER_JOB: ("policy_transfer_expiry", "policy_transfer_execution", "policyholder_change"),
    daily.RENEWAL_JOB: ("contract_renewal",), daily.ADJUSTMENT_JOB: ("premium_adjustment",),
    daily.JOB: ("invoice_creation",), daily.DUNNING_JOB: ("dunning_notice",), daily.PROPOSAL_JOB: ("termination_proposal", "nonrenewal_proposal"),
    daily.REFUND_JOB: ("withdrawal_check", "application_withdrawal", "refund_order", "refund_payout", *_SCREENED),
    daily.BANK_JOB: (*_BANK, "bank_reconciliation"), daily.SANCTIONS_JOB: _SCREENED,
    daily.SMALL_CLAIM_JOB: (*_SMALL_CLAIM, "claim_hint_scan", "claim_hint_deletion", *_SCREENED), daily.RECOURSE_JOB: ("recourse_check",),
    daily.EVENT_JOB: ("event_evaluation",), daily.DELIVERY_JOB: ("document_delivery", "mail_notice", "receipt_proof"), daily.MAIL_JOB: ("mail_notice",),
    daily.MAILBOX_JOB: ("conversation_supervision", "file_check"), daily.DISPUTE_JOB: ("dispute_supervision", "proceeding_supervision", "recovery_lapse"),
    daily.EXPERIMENT_JOB: ("experiment_end", "experiment_evaluation", "experiment_data_deletion"),
    daily.EXPERIMENT_START_JOB: ("experiment_start", "experiment_shutdown"), daily.TARIFF_JOB: ("market_tariff_decision", "market_capture", "market_page_registration", "market_provider_link"),
    daily.STAFF_JOB: ("account_creation", "account_disabling"), daily.IDEA_JOB: ("benefit_simulation",),
    daily.OVERSIGHT_JOB: ("automation_sample_draw", "automation_report"),
    daily.WORKLIST_JOB: ("worklist_reminder",), daily.REPORT_JOB: ("supervisory_report_draft",), daily.PRODUCT_JOB: ("product_metrics",), daily.DISCLOSURE_JOB: ("disclosure_expiry",), daily.ANNUITY_JOB: ("annuity_payment", *_SCREENED), daily.INCIDENT_JOB: ("incident_detection", "incident_reminder"),
    daily.IT_JOB: ("backup_creation", "backup_test", "backup_expiry", "system_register_update"),
    daily.REVIEW_JOB: ("event_review_closure", "event_document_reissue"), daily.RETRY_JOB: ("delivery_retry",), daily.REMEDY_JOB: ("dispute_decision",),
    daily.RECOVERY_JOB: ("recovery_proposal",), daily.ERASURE_JOB: ("erasure_preview", "erasure_approval", "erasure_rejection"),
}
AUTH_EVENTS = {"login": ("login",), "logout": ("logout",), "password": ("password_change",),
               "second-factor-setup": ("second_factor_setup",), "second-factor": ("second_factor_setup", "second_factor_check")}  # /api/auth/…

# python3 -m backend.auth
CLI_EVENTS = ("personnel_import", "account_creation", "account_role_change", "account_disabling", "account_enabling", "password_reset", "second_factor_reset")

# python3 -m backend.jobs.backups
IT_CLI_EVENTS = ("backup_creation", "backup_test")

# Tägliche Aktualisierung im Server und python3 -m backend.jobs.legal_daily, legal_import, legal_decisions und legal_positions
LEGAL_CLI_EVENTS = ("legal_source_update", "legal_decision_withdrawal")

# Lesende Anfragen des Portals, die beim ersten Mal etwas festhalten
READ_EVENTS = {"policy_documents": ("document_opening",), "policy_document_pdf": ("document_opening",), "own_experiments": ("experiment_assignment",)}

# Regelmäßiger Abruf im Server, python3 -m backend.jobs.market_fetch und market_register
MARKET_EVENTS = ("market_fetch", "market_register_import")

# Hintergrundlauf im Server und python3 -m backend.jobs.legal_agent. Urteilsvorhersage (legal_prediction) nur als Befehl
AGENT_EVENTS = ("agent_run",)
ANALYSIS_EVENTS = ("claim_analysis",)  # Hintergrundlauf im Server
READING_EVENTS = ("message_triage", "message_answer", "letter_reading")  # Hintergrundlauf im Server
OPINION_EVENTS = ("legal_opinion_proposal",)  # Beim Serverstart, nach dem Abgleich der Rechtsquellen und python3 -m backend.jobs.legal_opinions
AGENT_CLI_EVENTS = ("agent_run", "model_check", "prediction_set_creation", "model_prediction")

# Grafische Prozesse und ihre Vorgänge.
PROCESS_EVENTS = {
    "policy-issuance": ("premium_calculation", "offer_creation", "offer_acceptance", "application_information", "application_submission", "application_assessment", "identity_match", "identity_proof_request",
                        "identity_proof_result", "identity_proof_expiry", "identity_resolution", "start_confirmation_request", "start_confirmation",
                        "start_confirmation_expiry", "inquiry_closure", "application_refusal",
                        "application_assignment", "application_rejection", "contract_issue", "portal_invitation", "withdrawal_declaration", "withdrawal_supplement", "withdrawal_check",
                        "application_withdrawal", "refund_order", "refund_account", "refund_payout"),
    "claim-handling": ("claim_report", "instant_decision_change", "claim_item_report", "claim_supplement", "claim_dialogue_answer", "claim_dialogue_completion", "claim_coverage_assignment", "claim_reassignment", "claim_analysis",
                       "claim_analysis_review", "claim_review", "claim_note", "claim_decision", "claim_advance_request", "claim_advance_decision", "claim_payment_proposal",
                       "claim_payment_approval", "claim_payment_rejection", "claim_repayment", "claim_reclaim_waiver", "claim_defence",
                       "claim_demand", "claim_grant_check", "claim_hint_review", "claim_hint_deletion", "claim_hint_scan", "claim_hint_switch",
                       "claim_party_report", "recourse_check", "recourse_demand", "recourse_drop", "recourse_answer", "recourse_receipt",
                       "health_staff_admission", "health_case_opening", "health_entry", "health_member_change", "health_consent_record", "health_consent_withdrawal", "health_document",
                       "annuity_proposal", "annuity_change", "annuity_reserve", "annuity_decision", "annuity_payment", "annuity_review",
                       "expert_admission", "expert_ending", "expert_commissioning", "expert_result", "expert_invoice"),
    "policy-change": ("customer_change", "address_change", "household_change", "birth_date_correction", "tariff_change",
                      "payment_frequency_change", "mandate_grant", "mandate_revocation", "policyholder_change",
                      "policyholder_death_continuation", "policyholder_death_retraction", "adjustment_preview", "adjustment_approval",
                      "adjustment_rejection", "premium_adjustment", "premium_adjustment_reversal",
                      "disclosure_case_opening", "disclosure_answer", "disclosure_decision", "disclosure_dispatch", "disclosure_expiry", "disclosure_adjustment",
                      "policy_transfer_invitation", "policy_transfer_consent", "policy_transfer_review_request", "policy_transfer_decision",
                      "policy_transfer_withdrawal", "policy_transfer_expiry", "policy_transfer_execution"),
    "cancellation": ("customer_cancellation", "special_cancellation", "customer_after_claim", "termination_proposal", "termination_proposal_rejection",
                     *_CANCELLATIONS, *DISCLOSURE, "customer_after_disclosure", "risk_lapsed", "double_insurance", "policyholder_death", "cancellation_withdrawal", "payment_default_cure",
                     "death_report_intake", "death_report_certificate", "death_report_dismissal", "death_report_confirmation"),
    "renewal": ("nonrenewal_proposal", "insurer_ordinary", "termination_proposal_rejection", "contract_renewal"),
    "supervisory-report": ("supervisory_report_draft", "supervisory_report_approval", "supervisory_report_return"),
}


def triggers():
    """Je Vorgang die Stellen, an denen er ausgelöst wird."""
    result = {}

    def add(codes, label):
        for code in codes:
            if label not in result.setdefault(code, []):
                result[code].append(label)
    for area, routes in ROUTES.items():
        for method, _, name in routes:
            if method == "POST" or name in READ_EVENTS and area == "customer":
                add(ROUTE_EVENTS[name] if method == "POST" else READ_EVENTS[name], AREAS[area])
    for codes in AUTH_EVENTS.values():
        add(codes, "Anmeldung")
    for codes in JOB_EVENTS.values():
        add(codes, "Tageslauf")
    add(AGENT_EVENTS, "KI-Agent")
    add(ANALYSIS_EVENTS, "Schadenauswertung")
    add(READING_EVENTS, "Post lesen mit KI")
    add(MARKET_EVENTS, "Marktabruf")
    add(OPINION_EVENTS, "Serverstart und Rechtsabgleich")
    add(CLI_EVENTS + IT_CLI_EVENTS + LEGAL_CLI_EVENTS + MARKET_EVENTS + AGENT_CLI_EVENTS + OPINION_EVENTS, "Kommandozeile")
    return result


def _staff(code):
    task = staff_tasks.task_of(code)
    return task and {"task": task.code, "title": task.title, "role": staff_tasks.ROLES[task.role][0], "description": staff_tasks.ROLES[task.role][1]}


def event_catalog():
    """Vorgänge je Produkt samt den übergreifenden. ``executed_by`` nennt, ob der Katalog die Folgen steuert."""
    known, result = triggers(), presentation.event_catalog()
    titles, processes = {item["id"]: item["title"] for item in process_catalog()}, {}
    for process, codes in PROCESS_EVENTS.items():
        for code in codes:
            processes.setdefault(code, []).append({"id": process, "title": titles[process]})

    def complete(events, executed_by):
        return [dict(event, executed_by=executed_by, triggers=known.get(event["code"], []), processes=processes.get(event["code"], []),
                     staff=_staff(event["code"]))
                for event in events]
    for entry in result["catalogs"]:
        entry["catalog"] = dict(entry["catalog"], events=complete(entry["catalog"]["events"], "catalog"))
    return dict(result, processes=PROCESS_EVENTS, general={"version": general_events.VERSION,
                                 "events": complete([event.describe() for event in general_events.EVENTS], "process")})
