"""Fachliche Bereiche des Datenbestands. Jeder Datenbestand gehört zu genau einem Bereich."""
from dataclasses import dataclass

from .datasets import DATASETS


@dataclass(frozen=True)
class Area:
    id: str
    name: str
    description: str
    datasets: tuple[str, ...]


AREAS = (
    Area("customers", "Kunden", "Wer ist der Kunde, und was hat sich bei ihm geändert?",
         ("customers", "customer_versions", "customer_intervals", "customer_merges", "portal_access", "portal_confirmations")),
    Area("applications", "Angebote und Anträge", "Vom Angebot über die Prüfung bis zum angenommenen Antrag.",
         ("offers", "applications", "application_prices", "application_decisions", "application_information", "application_inquiries", "identity_review", "assignments",
          "withdrawals", "standalone_prices")),
    Area("policies", "Verträge", "Vertragsstand mit fachlicher und technischer Zeit und seine Beiträge.",
         ("policies", "policy_versions", "policy_intervals", "policy_prices", "payment_terms")),
    Area("policy_changes", "Änderung und Beendigung", "Geschlüsselte Änderungen, von der Vertragsänderung bis zu Kündigung und Todesfall.",
         ("change_types", "policy_changes", "change_cases", "change_reviews", "premium_adjustments", "termination_proposals", "disclosures", "risk_end_reports",
          "cancellation_cures", "online_death_reports", "policy_transfers")),
    Area("billing", "Rechnung und Zahlung", "Forderungen, Lastschriftmandate, Zahlungen, Auszahlungen, Kontoauszüge und Sanktionsprüfung.", ("billing", "mandates", "payments", "refunds", "bank_statements", "payment_orders", "sanctions")),
    Area("dunning", "Mahnung", "Mahnverfahren mit Stufen, Sperren und Abschluss.", ("dunning",)),
    Area("claims", "Schäden", "Von der Meldung über Prüfung und Reserve bis zur Zahlung.",
         ("claims", "claim_analyses", "small_claims", "claim_decisions", "claim_reserves", "claim_payments", "instant_decision_consents", "large_losses", "annuities", "recourse", "experts", "health_records")),
    Area("reasons", "Begründungen", "Katalog der Begründungen und die Aufbereitung jedes Falls, über den eine Person entschieden hat.", ("decision_reasons", "case_reasons")),
    Area("disputes", "Einsprüche", "Einsprüche gegen Entscheidungen, Beschwerden, eigene Klagen und Verfahren vor Schlichtung, Aufsicht und Gericht.", ("disputes", "dispute_reviews", "recoveries", "proceedings", "proceeding_costs")),
    Area("documents", "Dokumente und Versand", "Erstellte Dokumente, ihre Zustellung und Hinweise per E-Mail.", ("documents", "deliveries", "mail_hints")),
    Area("mailbox", "Postfach und Dateien", "Nachrichten zwischen Kunde und Versicherer, hochgeladene Dateien und Post, die eine KI liest.", ("conversations", "attachments", "mail_readings")),
    Area("privacy", "Datenschutz", "Auskunft, Sperre und Löschläufe.", ("privacy_requests", "erasure_runs", "privacy_records")),
    Area("operations", "Ereignisse und Tageslauf", "Vertragsereignisse, ihre automatische Auswertung und die täglichen Läufe.",
         ("events", "automation", "job_runs", "rule_decisions")),
    Area("oversight", "Aufsicht über Automatik", "Wer verantwortet welchen Ablauf, was ist angehalten oder freigegeben, und was ergaben Stichproben?",
         ("automation_controls", "automation_samples", "automation_reports", "worklist_deputies", "worklist_reminders")),
    Area("accounts", "Konten", "Zugänge und Anmeldungen in einer eigenen Datenbank.", ("accounts", "personnel")),
    Area("compliance", "Aufsicht und Recht", "Rechtsquellen im amtlichen Wortlaut, Interpretationen, Prüfbefunde, Gutachten, interne Quartalsberichte, Beschlüsse der Geschäftsleitung, Produktfreigaben, Vorfälle und IT-Betrieb.", ("legal_sources", "legal_decisions", "legal_positions", "legal_fetch_rates", "legal_classifications", "legal_interpretations", "legal_runs", "legal_run_orders", "legal_reviews", "legal_findings", "legal_opinions", "legal_agent", "legal_model_checks", "legal_predictions", "reports", "governance", "product_approvals", "incidents", "backups", "system_registers", "service_providers")),
    Area("ai", "KI-Modelle", "Welche Anwendung hat welches Modell über welchen Weg gefragt, und was ist zugelassen?", ("model_calls", "model_controls", "model_measurements", "model_releases", "cross_tests")),
    Area("experiments", "Experimente", "Messung von Elementen der Kundensicht unter Pseudonym. Nicht im Explorer einsehbar.", ("experiment_register", "experiment_data")),
    Area("market", "Marktkatalog", "Quellen und Tarife anderer Versicherer, getrennt vom eigenen Bestand.", ("market_sources", "market_insurers", "market_providers", "market_products", "market_suggestions", "market_pages", "market_fetches")),
    Area("development", "Produktentwicklung", "Erzeugte Schäden, Leistungsideen und künstliche Tarife, getrennt vom Bestand.", ("benefit_analyses", "price_analyses")),
    Area("products", "Produkte", "Produktversionen liegen im Programmcode, nicht in einer Tabelle.", ("products",)),
)


def table_places(areas=AREAS, datasets=DATASETS):
    """Bereich und Datenbestand je Tabelle. Nennen zwei Bestände dieselbe Tabelle, gilt der erste im Bereich."""
    data = {item.id: item for item in datasets}
    places = {}
    for area in areas:
        for dataset in area.datasets:
            for table in data[dataset].tables:
                places.setdefault(table, (area.id, dataset))
    return places
