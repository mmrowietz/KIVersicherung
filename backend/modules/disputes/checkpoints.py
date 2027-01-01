"""Prüfpunkte je angefochtener Entscheidung. „Erfüllt“ heißt immer: In diesem Punkt war die Entscheidung richtig."""
from dataclasses import dataclass

VERSION = "dispute-check-demo-v2"
RESULTS = {"met": "Erfüllt", "not_met": "Nicht erfüllt", "open": "Offen"}


@dataclass(frozen=True)
class Checkpoint:
    code: str
    label: str
    basis: tuple[tuple[str, str, str], ...] = ()  # Rechtsakt, Vorschrift und ihre Bezeichnung, siehe docs/recht/rechtsdatenbank.md

    def __post_init__(self):
        if not self.code or not self.label or any(len(item) != 3 for item in self.basis):
            raise ValueError("Kennung, Bezeichnung und vollständige Fundstellen eines Prüfpunkts werden benötigt.")


def _vvg(number, detail=""):
    return ("vvg", f"p{number}", f"§ {number}{detail} VVG")


_NOTICE = (
    Checkpoint("recipient", "Das Schreiben war an den richtigen Versicherungsnehmer gerichtet."),
    Checkpoint("receipt", "Zugang und Tag des Zugangs stehen fest.", (("bgb", "p130", "§ 130 BGB"),)),
    Checkpoint("text_form", "Die vereinbarte Form ist eingehalten, der Grund ist genannt.", (("bgb", "p126b", "§ 126b BGB"),)),
    Checkpoint("authority", "Die Kündigung stammt von einer dazu berechtigten Person.", (("bgb", "p174", "§ 174 BGB"),)),
    Checkpoint("contract_end", "Frist und Vertragsende sind richtig berechnet.", (_vvg(11),)))
_DISCLOSED = (
    Checkpoint("question", "Der Versicherer hat vor dem Antrag in Textform nach dem Umstand gefragt, und die Antwort war falsch.", (_vvg(19, " Abs. 1"),)),
    Checkpoint("notice", "Ein gesonderter Hinweis nannte die Folgen falscher Angaben.", (_vvg(19, " Abs. 5"),)),
    Checkpoint("in_time", "Das Schreiben ging innerhalb eines Monats nach Kenntnis zu, war unterschrieben und nannte die Umstände.", (_vvg(21, " Abs. 1"),)))
_BY_CODE = {
    "payment_default": (
        Checkpoint("claim_due", "Der gemahnte Beitrag war geschuldet und fällig.", (_vvg(33),)),
        Checkpoint("reminder", "Die Mahnung nannte Beträge und Rechtsfolgen.", (_vvg(38, " Abs. 1"),)),
        Checkpoint("payment_period", "Die Zahlungsfrist betrug mindestens zwei Wochen ab Zugang der Mahnung.", (_vvg(38, " Abs. 1"),)),
        Checkpoint("in_default", "Bei der Kündigung war der Beitrag weiter offen.", (_vvg(38, " Abs. 3"),)),
        Checkpoint("no_late_payment", "Innerhalb eines Monats nach der Kündigung ist nicht gezahlt worden.", (_vvg(38, " Abs. 3"),))),
    "first_premium_rescission": (
        Checkpoint("claim_due", "Der erste Beitrag war geschuldet und fällig.", (_vvg(33),)),
        Checkpoint("reminder", "Die Mahnung nannte Beträge und Rechtsfolgen.", (_vvg(37, " Abs. 2"),)),
        Checkpoint("in_default", "Bis zum Zugang des Rücktritts ist der erste Beitrag nicht gezahlt worden.", (_vvg(37, " Abs. 1"),)),
        Checkpoint("responsible", "Der Kunde hat die Nichtzahlung zu vertreten.", (_vvg(37, " Abs. 1"),))),
    "disclosure_rescission": (
        *_DISCLOSED, Checkpoint("fault", "Der Kunde handelte vorsätzlich, bei grober Fahrlässigkeit wäre der Vertrag auch zu anderen Bedingungen nicht zustande gekommen.", (_vvg(19, " Abs. 3, 4"),))),
    "disclosure_termination": (
        *_DISCLOSED, Checkpoint("no_other_terms", "Mit der richtigen Angabe wäre der Vertrag auch zu anderen Bedingungen nicht zustande gekommen.", (_vvg(19, " Abs. 4"),))),
    "disclosure_contest": (
        Checkpoint("deception", "Der Kunde hat bewusst getäuscht, um den Abschluss zu erreichen. Die Umstände belegen das.", (_vvg(22), ("bgb", "p123", "§ 123 BGB"))),
        Checkpoint("in_time", "Die Anfechtung ging innerhalb eines Jahres nach Entdeckung zu.", (("bgb", "p124", "§ 124 BGB"),))),
    "risk_increase_termination": (
        Checkpoint("increase", "Die Gefahr hat sich erheblich und dauerhaft erhöht, und sie war nicht mitversichert.", (_vvg(23), _vvg(27))),
        Checkpoint("fault", "Das Verschulden des Kunden ist richtig bewertet.", (_vvg(24, " Abs. 1, 2"),)),
        Checkpoint("in_time", "Die Kündigung ging innerhalb eines Monats nach Kenntnis zu, und die Erhöhung bestand noch.", (_vvg(24, " Abs. 3"),))),
    "insurer_ordinary": (
        Checkpoint("period_end", "Die Kündigung wirkt zum Ende der Versicherungsperiode.", (_vvg(11, " Abs. 2"),)),),
    "insurer_after_claim": (
        Checkpoint("claim_ground", "Eine Entscheidung über den Schaden berechtigte zur Kündigung.", (_vvg(111, " Abs. 1"),)),
        Checkpoint("claim_period", "Die Kündigung ging innerhalb eines Monats nach dieser Entscheidung zu.", (_vvg(111, " Abs. 2"),)))}
