"""Verarbeitungstätigkeiten und Löschfristen.

Jede Tätigkeit gehört zu einem Bereich des Datenbestandskatalogs (``database/specifications/areas.py``) und nennt die
Kategorien des Vorgangskatalogs. Datenbestände und Tabellen folgen daraus. Ein neuer Bereich oder eine neue Kategorie
fällt in ``tests/test_datenschutz_nachweise.py`` auf.
"""
from dataclasses import dataclass

from ..customers.privacy.retention import RULES
from ..it_operations.rules import KEEP_DAYS as BACKUP_DAYS

CONTRACT = f"{RULES.contract_years} Jahre nach dem Ende des Vertrags oder der letzten Buchung"
APPLICATION = f"{RULES.application_years} Jahre nach der Entscheidung"
PERSON = "Kunden und Interessenten"
STAFF = "Mitarbeitende"
OTHERS = "Geschädigte, Hinterbliebene und weitere Beteiligte"
NONE = "Keine"


@dataclass(frozen=True)
class Activity:
    area: str
    purpose: str
    basis: str                      # Art. 6 DSGVO und Fachrecht
    persons: tuple[str, ...]
    recipients: str
    retention: str
    provision: str                  # Vorschrift zur Frist
    categories: tuple[str, ...] = ()  # Kategorien des Vorgangskatalogs
    automatic: bool = True          # Ein Löschlauf oder Ablauf der App setzt die Frist um


def _a(*args, **kwargs):
    return Activity(*args, **kwargs)


