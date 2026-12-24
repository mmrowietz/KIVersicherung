from ...database.specifications.types import WorkflowSpec, step

_CONTRACT = ("customers", "customer_merges", "policies", "policy_versions", "policy_changes", "policy_intervals", "application_prices",
             "products", "privacy_requests", "erasure_runs")

SPEC = WorkflowSpec("claim-handling", "3", (
    step("intake", "implemented", "atomic", "Meldung mit Teilschäden und Eingangsbestätigung speichern, später Teilschäden, Ergänzungen und interne Notizen.",
         reads=(*_CONTRACT, "claims", "claim_reserves", "customer_versions", "customer_intervals"), appends=("claims", "claim_reserves", "documents"),
         rules=("Vorgänge claim_report und claim_item_report der Produktversion am Schadentag.",
                "Angaben des Kunden bleiben unverändert, eine gleiche Meldung wird abgelehnt.",
                "Reserve je Teilschaden nach phv-reserve-demo-v1, gespeichert wird jede Änderung.")),
    step("policy", "implemented", "atomic", "Versicherungsschutz am Schadentag je Teilschaden prüfen und mit Regelversion festhalten.",
         reads=(*_CONTRACT, "claims", "claim_reserves", "customer_versions", "customer_intervals"), appends=("claims", "claim_reserves", "documents"),
         rules=("Regel phv-claims-demo-v1. Die erste Zuordnung entsteht in der Transaktion der Meldung.",
                "Vorgang claim_reassignment, nur mit Begründung und zu Verträgen dieses Kunden.")),
    step("analysis", "planned", "planned", "Vorschläge aus den Angaben ableiten, siehe docs/schadenauswertung.md.",
         reads=("claims", "products"), appends=("claim_analyses",)),
    step("review", "implemented", "atomic", "Schaden in Prüfung nehmen oder die Prüfung übernehmen.",
         reads=(*_CONTRACT, "claims", "claim_decisions", "claim_reserves", "customer_versions"), appends=("claim_decisions", "claim_reserves"),
         rules=("Vorgang claim_review der Produktversion am Schadentag.", "Jede Übernahme bleibt gespeichert.")),
    step("decision", "implemented", "atomic", "Entscheidungen je Teilschaden mit Schreiben an den Kunden speichern.",
         reads=(*_CONTRACT, "claims", "claim_decisions", "claim_reserves", "customer_versions", "customer_intervals"),
         appends=("claim_decisions", "claim_reserves", "documents"),
         rules=("Vorgang claim_decision. Nur die prüfende Person entscheidet.",
                "Leistung nur mit Versicherungsschutz und unveränderter Deckung.",
                "Leistungsgrenze je Schaden und Leistungsart über alle Teilschäden.",
                "Eine Entscheidung gilt, solange ihre Deckungsprüfung die neueste ist.")),
    step("payment", "planned", "planned", "Nur freigegebene Leistungen abrechnen.",
         reads=("claims", "claim_decisions"), appends=("billing",)),
))
