from ...database.specifications.types import WorkflowSpec, step

SPEC = WorkflowSpec("cancellation", "2", (
    step("request", "implemented", "read_only", "Policenstand für Storno bestimmen.",
         reads=("policies", "policy_versions", "policy_intervals", "products")),
    step("review", "implemented", "atomic", "Prüfung und Erfassung gehören zur Stornotransaktion.",
         reads=("products", "policy_intervals", "assignments", "claims", "claim_decisions", "customer_merges", "change_cases"),
         appends=("change_reviews",),
         rules=("Nur zulässige Produktgründe und Fristen akzeptieren.",
                "Vorgang customer_after_claim: Frist der Produktversion ab Zugang der letzten Entscheidung über einen Schaden, "
                "wirksam ab dem Folgetag, spätestens zum Ende des laufenden Versicherungsjahres.",
                "Abgelehnte Fristprüfungen bleiben gespeichert.")),
    step("close", "implemented", "atomic", "Storno, Vertragsprojektion und Outbox gemeinsam speichern.",
         reads=("policy_versions", "policy_changes"), appends=("policy_versions", "events"),
         projects=("policy_intervals",), rules=("Spätere Änderungen gegebenenfalls zurücknehmen.",
         "Vertragsgrenzen bleiben bei Korrekturen gewahrt."), events=("PolicyCancelled",)),
    step("settle", "implemented", "atomic", "Gutschrift und Kündigungsbestätigung in der Stornotransaktion.",
         reads=("policies", "policy_intervals", "policy_prices", "application_prices", "customer_intervals", "billing", "payments", "dunning"),
         appends=("billing", "documents", "dunning"),
         rules=("Beitrag nach Vertragsende taggenau gutschreiben.", "Versand durch den Lauf document-delivery. Folgen stehen im Vorgangskatalog der Produktversion.")),
))
