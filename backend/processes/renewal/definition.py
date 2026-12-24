from ..types import Process, Step

DEFINITION = Process(
    id="renewal",
    title="Vertragsverlängerung",
    description="Befristete Verträge vor ihrem Ende verlängern oder auslaufen lassen.",
    steps=(
        Step("review", "Vertragsende prüfen", "Fällige Vertragsenden ohne Kündigung bestimmen.", ("policies", "billing"), ()),
        Step("terms", "Konditionen prüfen", "Annahmeregeln, Vertragsgrenze und Beitrag für den neuen Zeitraum prüfen.", ("products", "policies", "customers"), ("review",)),
        Step("renew", "Entscheidung erfassen", "Neuen Zeitraum erfassen oder das Auslaufen festhalten.", ("policies",), ("terms",)),
        Step("notify", "Unterlagen vorbereiten", "Mitteilung und Rechnung erstellen.", ("documents", "billing"), ("renew",)),
    ),
)
