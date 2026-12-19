from ..types import Process, Step

DEFINITION = Process(
    id="cancellation",
    title="Kündigung",
    description="Kündigungswunsch bearbeiten und Abschluss dokumentieren.",
    steps=(
        Step("request", "Kündigung erfassen", "Kündigungswunsch dem Vertrag zuordnen.", ("customers", "policies"), ()),
        Step("review", "Voraussetzungen prüfen", "Fristen und erforderliche fachliche Prüfungen klären.", ("policies", "law-compliance-reporting"), ("request",)),
        Step("close", "Vertragsende erfassen", "Freigegebenes Vertragsende dokumentieren.", ("policies",), ("review",)),
        Step("settle", "Abschluss vorbereiten", "Abrechnung und Bestätigung vorbereiten.", ("billing", "documents"), ("close",)),
    ),
)
