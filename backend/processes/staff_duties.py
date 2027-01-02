"""Rechtlicher Zwang je Aufgabe: Schreibt ein Gesetz vor, dass eine Person mitwirkt?

Die Einordnung ist vorläufig. ``none`` heißt nur, dass in den genannten Texten kein Zwang steht. Ist die Lage nicht geprüft oder fehlt
der Text im Bestand, gilt ``open``. Eigene Festlegungen wie das Vier-Augen-Prinzip der App sind kein gesetzlicher Zwang.
"""
from dataclasses import dataclass

DUTIES = {"required": ("Ja", "Das genannte Gesetz verlangt nach dieser Einschätzung, dass eine Person mitwirkt."),
          "cases": ("In bestimmten Fällen", "Nur für die genannten Fälle verlangt das Gesetz eine Person. Den Rest darf eine Regel erledigen."),
          "none": ("Keiner erkannt", "In den genannten Vorschriften steht keine Pflicht, eine Person zu beteiligen."),
          "open": ("Ungeklärt", "Nicht geprüft, juristisch offen oder nicht im Bestand der Rechtsdatenbank.")}


@dataclass(frozen=True)
class Duty:
    kind: str
    text: str
    provisions: str = ""

    def __post_init__(self):
        if self.kind not in DUTIES or not self.text or self.kind != "open" and not self.provisions:
            raise ValueError("Ein rechtlicher Zwang braucht Einordnung, Begründung und Vorschrift.")