ACTIVITIES = (
    _a("customers", "Kunden führen und ihren Zugang zum Portal ermöglichen.", "Art. 6 Abs. 1 Buchst. b DSGVO", (PERSON,), NONE,
       CONTRACT, "§ 257 HGB; § 147 AO", ("customer",)),
    _a("applications", "Angebote rechnen, Anträge prüfen und Verträge abschließen.", "Art. 6 Abs. 1 Buchst. b DSGVO; §§ 7, 19 VVG", (PERSON,), NONE,
       APPLICATION + f", Berechnungen ohne Vertrag {RULES.calculation_days} Tage", "§ 195 BGB; Art. 5 Abs. 1 Buchst. e DSGVO", ("application",)),
    _a("policies", "Verträge und Beiträge führen.", "Art. 6 Abs. 1 Buchst. b DSGVO", (PERSON,), NONE, CONTRACT, "§ 257 HGB; § 147 AO"),
    _a("policy_changes", "Verträge ändern, übertragen, kündigen und nach einem Todesfall weiterführen.", "Art. 6 Abs. 1 Buchst. b und c DSGVO; VVG",
       (PERSON, OTHERS), NONE, CONTRACT, "§ 257 HGB; § 147 AO", ("change", "termination")),
    _a("billing", "Beiträge einziehen, auszahlen und Sanktionslisten prüfen.", "Art. 6 Abs. 1 Buchst. b und c DSGVO; AWG", (PERSON, OTHERS),
       "Bank, Behörden bei Sanktionstreffern", CONTRACT, "§ 257 HGB; § 147 AO", ("billing",)),
    _a("dunning", "Offene Beiträge mahnen.", "Art. 6 Abs. 1 Buchst. b DSGVO; §§ 37, 38 VVG", (PERSON,), NONE, CONTRACT, "§ 257 HGB; § 147 AO"),
    _a("claims", "Schäden prüfen und bezahlen.", "Art. 6 Abs. 1 Buchst. b und f DSGVO", (PERSON, OTHERS), "Geschädigte, Zahlungsempfänger, Gerichte",
       CONTRACT + ", Auffälligkeiten 180 Tage", "§ 257 HGB; § 147 AO; Art. 5 Abs. 1 Buchst. e DSGVO", ("claim",)),
    _a("reasons", "Entscheidungen begründen.", "Art. 6 Abs. 1 Buchst. b und c DSGVO; Art. 22 Abs. 3 DSGVO", (PERSON, STAFF), NONE, CONTRACT, "§ 257 HGB"),
    _a("disputes", "Einsprüche, Beschwerden, Klagen und Forderungen bearbeiten.", "Art. 6 Abs. 1 Buchst. c und f DSGVO", (PERSON, OTHERS),
       "Ombudsstelle, Aufsicht, Gerichte", CONTRACT, "§ 257 HGB; §§ 195, 199 BGB"),
    _a("documents", "Schreiben erstellen und zustellen.", "Art. 6 Abs. 1 Buchst. b und c DSGVO", (PERSON,), "Versanddienstleister", CONTRACT, "§ 257 HGB"),
    _a("mailbox", "Nachrichten und Dateien bearbeiten.", "Art. 6 Abs. 1 Buchst. b und f DSGVO", (PERSON, OTHERS), NONE,
       APPLICATION + " oder mit dem Vertrag", "§ 257 HGB; § 195 BGB"),
    _a("privacy", "Rechte der betroffenen Personen erfüllen.", "Art. 6 Abs. 1 Buchst. c DSGVO; Art. 12 bis 21 DSGVO", (PERSON,), NONE,
       CONTRACT + " als Nachweis", "Art. 5 Abs. 2 DSGVO; § 195 BGB", automatic=False),
    _a("operations", "Abläufe ausführen und nachweisen.", "Art. 6 Abs. 1 Buchst. b und c DSGVO", (PERSON, STAFF), NONE,
       CONTRACT, "§ 257 HGB", ("operation",)),
    _a("oversight", "Automatische Abläufe beaufsichtigen und Fristen überwachen.", "Art. 6 Abs. 1 Buchst. c DSGVO; §§ 23, 29 VAG", (PERSON, STAFF), NONE,
       CONTRACT, "§ 257 HGB", automatic=False),
    _a("accounts", "Zugänge vergeben, Anmeldungen schützen und Personal zuordnen.", "Art. 6 Abs. 1 Buchst. b, c und f DSGVO; § 26 BDSG", (PERSON, STAFF), NONE,
       f"Anmeldungen {RULES.security_days} Tage, Protokoll der Rechte mit dem Konto", "Art. 32 DSGVO; § 26 BDSG", ("account",)),
    _a("compliance", "Gesetzliche Pflichten der Aufsicht erfüllen, IT betreiben und Vorfälle melden.", "Art. 6 Abs. 1 Buchst. c DSGVO; VAG; DORA",
       (PERSON, STAFF), "BaFin, Datenschutzaufsicht", f"{RULES.contract_years} Jahre, Sicherungen {BACKUP_DAYS} Tage", "§ 257 HGB; Art. 12 DORA",
       ("compliance",), automatic=False),
    _a("ai", "Sprachmodelle nutzen und ihre Nutzung nachweisen.", "Art. 6 Abs. 1 Buchst. b und f DSGVO; KI-Verordnung", (PERSON, STAFF),
       "Eigener Modellserver. Externe Anbieter in den USA nur nach Freigabe des Weges", CONTRACT, "§ 257 HGB; Art. 12 KI-Verordnung", automatic=False),
    _a("experiments", "Elemente der Kundensicht unter Pseudonym vergleichen.", "Art. 6 Abs. 1 Buchst. f DSGVO", (PERSON,), NONE,
       "Einzeldaten nach der Frist je Experiment, sofort nach Widerspruch", "Art. 5 Abs. 1 Buchst. e DSGVO; Art. 21 DSGVO", ("experiment",)),
)

# Ohne Personenbezug, mit Begründung
WITHOUT_PERSON = {"market": "Quellen und Tarife anderer Versicherer.", "development": "Erzeugte Schäden und künstliche Tarife.", "products": "Produktversionen im Programmcode."}
WITHOUT_PERSON_CATEGORIES = {"market", "development"}
