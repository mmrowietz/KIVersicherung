"""Zuschnitt der Gutachten: Welches Gutachten welche Vorgänge einstuft, siehe docs/recht/automatisierungsgutachten.md.

Jeder Vorgang des Katalogs gehört zu genau einem Gutachten, das prüft ``tests/test_gutachten.py``. Gutachten zu fehlenden Prozessen
beschreiben ihre Schritte selbst. Die Texte liegen in ``texts/`` und werden nach der Zitatprüfung in ``legal.db`` übernommen.
"""
import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache

from ..review_subjects import catalog
from ..staff_tasks import AREAS as _AREAS

VERSION = "gutachten-zuschnitt-v1"
KINDS = {"basis": "Grundlage", "existing": "Vorhandener Prozess", "missing": "Fehlender Prozess"}
AREAS = _AREAS | {"company": "Unternehmen und Organisation"}


@dataclass(frozen=True)
class Scope:
    code: str
    title: str
    area: str
    events: tuple[str, ...] = ()
    start: str = ""  # Vorschriften, bei denen die Prüfung beginnt. Sie sind selbst noch nicht geprüft

    @property
    def kind(self):
        return {"G": "basis", "B": "existing", "N": "missing"}[self.code[0]]


SCOPES = {item.code: item for item in (Scope(*values) for values in (
    ("G1", "Automatisierte Entscheidungen über Kunden", "compliance"),
    ("G2", "Verantwortung und Kontrolle im Versicherungsunternehmen", "compliance"),
    ("G3", "Einsatz von KI", "compliance"),
    ("B1", "Angebot, Antrag und Annahmeentscheidung", "application",
     ("premium_calculation", "offer_creation", "offer_acceptance", "application_information", "application_submission", "application_assessment", "inquiry_closure",
      "application_refusal", "application_rejection", "contract_issue", "start_confirmation_request", "start_confirmation",
      "start_confirmation_expiry")),
    ("B2", "Identität und Zuordnung von Kunden", "customer",
     ("identity_resolution", "identity_match", "identity_proof_request", "identity_proof_result", "identity_proof_expiry", "application_assignment",
      "customer_merge", "customer_merge_reversal")),
    ("B3", "Widerruf und Rücknahme des Antrags", "application",
     ("application_withdrawal", "withdrawal_declaration", "withdrawal_supplement", "withdrawal_check")),
    ("B4", "Kundendaten und Vertragsdaten ändern", "change",
     ("customer_change", "address_change", "household_change", "birth_date_correction", "payment_frequency_change", "mandate_grant",
      "mandate_revocation", "tariff_change", "birth_date_preview")),
    ("B5", "Versicherungsnehmer wechseln", "change",
     ("policyholder_change", "policy_transfer_invitation", "policy_transfer_consent", "policy_transfer_review_request",
      "policy_transfer_decision", "policy_transfer_withdrawal", "policy_transfer_expiry", "policy_transfer_execution")),
    ("B6", "Todesfall", "change",
     ("policyholder_death", "policyholder_death_continuation", "policyholder_death_retraction", "death_report_intake",
      "death_report_certificate", "death_report_dismissal", "death_report_confirmation")),
    ("B7", "Beiträge im Bestand anpassen", "change",
     ("premium_adjustment", "premium_adjustment_reversal", "adjustment_preview", "adjustment_approval", "adjustment_rejection")),
    ("B8", "Verlängerung und Ablauf", "term",
     ("contract_renewal", "nonrenewal_proposal")),
    ("B9", "Kündigung durch den Kunden", "termination",
     ("customer_cancellation", "customer_after_claim", "special_cancellation", "cancellation_withdrawal")),
    ("B10", "Kündigung wegen Zahlungsverzugs", "termination",
     ("payment_default", "first_premium_rescission", "payment_default_cure", "termination_proposal", "termination_proposal_rejection")),
    ("B11", "Ordentliche Kündigung und Kündigung nach Schaden durch den Versicherer", "termination",
     ("insurer_ordinary", "insurer_after_claim")),
    ("B12", "Rechnung, Zahlung und Guthaben", "billing",
     ("invoice_creation", "payment_receipt", "payment_reversal", "payment_payout", "refund_order", "refund_account", "refund_payout",
      "bank_statement_import", "bank_entry_assignment", "bank_entry_resolution", "bank_entry_return", "bank_reconciliation", "bank_deviation_clearance")),
    ("B13", "Mahnung, Mahnsperre und Erlass", "billing",
     ("dunning_notice", "payment_deferral", "dunning_hold_placement", "dunning_hold_release", "invoice_waiver")),
    ("B14", "Offene Forderungen gerichtlich geltend machen", "billing",
     ("recovery_proposal", "recovery_approval", "recovery_rejection", "recovery_withdrawal", "recovery_lapse", "recovery_filing")),
    ("B15", "Schaden melden und ergänzen", "claim",
     ("claim_report", "claim_item_report", "claim_reassignment", "claim_supplement", "claim_note", "claim_dialogue_answer",
      "claim_dialogue_completion", "instant_decision_change", "claim_demand")),
    ("B16", "Schaden prüfen und Deckung bestimmen", "claim",
     ("claim_review", "claim_coverage_assignment", "claim_analysis", "claim_analysis_review", "claim_hint_review", "claim_hint_deletion", "claim_hint_scan", "claim_hint_switch")),
    ("B17", "Über den Schaden entscheiden", "claim",
     ("claim_decision", "claim_advance_request", "claim_advance_decision", "claim_grant_check")),
    ("B18", "Schaden bezahlen und zurückfordern", "claim",
     ("claim_payment_proposal", "claim_payment_approval", "claim_payment_rejection", "claim_repayment", "claim_reclaim_waiver")),
    ("B19", "Klagen gegen Kunden abwehren", "claim",
     ("claim_defence",)),
    ("B20", "Einsprüche und Beschwerden", "customer",
     ("dispute_filing", "dispute_supplement", "dispute_withdrawal", "dispute_assignment", "dispute_question", "dispute_interim_notice",
      "dispute_assessment", "dispute_decision", "dispute_supervision")),
    ("B21", "Verfahren vor Schlichtung, Aufsicht und Gericht", "customer",
     ("proceeding_opening", "proceeding_note", "proceeding_assignment", "proceeding_result", "proceeding_effect", "proceeding_implementation",
      "proceeding_appeal", "proceeding_cost", "proceeding_supervision", "deadline_entry", "deadline_confirmation", "deadline_completion",
      "deadline_cancellation", "proceeding_letter", "letter_reading", "proceeding_letter_check")),
    ("B22", "Nachrichten, Dateien und Versand", "operation",
     ("customer_message", "insurer_message", "mail_preference_change", "mail_code_request", "mail_confirmation", "conversation_reading",
      "conversation_note", "conversation_assignment", "conversation_closure", "conversation_supervision", "file_upload", "file_check",
      "document_delivery", "mail_notice", "mail_return", "delivery_retry", "delivery_closure", "receipt_proof", "document_opening", "conversation_review", "message_triage", "message_answer")),
    ("B23", "Datenauskunft, Löschung und Einschränkung", "customer",
     ("customer_disclosure", "erasure_request", "erasure_hold_placement", "erasure_hold_release", "erasure_preview", "erasure_approval",
      "erasure_rejection", "processing_restriction", "processing_release")),
    ("B24", "Ereignisse auswerten und Prüfliste", "operation",
     ("event_evaluation", "event_review_closure", "event_document_reissue")),
    ("B25", "Portalzugang und Anmeldung", "account",
     ("login", "logout", "password_change", "second_factor_setup", "second_factor_check", "portal_invitation", "portal_code_request", "portal_activation", "portal_code_expiry",
      "portal_contract_link", "portal_confirmation_request", "portal_confirmation")),
    ("B26", "Konten und Rechte der Mitarbeitenden", "account",
     ("personnel_import", "account_creation", "account_role_change", "account_right_request", "account_right_grant", "account_disabling", "account_enabling", "password_reset",
      "second_factor_reset_request", "second_factor_reset")),
    ("B27", "Experimente mit Kunden", "experiment",
     ("element_catalogue_release", "experiment_registration", "experiment_approval", "experiment_kind_approval", "experiment_kind_revocation", "experiment_start", "experiment_shutdown", "experiment_end",
      "experiment_evaluation", "experiment_assignment", "experience_observation", "experiment_objection", "experiment_data_deletion")),
    ("B28", "Marktbeobachtung und Abruf fremder Seiten", "market",
     ("market_source_registration", "market_source_review", "market_capture", "market_fetch", "market_register_import", "market_provider_import",
      "market_page_registration", "market_page_check", "market_place_registration", "market_tariff_recognition", "market_tariff_decision",
      "market_provider_link")),
    ("B29", "Produktentwicklung und Preisermittlung", "development",
     ("claim_sample_creation", "benefit_idea", "benefit_simulation", "tariff_sample_creation", "benefit_price_estimation")),
    ("B30", "Recht beobachten und auslegen", "compliance",
     ("legal_source_update", "legal_fetch_rate_change", "legal_decision_withdrawal", "position_classification", "position_classification_release",
      "legal_interpretation_proposal", "legal_interpretation_release", "legal_interpretation_rejection")),
    ("B31", "Prozesse und Begründungen rechtlich prüfen, auch mit KI", "compliance",
     ("compliance_assessment", "process_draft", "compliance_review", "compliance_finding_proposal", "compliance_approval", "compliance_rejection",
      "agent_order", "agent_run", "model_check", "prediction_set_creation", "model_prediction", "cross_test_run", "cross_test_verdict", "cross_test_adoption", "legal_opinion_proposal", "legal_opinion_release",
      "legal_opinion_rejection", "decision_reason_proposal", "decision_reason_release", "decision_reason_rejection", "decision_reason_retirement", "reason_gap_dismissal")),
    ("B32", "Berichte an die Aufsicht", "compliance",
     ("supervisory_report_draft", "supervisory_report_approval", "supervisory_report_return")),
    ("B33", "Automatische Abläufe beaufsichtigen", "compliance",
     ("automation_owner_assignment", "automation_pause", "automation_resume", "automation_rule_release", "automation_sample_draw", "automation_sample_review",
      "automation_report", "worklist_deputy_assignment", "worklist_reminder", "ai_switch_change", "ai_budget_change",
      "ai_path_release", "ai_path_revocation", "ai_assignment_change", "ai_model_release", "ai_model_revocation")),
    ("B34", "Sanktionslisten abgleichen und Treffer klären", "compliance",
     ("sanctions_list_update", "sanctions_screening", "sanctions_hit_decision", "sanctions_report_submission")),
    ("B35", "Beschlüsse fassen und Schlüsselfunktionen besetzen", "company",
     ("board_resolution_proposal", "board_resolution_vote", "key_function_notice")),
    ("B36", "IT-Vorfälle und Datenpannen behandeln", "company",
     ("incident_report", "incident_detection", "incident_assessment", "incident_measure", "incident_submission", "incident_customer_notice",
      "incident_notice_waiver", "incident_reminder", "incident_closure")),
    ("B37", "Daten sichern, Systeme erfassen und Dienstleister einstufen", "company",
     ("backup_creation", "backup_test", "backup_expiry", "system_register_update", "provider_assessment")),
    ("B38", "Datenschutz-Nachweise führen und bestätigen", "company",
     ("privacy_record_save", "privacy_advice")),
    ("B39", "Produkte und Tarife freigeben, überwachen und anhalten", "development",
     ("product_dossier_save", "product_opinion", "product_sale_stop", "product_metrics")),
    ("B40", "Falsche Angaben und Gefahrerhöhung: Anhörung, Anpassung, Kündigung, Rücktritt und Anfechtung", "change",
     ("disclosure_case_opening", "disclosure_answer", "disclosure_decision", "disclosure_dispatch", "disclosure_expiry", "disclosure_rescission", "disclosure_contest", "disclosure_termination",
      "risk_increase_termination", "disclosure_adjustment")),
    ("B41", "Kündigung nach einer Anpassung, Wegfall des Risikos und Mehrfachversicherung", "termination",
     ("customer_after_disclosure", "risk_lapsed", "double_insurance")),
    ("B42", "Personenschäden: Gesundheitsakte, Einwilligung, Großschaden und Rente", "claim",
     ("health_staff_admission", "health_case_opening", "health_entry", "health_member_change", "health_consent_record", "health_consent_withdrawal", "health_document",
      "annuity_proposal", "annuity_change", "annuity_reserve", "annuity_decision", "annuity_payment", "annuity_review")),
    ("B43", "Sachverständige zulassen, beauftragen und bezahlen", "claim",
     ("expert_admission", "expert_ending", "expert_commissioning", "expert_result", "expert_invoice")),
    ("B44", "Rückgriff bei Dritten nach einer Schadenzahlung", "claim",
     ("claim_party_report", "recourse_check", "recourse_demand", "recourse_drop", "recourse_answer", "recourse_receipt")),
    ("N1", "Produktfreigabe und Überwachung der Produkte", "development", (), "§ 23 VAG, IDD"),
    ("N2", "Tarifkalkulation und Zeichnungsrichtlinien", "development", (), "§ 31 VAG"),
    ("N3", "Beratung und Vertrieb, auch durch einen Chatbot", "application", (), "§§ 6, 7 VVG, KI-Verordnung"),
    ("N4", "Vermittler anbinden, beaufsichtigen und vergüten", "application", (), "§§ 48 ff. VAG, §§ 59 ff. VVG"),
    ("N5", "Falsche Angaben, Gefahrerhöhung, Rücktritt und Anfechtung", "application", (), "§§ 19 bis 27, 37 VVG"),
    ("N6", "Wegfall des Risikos und mehrfache Versicherung", "change", (), "§§ 78 bis 80 VVG"),
    ("N7", "Rückgriff bei Dritten nach einer Zahlung", "claim", (), "§ 86 VVG"),
    ("N8", "Sachverständige und Dienstleister im Schaden steuern", "claim", (), "§ 32 VAG, Art. 28 DSGVO"),
    ("N9", "Personenschäden, Renten und Großschäden", "claim", (), "§§ 842 ff. BGB, Art. 9 DSGVO"),
    ("N10", "Betrugserkennung", "claim", (), "Art. 6, 22 DSGVO, KI-Verordnung"),
    ("N11", "Sanktionslisten und Geldwäsche", "compliance", (), "EU-Sanktionsverordnungen, GwG"),
    ("N12", "Schadenreserven und versicherungstechnische Rückstellungen", "claim", (), "§§ 75 ff. VAG, RechVersV"),
    ("N13", "Rückversicherung", "company", (), "§ 23 VAG, Solvency II"),
    ("N14", "Kapitalanlage und Liquidität", "company", (), "§ 124 VAG"),
    ("N15", "Buchhaltung, Jahresabschluss und Ertragsteuern", "company", (), "HGB, AO, RechVersV"),
    ("N16", "Versicherungsteuer anmelden und abführen", "billing", (), "VersStG, AO"),
    ("N17", "Solvabilität, eigene Risikobeurteilung und Meldungen", "company", (), "§§ 27, 89 ff. VAG"),
    ("N18", "Geschäftsleitung und Schlüsselfunktionen", "company", (), "§§ 23 bis 31 VAG"),
    ("N19", "Ausgliederung und Dienstleister", "company", (), "§ 32 VAG, DORA"),
    ("N20", "IT-Betrieb, Vorfälle und Notfälle", "company", (), "DORA"),
    ("N21", "Datenpannen, Folgenabschätzung und Datenschutzbeauftragte", "customer", (), "Art. 33 bis 39 DSGVO, BDSG"),
    ("N22", "KI-Systeme einführen und überwachen", "compliance", (), "KI-Verordnung, KI-MIG"),
    ("N23", "Hinweise von Beschäftigten", "company", (), "HinSchG"),
    ("N24", "Werbung, Einwilligung und Kundenbindung", "customer", (), "UWG, Art. 6, 7, 21 DSGVO"),
    ("N25", "Aufbewahrung und Archiv", "company", (), "HGB, AO, DSGVO"),
))}
OF_EVENT = {event: item.code for item in SCOPES.values() for event in item.events}


@lru_cache(maxsize=1)
def subjects():
    """Prüfsumme des Gegenstands je Gutachten. Ändert sich ein eingestufter Vorgang, passt das Gutachten nicht mehr."""
    points = {}
    for subject in catalog().values():
        if subject.kind == "event":
            points.setdefault(subject.code.rsplit(":", 1)[1], set()).update((subject.state, *point) for point in subject.points)
    return {item.code: hashlib.sha256(json.dumps([item.title, [[event, sorted(points[event])] for event in item.events]], ensure_ascii=False).encode()).hexdigest()[:16]
            for item in SCOPES.values()}
