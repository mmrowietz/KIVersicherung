from ..types import Process, Step

DEFINITION = Process(
    id="policy-issuance",
    title="Versicherungsabschluss",
    description="Vom Bedarf bis zur Police und zum Beitragsplan.",
    steps=(
        Step("customer", "Kundendaten bereitstellen", "Kundendaten für den Abschluss zusammenstellen.", ("customers",), ()),
        Step("product", "Tarif auswählen", "Passendes Produkt und gültige Tarifversion bestimmen.", ("products",), ()),
        Step("offer", "Angebot erstellen", "Konditionen zusammenführen und Angebot erstellen.", ("offers", "customers", "products"), ("customer", "product")),
        Step("review", "Prüfbedarf klären", "Erforderliche fachliche Prüfungen und Freigaben klären.", ("law-compliance-reporting",), ("offer",)),
        Step("policy", "Police erstellen", "Nach Annahme und erforderlicher Freigabe den Vertrag anlegen.", ("offers", "policies"), ("review",)),
        Step("billing", "Beitragsplan anlegen", "Fälligkeiten für den Vertrag vorbereiten.", ("billing", "policies"), ("policy",)),
        Step("documents", "Vertragsunterlagen erstellen", "Unterlagen zum abgeschlossenen Vertrag zuordnen.", ("documents", "policies"), ("policy",)),
    ),
)
