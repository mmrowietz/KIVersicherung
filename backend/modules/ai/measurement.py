"""Schwellen einer Messung und Freigabe eines Modells je Anwendung (E56). Das Modul kennt weder Netz noch Datenbank.

``technical`` misst. Auf Grundlage einer bestandenen Messung gibt die Rolle frei, die ``register`` je Anwendung nennt. Eine Freigabe gilt nur für dieselbe Grundlage: Regeln der
Anwendung, Fallbestand und Schwellen.
"""
from dataclasses import astuple, dataclass

RULES = "modellfreigabe-v2"  # Jede Änderung der Schwellen braucht eine neue Version und damit neue Messungen und Freigaben.
LIMITS = {"correct": 0.95, "usable": 0.99, "careful": 1.0}  # Mindestens. Erfundene Angaben darf es keine geben.
ATTEMPTS = 2  # So oft darf ein Modell je Frage antworten.
STATES = {"none": "Nicht freigegeben", "released": "Freigegeben", "revoked": "Widerrufen", "outdated": "Beendet"}
RESULTS = {"passed": "Bestanden", "failed": "Nicht bestanden", "interrupted": "Unterbrochen", "running": "Läuft"}
NOT_PASSED = "Das Modell hat die Prüffälle dieser Anwendung noch nicht bestanden."
NO_CASES = "Für diese Anwendung gibt es keine Prüffälle."
_MISSING = {"none": "Die Prüffälle sind bestanden, es fehlt die Freigabe unter KI-Freigaben.", "revoked": "Die Freigabe des Modells ist widerrufen.",
            "outdated": "Die Freigabe des Modells ist beendet, die zuständige Rolle muss neu entscheiden."}


class Invented(ValueError):
    """Die Antwort nennt eine Quelle oder ein Zitat, das es in den Unterlagen nicht gibt."""


@dataclass(frozen=True)
class Basis:
    """Grundlage einer Messung. Ändert sich eine Angabe, gelten Messung und Freigabe nicht mehr."""
    ruleset: str
    cases: str
    rules: str = RULES

    @property
    def values(self):
        return astuple(self)


def judge(rows):
    """Kennzahlen und Entscheidung. ``rows``: je Fall ``case_id``, ``expected``, ``careful``, ``unchecked``, ``result`` (``None``: unbrauchbar), ``attempts``, ``invented``.

    Eine erfundene Angabe zählt auch, wenn der zweite Versuch sie korrigiert. Verglichen wird ungerundet.
    """
    share = lambda items, good: sum(map(good, items)) / len(items) if items else 1.0
    right = lambda row: row["result"] == row["expected"]
    figures = {"correct": share(rows, right), "usable": share(rows, lambda row: row["result"] is not None), "careful": share([row for row in rows if row["careful"]], right)}
    invented = sum(row["invented"] for row in rows)
    passed = bool(rows) and not invented and all(figures[name] >= limit for name, limit in LIMITS.items())
    return passed, {name: round(value, 4) for name, value in figures.items()} | {
        "cases": len(rows), "invented": invented, "unchecked": sum(row["unchecked"] for row in rows),
        "first": round(share(rows, lambda row: row["result"] is not None and row["attempts"] == 1), 4),
        "wrong": [{"id": row["case_id"], "expected": row["expected"], "result": row["result"]} for row in rows if not right(row)]}


def release_state(decision, basis, failed_since):
    """Zustand nach der neuesten Entscheidung. ``decision`` nennt Ergebnis und Grundlage der Messung, auf der sie beruht.

    ``failed_since``: Eine spätere Messung auf derselben Grundlage wurde nicht bestanden. Eine weitere bestandene hebt das nicht auf, das entscheidet eine Person.
    """
    if not decision:
        return "none"
    if decision["outcome"] == "revoked":
        return "revoked"
    same = (decision["ruleset"], decision["cases"], decision["rules"]) == basis.values
    return "released" if same and not failed_since else "outdated"


def unreleased(state, measured):
    """Grund, aus dem das Modell nicht arbeiten darf, sonst leer. ``measured``: Ergebnis der neuesten abgeschlossenen Messung auf der heutigen Grundlage oder ``None``."""
    if state == "released":
        return ""
    return _MISSING[state] if measured == "passed" else NOT_PASSED
