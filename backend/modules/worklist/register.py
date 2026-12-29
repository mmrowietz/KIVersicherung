"""Arten von Fällen im Arbeitskorb, die Aufgaben, die sie abdecken, und die begründeten Ausnahmen."""
from dataclasses import dataclass

VERSION = "arbeitskorb-demo-v1"
REMINDER_DAYS = 3  # Werktage vor Fristablauf
LAW, OWN = "law", "own"


@dataclass(frozen=True)
class Kind:
    label: str
    tasks: tuple[str, ...]  # Aufgaben aus processes/staff_tasks.py
    page: str
    role: str = "internal"


KINDS = {
    "identity": Kind("Identität klären", ("identity-clarification",), "#/applications"),
    "withdrawal": Kind("Widerruf zuordnen", ("cancellation-entry",), "#/applications"),
    "claim": Kind("Schaden prüfen und entscheiden", ("claim-review", "claim-decision"), "#/claims"),
    "claim-advance": Kind("Abschlag beantworten", ("claim-advance",), "#/claims"),
    "claim-payment": Kind("Schadenzahlung freigeben", ("claim-payment",), "#/claims"),
    "defence": Kind("Klage gegen einen Kunden", ("claim-defence",), "#/claims"),
    "dispute": Kind("Einspruch oder Beschwerde", ("dispute-handling",), "#/disputes"),
    "proceeding": Kind("Frist in einem Verfahren", ("proceedings",), "#/disputes"),
    "recovery": Kind("Eigene Forderung", ("recoveries",), "#/recoveries"),
    "mailbox": Kind("Anliegen beantworten", ("mailbox",), "#/mailbox"),
    "termination": Kind("Kündigung prüfen", ("default-termination", "discretionary-termination"), "#/policies"),
    "adjustment": Kind("Beitragsanpassung beschließen", ("premium-adjustment",), "#/premium-adjustments", "management"),
    "delivery": Kind("Zustellung klären", ("delivery-exceptions",), "#/deliveries"),
    "event-review": Kind("Unklares Vertragsereignis", ("event-reviews",), "#/event-reviews"),
    "reason": Kind("Begründung freigeben", ("reason-catalog",), "#/decision-reasons", "legal"),
    "legal-release": Kind("Rechtstext freigeben", ("legal-review",), "#/legal", "legal"),
    "experiment": Kind("Experiment freigeben", ("experiments",), "#/experiments"),
    "market-source": Kind("Fremde Quelle prüfen", ("market-catalog",), "#/market", "legal"),
    "oversight": Kind("Automatischen Ablauf beaufsichtigen", ("automation-oversight",), "#/oversight"),
}

# Aufgaben ohne eigene Fälle: Eine Person beginnt sie selbst auf Verlangen, es wartet nichts.
EXEMPT = {
    "birth-date-correction": "Beginnt mit dem Verlangen eines Kunden, das eine Person sofort erfasst. Ein offener Fall entsteht nicht.",
    "customer-merge": "Entsteht aus einer Person, die zwei Datensätze vergleicht. Verdachtsfälle zeigt die Kundenverwaltung.",
    "disclosure": "Wird auf Verlangen sofort erstellt, ein offener Fall wird nicht gespeichert.",
    "erasure": "Löschläufe plant ein Admin in der Kontenverwaltung, sie gehören nicht zur internen Steuerung.",
    "processing-restriction": "Wird auf Verlangen sofort gesetzt oder aufgehoben.",
    "erasure-hold": "Wird von einer Person aus eigenem Anlass gesetzt.",
    "holder-change": "Wird auf Verlangen beider Kunden erfasst und sofort geprüft, ein offener Fall wird nicht gespeichert.",
    "death": "Die Meldung erfasst eine Person, ihre Folgen laufen sofort. Offene Nachfragen erscheinen als Anliegen im Postfach.",
    "payment-entry": "Buchungen folgen einem Zahlungseingang, für den es noch keine Schnittstelle gibt (Schritt 51).",
    "credit-payout": "Wird von einer Person ausgelöst. Guthaben ohne Auftrag sind noch nicht erhoben (Schritt 50).",
    "dunning-hold": "Wird von einer Person aus eigenem Anlass gesetzt.",
    "claim-repayment": "Buchung eines Geldeingangs, für den es noch keine Schnittstelle gibt (Schritt 51).",
    "staff-accounts": "Kontenverwaltung durch die Rolle admin, getrennt vom Fachbetrieb.",
    "product-development": "Erprobung an erzeugten Daten, ohne wartende Kunden.",
    "supervisory-report": "Noch nicht umgesetzt (Entscheidung E11).",
}
