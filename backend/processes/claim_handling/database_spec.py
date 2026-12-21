from ...database.specifications.types import WorkflowSpec, step

SPEC = WorkflowSpec("claim-handling", "1", (
    step("intake", "planned", "planned", "Schaden und Unterlagen erfassen.",
         appends=("claims", "documents")),
    step("policy", "planned", "planned", "Vertrag zum Schadenzeitpunkt bestimmen.",
         reads=("policies", "policy_intervals"), revises=("claims",)),
    step("review", "planned", "planned", "Sachverhalt und Compliance prüfen.",
         reads=("claims", "legal_sources"), appends=("claims",)),
    step("decision", "planned", "planned", "Entscheidung und Nachweise historisieren.",
         reads=("claims",), appends=("claims", "documents")),
    step("payment", "planned", "planned", "Nur freigegebene Leistungen abrechnen.",
         reads=("claims",), appends=("billing",)),
))
