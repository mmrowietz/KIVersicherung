from ...database.specifications.types import WorkflowSpec, step

SPEC = WorkflowSpec("cancellation", "1", (
    step("request", "implemented", "read_only", "Policenstand für Storno bestimmen.",
         reads=("policies", "policy_versions", "policy_intervals", "products")),
    step("review", "implemented", "atomic", "Prüfung und Erfassung gehören zur Stornotransaktion.",
         reads=("products", "policy_intervals", "assignments"), appends=("termination_requests",),
         rules=("Nur zulässige Produktgründe und Fristen akzeptieren.",
                "Abgelehnte Fristprüfungen bleiben gespeichert.")),
    step("close", "implemented", "atomic", "Storno, Vertragsprojektion und Outbox gemeinsam speichern.",
         reads=("policy_versions", "policy_changes"), appends=("policy_versions", "events"),
         projects=("policy_intervals",), rules=("Spätere Änderungen gegebenenfalls zurücknehmen.",
         "Vertragsgrenzen bleiben bei Korrekturen gewahrt."), events=("PolicyCancelled",)),
    step("settle", "planned", "planned", "Abrechnung und Schreiben sind noch offen.",
         reads=("policies", "termination_requests"), appends=("billing", "documents")),
))
