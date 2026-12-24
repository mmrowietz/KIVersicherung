from ...database.specifications.types import WorkflowSpec, step

_CONTRACT = ("customers", "customer_merges", "policies", "policy_versions", "policy_changes", "policy_intervals", "application_prices",
             "products", "privacy_requests", "erasure_runs")

SPEC = WorkflowSpec("claim-handling", "2", (
    step("intake", "implemented", "atomic", "Meldung mit Teilschäden und Eingangsbestätigung speichern, später Teilschäden, Ergänzungen und interne Notizen.",
         reads=(*_CONTRACT, "claims", "customer_versions", "customer_intervals"), appends=("claims", "documents"),
         rules=("Vorgänge claim_report und claim_item_report der Produktversion am Schadentag.",
                "Angaben des Kunden bleiben unverändert, eine gleiche Meldung wird abgelehnt.")),
    step("policy", "implemented", "atomic", "Versicherungsschutz am Schadentag je Teilschaden prüfen und mit Regelversion festhalten.",
         reads=(*_CONTRACT, "claims", "customer_versions", "customer_intervals"), appends=("claims", "documents"),
         rules=("Regel phv-claims-demo-v1. Die erste Zuordnung entsteht in der Transaktion der Meldung.",
                "Vorgang claim_reassignment, nur mit Begründung und zu Verträgen dieses Kunden.")),
    step("analysis", "planned", "planned", "Vorschläge aus den Angaben ableiten, siehe docs/schadenauswertung.md.",
         reads=("claims", "products"), appends=("claim_analyses",)),
    step("review", "planned", "planned", "Sachverhalt und Compliance prüfen.",
         reads=("claims", "claim_analyses", "legal_sources"), appends=("claim_decisions",)),
    step("decision", "planned", "planned", "Entscheidung und Nachweise historisieren.",
         reads=("claims", "claim_decisions"), appends=("claim_decisions", "documents")),
    step("payment", "planned", "planned", "Nur freigegebene Leistungen abrechnen.",
         reads=("claims", "claim_decisions"), appends=("billing",)),
))
