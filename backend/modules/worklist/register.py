"""Arten von Fällen im Arbeitskorb, die Aufgaben, die sie abdecken, und die begründeten Ausnahmen."""
from dataclasses import dataclass

VERSION = "arbeitskorb-demo-v11"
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
    "death-report": Kind("Sterbemeldung prüfen", ("death",), "#/death-reports"),
    "transfer": Kind("Vertragsübertragung entscheiden", ("holder-change",), "#/transfers"),
    "recovery": Kind("Eigene Forderung", ("recoveries",), "#/recoveries"),
    "mailbox": Kind("Anliegen beantworten", ("mailbox",), "#/mailbox"),
    "bank-entry": Kind("Umsatz zuordnen", ("payment-entry", "claim-repayment"), "#/bank"),
    "bank-deviation": Kind("Abweichung zwischen Bank und Buchung", ("bank-deviations",), "#/bank"),
    "credit": Kind("Guthaben ohne Konto", ("credit-payout",), "#/policies"),
    "sanctions-hit": Kind("Möglichen Sanktionstreffer klären", ("sanctions-hits",), "#/bank", "legal"),
    "termination": Kind("Kündigung prüfen", ("default-termination", "discretionary-termination"), "#/policies"),
    "adjustment": Kind("Beitragsanpassung beschließen", ("premium-adjustment",), "#/premium-adjustments", "management"),
    "report": Kind("Quartalsbericht freigeben", ("supervisory-report",), "#/reports", "management"),
    "resolution": Kind("Beschluss fassen", ("board-resolutions",), "#/governance", "management"),
    "key-function": Kind("Schlüsselfunktion klären oder anzeigen", ("key-functions",), "#/governance"),
    "incident": Kind("Vorfall bearbeiten", ("incidents",), "#/incidents"),
    "it-operations": Kind("IT-Betrieb klären", ("service-providers",), "#/it-operations"),
    "data-protection": Kind("Datenschutz-Nachweise klären", ("privacy-records",), "#/data-protection"),
    "product-approval": Kind("Produkt prüfen oder freigeben", ("product-approval",), "#/product-approval"),
    "disclosure-case": Kind("Falsche Angaben oder Gefahrerhöhung", ("duty-of-disclosure",), "#/disclosure-cases"),
    "annuity": Kind("Rente freigeben oder prüfen", ("annuities",), "#/injuries"),
    "expert": Kind("Gutachten nachfragen", ("experts",), "#/injuries"),
    "recourse": Kind("Rückgriff bei einem Dritten prüfen", ("recourse",), "#/recourse", "legal"),
    "claim-hint": Kind("Auffälligkeit klären", ("claim-review",), "#/claims"),
    "hint-quality": Kind("Über eine unbrauchbare Tatsache entscheiden", ("claim-hint-control",), "#/recourse", "management"),
    "health-file": Kind("Gesundheitsakte ohne Zuständige", ("health-records",), "#/injuries", "management"),
    "delivery": Kind("Zustellung klären", ("delivery-exceptions",), "#/deliveries"),
    "event-review": Kind("Unklares Vertragsereignis", ("event-reviews",), "#/event-reviews"),
    "reason": Kind("Begründung freigeben", ("reason-catalog",), "#/decision-reasons", "legal"),
    "legal-release": Kind("Rechtstext freigeben", ("legal-review",), "#/legal", "legal"),
    "experiment": Kind("Experiment freigeben", ("experiments",), "#/experiments"),
    "market-source": Kind("Fremde Quelle prüfen", ("market-catalog",), "#/market", "legal"),
    "erasure": Kind("Abgebrochenen Löschlauf prüfen", ("erasure",), "/verwaltung#/erasure", "admin"),
    "oversight": Kind("Automatischen Ablauf beaufsichtigen", ("automation-oversight",), "#/oversight"),
}

# Aufgaben ohne eigene Fälle: Eine Person beginnt sie selbst auf Verlangen, es wartet nichts.
EXEMPT = {
    "birth-date-correction": "Den Normalfall erledigt eine Regel im Portal. Was sie nicht zusagt, kommt als Anliegen ins Postfach.",
    "customer-merge": "Den Normalfall erledigt der Kunde im Portal mit einem Code. Übrige Verdachtsfälle zeigt die Kundenverwaltung.",
    "disclosure": "Das Portal erteilt sie sofort. Texte, die eine Person durchsieht, kommen als Anliegen ins Postfach.",
    "processing-restriction": "Das Portal setzt sie sofort. Fälle für eine Person kommen als Anliegen ins Postfach.",
    "erasure-hold": "Wird von einer Person aus eigenem Anlass gesetzt.",
    "dunning-hold": "Wird von einer Person aus eigenem Anlass gesetzt.",
    "ai-access": "Einstellung aus eigenem Anlass, es wartet kein Fall.",
    "ai-model-release": "Freigabe aus eigenem Anlass. Bis dahin arbeitet das Modell nicht, es wartet kein Kunde.",
    "cross-test": "Start aus eigenem Anlass. Erzeugte Testfälle haben keine Frist, ungeprüfte zählen mit (E65).",
    "ai-paths": "Wird bei Bedarf geprüft. Ein abgelaufener Weg sperrt sich selbst.",
    "staff-accounts": "Kontenverwaltung durch die Rolle admin, getrennt vom Fachbetrieb.",
    "product-development": "Erprobung an erzeugten Daten, ohne wartende Kunden.",
}
