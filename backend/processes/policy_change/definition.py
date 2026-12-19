from ..types import Process, Step

DEFINITION = Process(
    id="policy-change",
    title="Vertragsänderung",
    description="Änderungswunsch prüfen und Vertragsstand fortschreiben.",
    steps=(
        Step("request", "Änderung erfassen", "Änderungswunsch und betroffene Police erfassen.", ("policies", "customers"), ()),
        Step("terms", "Auswirkungen prüfen", "Tarif und Beitragsauswirkungen ermitteln.", ("products", "billing"), ("request",)),
        Step("update", "Vertragsstand ändern", "Freigegebene Änderung als neuen Vertragsstand erfassen.", ("policies", "law-compliance-reporting"), ("terms",)),
        Step("notify", "Unterlagen bereitstellen", "Änderungsunterlagen und Beitragsplan aktualisieren.", ("documents", "billing"), ("update",)),
    ),
)
