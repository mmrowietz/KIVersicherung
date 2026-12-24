from ...database.specifications.types import WorkflowSpec, step

SPEC = WorkflowSpec("renewal", "1", (
    step("review", "planned", "planned", "Vertragslaufzeit prüfen.", reads=("policy_intervals", "policies")),
    step("terms", "planned", "planned", "Künftige Produktkonditionen und Beiträge bestimmen.",
         reads=("products", "policy_versions"), appends=("policy_prices",)),
    step("renew", "planned", "planned", "Vereinbarten Folgezeitraum historisieren.",
         reads=("policy_intervals",), appends=("policy_versions", "events"), projects=("policy_intervals",)),
    step("notify", "planned", "planned", "Mitteilung und Beitragsplan vorbereiten.",
         reads=("policy_versions",), appends=("documents", "billing")),
))
