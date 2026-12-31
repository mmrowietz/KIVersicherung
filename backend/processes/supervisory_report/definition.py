from ..types import Process, Step

DEFINITION = Process(
    id="supervisory-report",
    title="Quartalsbericht",
    description="Kennzahlen eines Quartals zusammenstellen, rechnerisch prüfen und intern freigeben.",
    steps=(
        Step("scope", "Quartal bestimmen", "Beendete Quartale ohne Bericht und den Kenntnisstand festlegen.", ("law-compliance-reporting",), ()),
        Step("data", "Kennzahlen berechnen", "Verträge, Beiträge, Schäden, Zahlungen und Reserven je Sparte zusammenzählen.", ("policies", "billing", "claims"), ("scope",)),
        Step("draft", "Prüfen und Entwurf speichern", "Zahlen gegeneinander und mit dem Vorquartal abgleichen, offene Punkte nennen, Fassung speichern.", ("law-compliance-reporting",), ("data",)),
        Step("review", "Freigeben oder zurückgeben", "Die Geschäftsleitung entscheidet über die neueste Fassung.", ("law-compliance-reporting",), ("draft",)),
        Step("export", "Herunterladen und nachrechnen", "Eine Fassung als CSV ausgeben oder mit ihrem Kenntnisstand erneut berechnen.", ("law-compliance-reporting",), ("draft",)),
    ),
)
