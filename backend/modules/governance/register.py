"""Schlüsselfunktionen, Arten von Beschlüssen und unvereinbare Rollen, siehe docs/betrieb/schluesselfunktionen.md."""
from dataclasses import dataclass

VERSION = "leitung-demo-v1"
APPROVALS = 2  # § 23 VAG in der Auslegung der BaFin: Zwei Personen, die das Unternehmen leiten, wirken mit
MAX_TITLE, MAX_CONTENT = 160, 4000
MISSING = "[bitte ergänzen]"  # Lücke in einem Entwurf
BAFIN, PRIVACY = "BaFin", "Datenschutzaufsicht"


@dataclass(frozen=True)
class Function:
    title: str
    task: str
    provisions: str
    notice: str          # Vorschrift der Anzeige
    authority: str = BAFIN


FUNCTIONS = {
    "risk": Function("Risikocontrolling", "Überwacht Risiken und berichtet der Leitung.", "§§ 24, 26 VAG", "§ 47 Nr. 1 und 2 VAG"),
    "compliance": Function("Compliance", "Berät die Leitung zu Gesetzen und überwacht deren Einhaltung.", "§§ 24, 29 VAG", "§ 47 Nr. 1 und 2 VAG"),
    "actuarial": Function("Versicherungsmathematik", "Überwacht Rückstellungen und nimmt Stellung zu Tarifen.", "§§ 24, 31 VAG", "§ 47 Nr. 1 und 2 VAG"),
    "audit": Function("Interne Revision", "Prüft die gesamte Organisation unabhängig vom Tagesgeschäft.", "§§ 24, 30 VAG", "§ 47 Nr. 1 und 2 VAG"),
    "data_protection": Function("Datenschutz", "Berät und überwacht den Datenschutz, ohne Weisungen zu erhalten.", "Art. 37 bis 39 DSGVO; § 38 BDSG",
                                "Art. 37 Abs. 7 DSGVO", PRIVACY),
}

APPOINTMENT, DISMISSAL = "appointment", "dismissal"
STAFFING = (APPOINTMENT, DISMISSAL)
KINDS = {  # Art des Beschlusses: Bezeichnung und Vorschrift
    APPOINTMENT: ("Schlüsselfunktion besetzen", "§§ 23, 24 VAG"),
    DISMISSAL: ("Schlüsselfunktion abberufen", "§§ 23, 24 VAG; Art. 38 Abs. 3 DSGVO"),
    "guideline": ("Leitlinie oder Strategie", "§§ 23, 26 VAG"),
    "outsourcing": ("Aufgaben ausgliedern", "§ 32 VAG"),
    "emergency": ("Notfallplan", "Art. 5, 11 DORA"),
    "privacy": ("Datenschutz-Nachweis bestätigen", "Art. 24, 30, 35 DSGVO"),
    "product": ("Produkt oder Tarif freigeben", "§§ 23, 31 VAG"),
    "large_loss": ("Großschaden zustimmen", "§ 23 VAG"),
    "audit_measure": ("Maßnahme nach einer Feststellung der Revision", "§ 30 Abs. 2 VAG"),
    "other": ("Andere wesentliche Entscheidung", "§ 23 VAG"),
}
# Wesentliche Entscheidungen mit eigenem Ablauf
ELSEWHERE = (("Beitragsanpassung", "#/premium-adjustments"), ("Quartalsbericht", "#/reports"), ("Automatische Abläufe", "#/oversight"), ("Datenschutz-Nachweise", "#/data-protection"), ("Produktfreigabe", "#/product-approval"), ("Großschäden", "#/injuries"))
OWN_FLOW = ("privacy", "product", "large_loss")  # Beschlüsse, die nur ihr eigener Ablauf vorlegt
_CONFLICTING = {"admin": "Kontenverwaltung", "management": "Geschäftsleitung", "technical": "Technik"}


def conflicts(function, roles):
    """Gründe, aus denen ein Konto mit diesen Rollen die Funktion nicht ausüben darf."""
    roles = set(roles)
    if function == "audit":
        return [] if roles == {"audit"} else ["Die Revision braucht ein Konto, das nur die Rolle audit hat (§ 30 Abs. 2 VAG)."]
    if "audit" in roles:
        return ["Ein Konto mit der Rolle audit ist der Revision vorbehalten (§ 30 Abs. 2 VAG)."]
    if "internal" not in roles:
        return ["Das Konto braucht Zugang zur internen Steuerung."]
    if function == "data_protection" and (found := [label for role, label in _CONFLICTING.items() if role in roles]):
        return [f"Datenschutz verträgt sich nicht mit diesen Aufgaben: {', '.join(found)} (Art. 38 Abs. 6 DSGVO)."]
    return []
