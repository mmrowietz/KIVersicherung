"""Eigene Festlegungen der Demo. Das Gesetz nennt weder Fristen noch Grenzen (§ 23 VAG)."""
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta

VERSION = "produktfreigabe-demo-v1"
REVIEW_MONTHS = 12    # Danach ist eine freigegebene Version neu zu prüfen
ADOPTED_DAYS = 90     # So lange haben übernommene Versionen Zeit bis zur ersten Prüfung
NOTICE_DAYS = 30      # So früh steht die Prüfung im Arbeitskorb
MAX_TEXT = 800        # Alle Texte zusammen passen in den Wortlaut des Beschlusses
WORSE = 1.25          # Eine hingenommene Abweichung fällt erst wieder auf, wenn sie um ein Viertel schlechter wird
CHANNELS = {"public": "Öffentlicher Auftritt", "internal": "Eigene Mitarbeitende"}
TEXTS = {"target_market": "Zielmarkt", "excluded": "Für wen das Produkt nicht passt", "basis": "Statistische Grundlage des Tarifs",
         "risks": "Risiken für Kunden", "tests": "Ergebnis der Produkttests"}
SUITABLE, CONCERNS = "suitable", "concerns"
OPINIONS = {SUITABLE: "Keine Bedenken", CONCERNS: "Bedenken"}


@dataclass(frozen=True)
class Limit:
    code: str
    label: str
    minimum: int          # Kleinere Grundmengen sagen nichts aus
    limit: float
    below: bool = False   # Die Abweichung liegt unter der Grenze


LIMITS = (
    Limit("loss_high", "Schadenaufwand je verdientem Beitrag", 20, 1.0),
    Limit("loss_low", "Schadenaufwand je verdientem Beitrag, zu wenig Leistung", 200, 0.2, below=True),
    Limit("claims_refused", "Schäden ohne Leistung", 10, 0.4),
    Limit("applications_rejected", "Abgelehnte Anträge", 20, 0.3),
    Limit("withdrawn", "Widerrufe je neuem Vertrag", 20, 0.15),
    Limit("cancelled", "Kündigungen durch Kunden je Vertrag", 20, 0.2),
    Limit("disputes", "Einsprüche und Beschwerden je Vertrag", 20, 0.05),
)


def review_due(released_on, adopted):
    """Tag, bis zu dem die Version neu zu prüfen ist."""
    day = date.fromisoformat(released_on)
    if adopted:
        return str(day + timedelta(days=ADOPTED_DAYS))
    years, month = divmod(day.month - 1 + REVIEW_MONTHS, 12)
    year, month = day.year + years, month + 1
    return str(date(year, month, min(day.day, monthrange(year, month)[1])))
