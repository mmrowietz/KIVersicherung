from ..types import Process, Step

DEFINITION = Process(
    id="renewal",
    title="Vertragsverlängerung",
    description="Verlängerung prüfen und den nächsten Vertragszeitraum vorbereiten.",
    steps=(
        Step("review", "Vertragsstand prüfen", "Laufzeit und bisherigen Vertragsstand zusammenstellen.", ("policies",), ()),
        Step("terms", "Konditionen prüfen", "Tarif und künftige Beiträge bestimmen.", ("products", "billing"), ("review",)),
        Step("renew", "Verlängerung erfassen", "Vereinbarten Folgezeitraum dokumentieren.", ("policies",), ("terms",)),
        Step("notify", "Unterlagen vorbereiten", "Mitteilung und Beitragsplan vorbereiten.", ("documents", "billing"), ("renew",)),
    ),
)
