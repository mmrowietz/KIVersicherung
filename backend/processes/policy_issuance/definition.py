from ..types import Process, Step

DEFINITION = Process(
    id="policy-issuance",
    title="Versicherungsabschluss",
    description="Vom Bedarf bis zur Police und zum Beitragsplan.",
    steps=(
        Step("customer", "Kundendaten bereitstellen", "Kundendaten zuordnen, bei Zweifeln mit einem Nachweis des Kunden.", ("customers",), ()),
        Step("product", "Tarif auswählen", "Passendes Produkt und gültige Tarifversion bestimmen.", ("products",), ()),
        Step("submit", "Antrag einreichen", "Antrag und Beitrag erfassen.", ("customers", "products", "policies"), ("customer", "product")),
        Step("review", "Antrag prüfen", "Produktregeln und Vertragsgrenzen prüfen und Entscheidung speichern.", ("products", "policies"), ("submit",)),
        Step("policy", "Police erstellen", "Angenommenen Antrag erneut prüfen und Vertrag ohne Mitarbeitende anlegen.", ("policies",), ("review",)),
        Step("billing", "Beitragsplan anlegen", "Fälligkeiten für den Vertrag vorbereiten.", ("billing", "policies"), ("policy",)),
        Step("documents", "Vertragsunterlagen erstellen", "Unterlagen zum abgeschlossenen Vertrag zuordnen.", ("documents", "policies"), ("policy",)),
    ),
)
