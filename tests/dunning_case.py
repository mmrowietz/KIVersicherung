"""Schließt das Mahnverfahren ab: beide Mahnungen erstellen und zustellen."""
from unittest.mock import patch

from backend.jobs import daily
from backend.modules.billing import burdens


def dun(*days):
    """Je Tag Mahnlauf und Versand. Liefert die Zahl der Mahnungen je Lauf."""
    created = []
    for day in days:
        result = daily.run_dunning(day)
        if result["failed"] or daily.run_deliveries(day)["failed"]:
            raise AssertionError("Mahnlauf oder Versand fehlgeschlagen.")
        created.append(result["created"])
    return created


def as_later_premium(test):
    """Die erste Rechnung steht im Test für einen Folgebeitrag. Beim ersten Beitrag gilt § 37 statt § 38 VVG, siehe test_ruecktritt."""
    later = patch.object(burdens, "first_premium", return_value=None)
    later.start()
    test.addCleanup(later.stop)
