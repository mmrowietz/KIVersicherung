from ..types import Process, Step

DEFINITION = Process(
    id="claim-handling",
    title="Schadenbearbeitung",
    description="Von der Schadenmeldung bis zum Bearbeitungsergebnis.",
    steps=(
        Step("intake", "Schaden aufnehmen", "Ereignis und Teilschäden unverändert erfassen und ergänzen.", ("claims", "documents"), ()),
        Step("policy", "Vertrag zuordnen", "Vertragsstand am Schadentag und Versicherungsschutz je Teilschaden feststellen.", ("policies", "claims"), ("intake",)),
        # Kein anderer Schritt hängt von der Auswertung ab, die Bearbeitung funktioniert auch ohne sie.
        Step("analysis", "Angaben auswerten", "Geplant: Angaben automatisch auswerten und Vorschläge für die Sachbearbeitung aufbereiten.", ("claims",), ("policy",)),
        Step("review", "Fall prüfen", "Sachverhalt und erforderliche Prüfungen zur Entscheidung vorlegen.", ("claims", "law-compliance-reporting"), ("policy",)),
        Step("decision", "Entscheidung dokumentieren", "Fachliche Entscheidung und Begründung festhalten.", ("claims", "documents"), ("review",)),
        Step("payment", "Zahlung vorbereiten", "Bei freigegebener Leistung die Abrechnung vorbereiten.", ("billing", "claims"), ("decision",)),
    ),
)
