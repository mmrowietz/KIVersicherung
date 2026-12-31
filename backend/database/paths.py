"""Ablage der lokalen Datenbanken. KIV_DATA_DIR verlegt sie, etwa für Tests."""
import os
from pathlib import Path


def data_dir():
    return Path(os.environ.get("KIV_DATA_DIR") or Path(__file__).resolve().parents[2] / "data")


def contracts_path():
    return data_dir() / "automation.db"


def calculations_path():
    return data_dir() / "calculations.db"


def auth_path():
    """Konten und Sitzungen liegen getrennt und erscheinen nicht im Datenbank-Explorer."""
    return data_dir() / "auth.db"


def legal_path():
    """Rechtsquellen haben eigene Laufzeiten und enthalten keine Daten aus Verträgen."""
    return data_dir() / "legal.db"


def market_path():
    """Angaben zu Produkten anderer Versicherer, ohne Kunden- und Vertragsdaten."""
    return data_dir() / "market.db"


def experiments_path():
    """Experimente mit Zuweisungen und Ereignissen unter Pseudonym."""
    return data_dir() / "experiments.db"


def analysis_path():
    """Produktentwicklung mit erzeugten Schäden und künstlichen Tarifen, ohne Kunden- und Vertragsdaten."""
    return data_dir() / "analysis.db"


def ai_path():
    """Protokoll des Modellzugangs, ohne Texte aus Anfragen und Antworten."""
    return data_dir() / "ai.db"


def cross_test_path():
    """Erzeugte Testfälle mit erfundenen Texten, Antworten der Modelle und Urteile der Prüfung."""
    return data_dir() / "cases.db"
