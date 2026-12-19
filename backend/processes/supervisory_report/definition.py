from ..types import Process, Step

DEFINITION = Process(
    id="supervisory-report",
    title="Aufsichtsbericht",
    description="Fachinformationen zusammenstellen und Berichtsentwurf prüfen.",
    steps=(
        Step("scope", "Berichtsumfang festlegen", "Berichtszeitraum und vorgesehene Aufsicht erfassen.", ("law-compliance-reporting",), ()),
        Step("data", "Kennzahlen zusammenstellen", "Benötigte Informationen aus den Fachbereichen zusammenführen.", ("analytics", "policies", "claims", "billing"), ("scope",)),
        Step("draft", "Entwurf erstellen", "Berichtsentwurf mit Quellen und offenen Punkten erstellen.", ("law-compliance-reporting", "documents"), ("data",)),
        Step("review", "Fachlich freigeben", "Entwurf zur fachlichen Prüfung vorlegen.", ("law-compliance-reporting",), ("draft",)),
    ),
)
