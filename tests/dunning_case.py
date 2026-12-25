"""Schließt das Mahnverfahren ab: beide Mahnungen erstellen und zustellen."""
from backend.jobs import daily


def dun(*days):
    """Je Tag Mahnlauf und Versand. Liefert die Zahl der Mahnungen je Lauf."""
    created = []
    for day in days:
        result = daily.run_dunning(day)
        if result["failed"] or daily.run_deliveries(day)["failed"]:
            raise AssertionError("Mahnlauf oder Versand fehlgeschlagen.")
        created.append(result["created"])
    return created
