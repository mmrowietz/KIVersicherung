from ..types import Process, Step

DEFINITION = Process(
    id="claim-handling",
    title="Schadenbearbeitung",
    description="Von der Schadenmeldung bis zum Bearbeitungsergebnis.",
    steps=(
        Step("intake", "Schaden aufnehmen", "Meldung und zugehörige Unterlagen erfassen.", ("claims", "documents"), ()),
        Step("policy", "Vertrag zuordnen", "Den betroffenen Vertrag ermitteln und zuordnen.", ("policies", "claims"), ("intake",)),
        Step("review", "Fall prüfen", "Sachverhalt und erforderliche Prüfungen zur Entscheidung vorlegen.", ("claims", "law-compliance-reporting"), ("policy",)),
        Step("decision", "Entscheidung dokumentieren", "Fachliche Entscheidung und Begründung festhalten.", ("claims", "documents"), ("review",)),
        Step("payment", "Zahlung vorbereiten", "Bei freigegebener Leistung die Abrechnung vorbereiten.", ("billing", "claims"), ("decision",)),
    ),
)
