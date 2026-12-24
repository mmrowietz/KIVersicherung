from ...database.specifications.types import WorkflowSpec, step

SPEC = WorkflowSpec("policy-change", "1", (
    step("request", "implemented", "read_only", "Betroffene Police und ihren Stand ermitteln.",
         reads=("policies", "policy_intervals", "customers")),
    step("terms", "implemented", "atomic", "Produktregel und Preisentscheidung in Änderungstransaktion.",
         reads=("products", "policy_versions", "application_prices"), appends=("policy_prices",),
         rules=("Neuberechnung nur bei Entscheidung der gebundenen Produktversion.",)),
    step("update", "implemented", "atomic", "Änderung, Journal, Projektion und Outbox gemeinsam speichern.",
         reads=("policy_intervals",), appends=("policy_changes", "policy_versions", "events"),
         projects=("policy_intervals",), rules=("Frühere technische Sichten erhalten.",
         "Spätere geplante Änderungen bei Rückdatierung fortschreiben."), events=("PolicyChanged", "PolicyChangeRevised")),
    step("notify", "implemented", "atomic", "Nachtrag und Nachbelastung oder Gutschrift in der Änderungstransaktion.",
         reads=("policy_versions", "policy_intervals", "policy_prices", "application_prices", "customer_intervals", "billing", "payments", "dunning"),
         appends=("documents", "billing", "dunning"),
         rules=("Taggenauer Ausgleich gegen den bisher berechneten Beitrag.", "Versand durch den Lauf document-delivery.")),
))
