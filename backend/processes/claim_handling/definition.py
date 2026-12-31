from ..types import Process, Step

DEFINITION = Process(
    id="claim-handling",
    title="Schadenbearbeitung",
    description="Von der Schadenmeldung bis zum Bearbeitungsergebnis.",
    steps=(
        Step("intake", "Schaden aufnehmen", "Ereignis und Teilschäden unverändert erfassen, ergänzen und Reserven bilden.", ("claims", "documents"), ()),
        Step("policy", "Vertrag zuordnen", "Vertragsstand am Schadentag und Versicherungsschutz je Teilschaden feststellen.", ("policies", "claims"), ("intake",)),
        Step("dialogue", "Angaben im Dialog klären", "Fragen zu den Deckungsmerkmalen beantworten. Eindeutige Fälle ordnet eine Regel den Leistungen zu.", ("claims", "documents"), ("policy",)),
        Step("coverage", "Leistung bestätigen", "Bei unklarer Zuordnung alle deckenden Leistungen und die führende mit Begründung festlegen.", ("claims", "documents"), ("review",)),
        # Kein anderer Schritt hängt von der Auswertung ab, die Bearbeitung funktioniert auch ohne sie.
        Step("analysis", "Angaben auswerten", "Bei erfundenen Schäden Merkmale und Deckung mit KI vorschlagen lassen und jeden Vorschlag prüfen. Freiwillig.", ("claims",), ("policy",)),
        Step("review", "Fall prüfen", "Prüfung übernehmen und den Sachverhalt je Teilschaden klären.", ("claims",), ("policy",)),
        Step("decision", "Entscheidung dokumentieren", "Je Teilschaden Leistung, Teilleistung, Ablehnung oder Schließen begründen.", ("claims", "documents"), ("review",)),
        Step("advance", "Abschlag klären", "Verlangt der Kunde nach einem Monat einen Abschlag, den voraussichtlichen Mindestbetrag gewähren oder mit Grund ablehnen.", ("claims", "documents"), ("review",)),
        Step("payment", "Zahlung freigeben", "Entschiedene Leistungen vorschlagen und durch eine zweite Person freigeben.", ("claims", "documents"), ("decision",)),
        Step("defence", "Klage gegen den Kunden abwehren", "Klage der geschädigten Person aufnehmen, den Kunden verteidigen und das Ergebnis als Entscheidung umsetzen.", ("claims", "documents"), ("policy",)),
    ),
)
