from ..types import Process, Step

DEFINITION = Process(
    id="renewal",
    title="Vertragsverlängerung",
    description="Befristete Verträge verlängern, sofern niemand rechtzeitig kündigt.",
    steps=(
        Step("propose", "Gründe dagegen vorlegen", "Ab 130 Tagen vor dem Ende Gründe gegen die Verlängerung suchen und einer Person vorlegen.", ("products", "policies", "customers"), ()),
        Step("review", "Vertragsende prüfen", "Fällige Vertragsenden ohne Kündigung bestimmen.", ("policies", "billing"), ("propose",)),
        Step("terms", "Konditionen prüfen", "Annahmeregeln, Vertragsgrenze und Beitrag für den neuen Zeitraum prüfen.", ("products", "policies", "customers"), ("review",)),
        Step("renew", "Verlängerung erfassen", "Neuen Zeitraum erfassen, auch wenn eine Regel dagegen spricht.", ("policies",), ("terms",)),
        Step("notify", "Unterlagen vorbereiten", "Mitteilung und Rechnung erstellen.", ("documents", "billing"), ("renew",)),
    ),
)