_REFUSAL = "Lehnt eine Regel ab, hat der Kunde Anspruch auf das Eingreifen einer Person."
BY_TASK = {
    "application-entry": Duty("none", "Beratung und Widerruf verlangen eine Form und Dokumentation, aber keine Bearbeitung durch eine Person.", "§§ 6, 8 VVG"),
    "identity-clarification": Duty("cases", _REFUSAL + " Die Klärung einer Identität selbst verlangt keine Person.", "Art. 22 Abs. 3 DSGVO"),
    "customer-data-entry": Duty("none", "Verlangt ist die unverzügliche Berichtigung, nicht wer sie ausführt.", "Art. 16 DSGVO"),
    "birth-date-correction": Duty("cases", "Die Berichtigung selbst verlangt keine Person, sie läuft im Portal nach Regel. Entsteht dabei eine nachteilige Entscheidung zum Vertrag, gilt der Anspruch auf eine Person.", "Art. 16, 22 DSGVO"),
    "customer-merge": Duty("none", "Verlangt sind richtige Daten und angemessener Schutz.", "Art. 5, 32 DSGVO"),
    "disclosure": Duty("none", "Verlangt ist die fristgerechte Auskunft ohne Nachteil für andere Personen. Die Durchsicht ist ein Mittel dafür, keine eigene Pflicht.", "Art. 12, 15 DSGVO"),
    "erasure": Duty("none", "Die Freigabe durch einen Admin ist eine eigene Festlegung.", "Art. 17 DSGVO; § 35 BDSG"),
    "processing-restriction": Duty("none", "Verlangt ist die Unterrichtung vor der Aufhebung, nicht die Bearbeitung durch eine Person.", "Art. 18 DSGVO"),
    "erasure-hold": Duty("none", "Die Ausnahme für Rechtsansprüche nennt keine Person.", "Art. 17 DSGVO"),
    "dispute-entry": Duty("none", "Eine Person ist erst bei der Prüfung nötig, nicht beim Eingang.", "Art. 12, 22 DSGVO"),
    "dispute-handling": Duty("cases", "Ficht der Kunde eine automatische Entscheidung an, muss auf Verlangen eine Person eingreifen. Bei Entscheidungen, die schon eine Person getroffen hat, ist die Bearbeitung durch "
                             "eine unbeteiligte Person eine eigene Festlegung.", "Art. 22 Abs. 3 DSGVO"),
    "proceedings": Duty("open", "Ob ein Anwalt auftreten muss, regeln die §§ 78 und 79 der Zivilprozessordnung. Beide fehlen im Bestand. Die Bestätigung jeder Frist durch zwei Personen ist eine eigene Festlegung."),
    "mailbox": Duty("cases", "Antworten verlangen keine Person. Bittet ein Kunde um die Prüfung einer automatischen Entscheidung, muss eine Person eingreifen.", "Art. 22 Abs. 3 DSGVO"),
    "contract-change-entry": Duty("none", "Die Pflicht zur Beratung während der Laufzeit nennt keine Person.", "§ 6 VVG"),
    "holder-change": Duty("cases", "Nötig ist die Zustimmung der Beteiligten. " + _REFUSAL, "§§ 311, 415 BGB; Art. 22 Abs. 3 DSGVO"),
    "death": Duty("open", "Nicht geprüft ist, welcher Nachweis der Erben genügt und wer ihn beurteilen muss. Das Erbrecht fehlt im Bestand."),
    "premium-adjustment": Duty("required", "Nach der Auslegung der BaFin müssen an jeder wesentlichen Entscheidung zwei Personen mitwirken, die das Unternehmen leiten. Eine Anpassung des Bestands zählt nach dieser Einschätzung dazu (Gutachten B7).", "§ 23 VAG"),
    "payment-entry": Duty("none", "Verlangt sind Kontrollen, keine Buchung von Hand.", "§ 29 VAG"),
    "bank-deviations": Duty("required", "Verlangt ist ein wirksames Kontrollsystem. Die verantwortliche Person muss Abweichungen sehen und eingreifen können (Gutachten G2 und B12).", "§§ 23, 29 VAG"),
    "credit-payout": Duty("none", "Verlangt sind Kontrollen, keine Auszahlung von Hand.", "§ 39 VVG; § 29 VAG"),
    "recoveries": Duty("open", "Den Mahnantrag darf auch eine Maschine bearbeiten. Ungeklärt sind die Vertretung vor Gericht (§§ 78 und 79 der Zivilprozessordnung, nicht im Bestand) und ob der Entschluss zur Klage unter "
                       "Art. 22 DSGVO fällt. Die Freigabe durch eine zweite Person ist eine eigene Festlegung.", "§ 689 ZPO; Art. 22 DSGVO"),
    "dunning-hold": Duty("none", "Eine Sperre begünstigt den Kunden, eine Person ist nicht vorgeschrieben.", "§ 38 VVG"),
    "cancellation-entry": Duty("none", "Die Kündigung des Kunden wirkt mit dem Zugang, ohne Mitwirkung des Versicherers.", "§ 11 VVG; § 130 BGB"),
    "default-termination": Duty("open", "Ob eine Regel allein kündigen darf, hängt davon ab, ob das für die Erfüllung des Vertrags erforderlich ist. Auch dann kann der Kunde eine Person verlangen.", "§ 38 VVG; Art. 22 DSGVO"),
    "discretionary-termination": Duty("required", "Die Kündigung wirkt rechtlich gegen den Kunden. Keine der drei Ausnahmen passt nach dieser Einschätzung: Sie ist für den Vertrag nicht erforderlich, nicht gesetzlich als "
                                      "automatische Entscheidung zugelassen und nicht ausdrücklich eingewilligt.", "Art. 22 Abs. 1 DSGVO; § 11 VVG"),
    "health-records": Duty("required", "Gesundheitsdaten sind besonders geschützt. Wer sie liest, muss bestimmt und unterwiesen sein, und über einen Personenschaden entscheidet hier immer eine Person (Gutachten B42).",
                           "Art. 9, 22, 32 DSGVO; § 22 BDSG; § 213 VVG"),
    "annuities": Duty("required", "Festsetzung, Kürzung und Ende hängen von einer Wertung im Einzelfall ab, und die Rückstellung bestätigt die versicherungsmathematische Funktion. Die Raten zahlt ein Programm (Gutachten B42).",
                      "§ 843 BGB; § 31 VAG; § 341g HGB; Art. 22 DSGVO"),
    "recourse": Duty("cases", "Geklärte Forderungen an Unternehmen stellt eine Regel. Gegen Privatpersonen, bei Streit, Verzicht und Klage entscheidet eine Person (Gutachten B44).", "§ 86 VVG; Art. 22 DSGVO"),
    "claim-hint-control": Duty("required", "Ob eine Regel mit vielen Fehlalarmen weiterläuft, verantwortet die Geschäftsleitung (Gutachten B16).", "§ 23 VAG"),
    "experts": Duty("cases", "Auswahl, Inhalt des Auftrags und Rechnung prüft eine Regel. Eine Person lässt Stellen zu und würdigt ein Gutachten, bevor es dem Kunden schadet (Gutachten B43).", "§§ 23, 32 VAG; Art. 5, 22, 28 DSGVO"),
    "duty-of-disclosure": Duty("required", "Rücktritt, Kündigung und Anfechtung wirken rechtlich gegen den Kunden und hängen von seinem Verschulden ab. Fristen, Anhörung, zulässige Folgen und Schreiben liefert eine Regel (Gutachten B40).",
                               "§§ 19, 21, 22, 24 VVG; Art. 22 DSGVO"),
    "risk-end-entry": Duty("none", "Das Ende folgt aus dem Gesetz, sobald der Versicherer vom Wegfall erfährt oder der Kunde es verlangt (Gutachten B41).", "§§ 79, 80 VVG"),
    "claim-entry": Duty("none", "Das Gesetz regelt die Pflicht des Kunden zur Anzeige, nicht die Aufnahme.", "§§ 30, 31 VVG"),
    "claim-review": Duty("none", "Vorbereitung und Zuordnung sind noch keine Entscheidung. Für die Entscheidung gilt die Aufgabe „Über Schäden entscheiden“.", "Art. 22 DSGVO; § 14 VVG"),
    "claim-decision": Duty("cases", "Volle Leistungen darf eine Regel zusprechen. Bei Ablehnung und Kürzung greift diese Ausnahme nicht, dort muss der Kunde mindestens eine Person einschalten können.", "§ 37 BDSG; Art. 22 DSGVO"),
    "claim-advance": Duty("cases", "Einen Abschlag darf eine Regel gewähren. Eine Ablehnung wirkt gegen den Kunden, dort muss er mindestens eine Person einschalten können.", "§ 14 VVG; Art. 22 DSGVO"),
    "claim-defence": Duty("open", "Ob vor Gericht ein Anwalt auftreten muss, regelt § 78 der Zivilprozessordnung. Er fehlt im Bestand. Anerkenntnis und Vergleich sind nicht geprüft.", "§§ 100, 101 VVG"),
    "claim-payment": Duty("none", "Vorschlag und Freigabe durch zwei Personen sind die eigene Festlegung E8, für Zusagen der Regel für kleine Schäden entfällt sie (E37). Das Gesetz verlangt ein wirksames Kontrollsystem und getrennte Zuständigkeiten.", "§§ 23, 29 VAG"),
    "claim-repayment": Duty("none", "Verlangt sind Kontrollen, keine Buchung von Hand.", "§ 29 VAG"),
    "delivery-exceptions": Duty("none", "Eine Erklärung muss zugehen. Wer den Versand klärt, ist nicht geregelt.", "§ 130 BGB"),
    "event-reviews": Duty("none", "Verlangt ist ein internes Kontrollsystem, nicht diese Liste. Sie ist eine eigene Kontrolle.", "§§ 23, 29 VAG"),
    "board-resolutions": Duty("required", "Geschäftsleiter sind natürliche Personen. Nach der Auslegung der BaFin wirken an wesentlichen Entscheidungen zwei leitende Personen mit (Gutachten B35).", "§§ 23, 24 VAG"),
    "key-functions": Duty("none", "Verlangt ist die unverzügliche Anzeige, nicht wer sie absendet.", "§ 47 VAG; Art. 37 DSGVO"),
    "incidents": Duty("required", "Ob für Betroffene ein Risiko besteht, muss der Verantwortliche beurteilen und belegen. Erkennen, Rechnen und Erinnern darf eine Regel (Gutachten B36).", "Art. 33, 34 DSGVO; Art. 17, 18 DORA"),
    "service-providers": Duty("required", "Für ausgegliederte Aufgaben bleibt das Unternehmen verantwortlich, und die Überwachung braucht zuständige Personen. Das Verzeichnis selbst führt eine Regel (Gutachten B37).", "§ 32 VAG; Art. 28 DORA"),
    "privacy-records": Duty("required", "Der Verantwortliche führt das Verzeichnis, bewertet Risiken und holt den Rat ein. Verzeichnis und Entwurf entstehen nach Regeln (Gutachten B38).", "Art. 30, 35 DSGVO"),
    "product-approval": Duty("required", "Die Freigabe ist eine wesentliche Entscheidung der Leitung, die Stellungnahme eine Aufgabe der Versicherungsmathematik. Unterlagen, Prüfungen und Kennzahlen erstellt eine Regel (Gutachten B39).", "§§ 23, 31 VAG"),
    "worklist": Duty("required", "Zuständigkeiten sind klar zuzuweisen. Ohne Vertretung erfährt niemand von einer nahen Frist, wenn die zuständige Person fehlt (Gutachten B33).", "§ 23 VAG"),
    "automation-oversight": Duty("required", "Nach der Auslegung der BaFin braucht jeder automatische Ablauf verantwortliche Personen, die bei Bedarf eingreifen können (Gutachten G2 und B33).", "§ 23 VAG"),
    "ai-access": Duty("required", "Nach der Auslegung der BaFin müssen verantwortliche Personen eingreifen können. Der Schalter ist dieser Eingriff (Gutachten B33). Für das Budget ist keine Pflicht erkannt.", "§ 23 VAG"),
    "cross-test": Duty("open", "Qualitätssicherung ist verlangt. Ob dafür jeder erzeugte Fall eine Person braucht, ist nicht geprüft. Geprüft werden Abweichungen und eine Stichprobe (E55, E65).", "§ 23 VAG; Art. 14 KI-VO"),
    "ai-model-release": Duty("open", "Qualitätssicherung vor dem Einsatz ist verlangt. Ob jede Freigabe eines Modells eine Person verlangt, ist nicht geprüft.", "§ 23 VAG"),
    "ai-paths": Duty("open", "Bei einer Ausgliederung bleibt das Unternehmen verantwortlich. Ob ein KI-Zugang dazu zählt und jede Freigabe eine Person verlangt, ist nicht geprüft.", "§ 32 VAG"),
    "staff-accounts": Duty("open", "Zugriffsrechte sind zu beschränken und gründlich zu verwalten. Ob jede Vergabe eine Person verlangt, ist nicht geprüft.", "Art. 9 DORA; Art. 32 DSGVO"),
    "experiments": Duty("open", "Die Rechtsprüfung aus E25 steht aus. Die Freigabe durch zwei Personen ist eine eigene Festlegung.", "Art. 35 DSGVO"),
    "market-catalog": Duty("open", "Die Freigabe jeder Quelle durch die Rolle „legal“ ist eine eigene Festlegung. Ob der Abruf selbst zulässig ist, ist offen, das Urheberrecht fehlt im Bestand."),
    "product-development": Duty("none", "Eine Auswertung ist keine Produktfreigabe. Vor dem Verkauf eines Produkts verlangt das Gesetz ein Freigabeverfahren, das die App nicht abbildet.", "§ 23 VAG"),
    "reason-catalog": Duty("none", "Kein Gesetz verlangt einen Katalog oder seine Freigabe. Die Freigabe durch die Rolle legal ist eine eigene Festlegung (E35).", "§§ 23, 29 VAG"),
    "legal-review": Duty("required", "Vorgeschrieben ist eine Compliance-Funktion, die berät und Risiken beurteilt. Personen mit Schlüsselaufgaben müssen zuverlässig und fachlich geeignet sein.", "§§ 24, 29 VAG"),
    "sanctions-hits": Duty("required", "Ob dieselbe Person gemeint ist, muss nach dieser Einschätzung ein Mensch feststellen, weil eine falsche Sperre erheblich beeinträchtigt (Gutachten B34).", "Art. 22 DSGVO; § 18 AWG"),
    "supervisory-report": Duty("cases", "Den Solvabilitäts- und Finanzbericht muss das Geschäftsführungsorgan vor der Veröffentlichung genehmigen. Der interne Quartalsbericht wird nicht übermittelt, seine Freigabe ist eine eigene Festlegung (E10e).", "§§ 40, 43 VAG"),
}
