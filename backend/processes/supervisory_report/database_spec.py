from ...database.specifications.types import WorkflowSpec, step

SPEC = WorkflowSpec("supervisory-report", "1", (
    step("scope", "planned", "planned", "Zeitraum und Aufsicht erfassen.", appends=("reports",)),
    step("data", "planned", "planned", "Kennzahlen zum Kenntnisstand zusammenstellen.",
         reads=("policy_intervals", "claims", "billing", "application_decisions")),
    step("draft", "partial", "read_only", "Lokaler Beispielbericht wird im Arbeitsspeicher erzeugt.",
         rules=("Rechtsquellenbestand und persistente Berichte sind geplant.",)),
    step("review", "planned", "planned", "Fachliche Freigabe und Berichtsversion speichern.",
         reads=("reports",), appends=("reports", "documents")),
))