_BY_KIND = {
    "claim_decision": (
        Checkpoint("facts", "Hergang und Umfang des Schadens sind richtig festgestellt."),
        Checkpoint("evidence", "Alle Belege und neuen Angaben des Kunden sind berücksichtigt."),
        Checkpoint("cover", "Versicherungsschutz und Ausschlüsse sind richtig beurteilt.", (_vvg(100),)),
        Checkpoint("amount", "Betrag und Leistungsgrenze sind richtig berechnet.")),
    "claim_cover": (
        Checkpoint("loss_day", "Der Schadentag ist richtig erfasst.", (_vvg(100),)),
        Checkpoint("contract", "Vertrag und Vertragsstand an diesem Tag sind richtig zugeordnet."),
        Checkpoint("damage_kind", "Die Schadenart ist richtig bestimmt und nicht versichert.")),
    "insurer_cancellation": _NOTICE,
    "request_refusal": (
        Checkpoint("request_receipt", "Tag des Eingangs ist richtig erfasst.", (("bgb", "p130", "§ 130 BGB"),)),
        Checkpoint("request_content", "Der Wunsch des Kunden ist richtig verstanden, auch wenn er ihn anders bezeichnet hat."),
        Checkpoint("request_deadline", "Frist oder Voraussetzung waren nicht erfüllt.", (_vvg(8), _vvg(11)))),
    "premium_adjustment": (
        Checkpoint("clause", "Tarif und Vertrag erlauben die Anpassung."),
        Checkpoint("calculation", "Prozentsatz, Merkmale und neuer Beitrag sind richtig berechnet."),
        Checkpoint("announcement", "Die Mitteilung ging rechtzeitig zu und nannte das Kündigungsrecht.", (_vvg(40),))),
    "invoice": (
        Checkpoint("period", "Zeitraum und Versicherungsnehmer sind richtig."),
        Checkpoint("premium", "Der Beitrag entspricht Tarif und Vertragsstand."),
        Checkpoint("credits", "Zahlungen und Guthaben sind richtig verrechnet.")),
    "dunning_notice": (
        Checkpoint("claim_due", "Die gemahnten Beträge waren geschuldet und fällig.", (_vvg(33),)),
        Checkpoint("credits", "Zahlungen und Guthaben sind richtig verrechnet."),
        Checkpoint("reminder", "Beträge, Frist und Rechtsfolgen sind richtig genannt.", (_vvg(38, " Abs. 1"),))),
    "application_refusal": (
        Checkpoint("details", "Die Angaben im Antrag sind richtig erfasst."),
        Checkpoint("rule", "Annahmeregel und Vertragsgrenze sind richtig angewendet."),
        Checkpoint("human_review", "Ein Mensch hat den Einzelfall geprüft, nicht nur die Regel.", (("dsgvo", "art22", "Art. 22 DSGVO"),))),
    "complaint": (
        Checkpoint("facts", "Der Sachverhalt ist geklärt, alle Angaben des Kunden sind berücksichtigt."),
        Checkpoint("conduct", "Das Vorgehen entsprach Vertrag, Fristen und Zusagen."))}


def required(kind, change_code=None):
    """Punkte, die zu dieser Entscheidung zu prüfen sind. ``change_code`` ist der Kündigungsgrund."""
    return (*_BY_KIND[kind], *(_BY_CODE.get(change_code, ()) if kind == "insurer_cancellation" else ()))
