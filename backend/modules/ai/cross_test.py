"""Regeln für Modelle, die Modelle prüfen (E57 bis E59, E65). Das Modul kennt weder Netz noch Datenbank.

Ein Modell erzeugt Testfälle mit Wahrheitswert, Modelle anderer Familien beantworten sie. Abweichungen und eine Stichprobe der bestandenen
Fälle prüfen zwei Personen, bei Uneinigkeit entscheidet eine dritte. Ungeprüfte Fälle zählen mit dem Wahrheitswert des Erzeugers.
"""
import hashlib
from collections import Counter
from math import ceil

RULESET = "fallpruefung-v1"  # Jede Änderung der Regeln braucht eine neue Version.
CASES, BATCH = 50, 5  # Fälle je Lauf (E59) und je Anfrage an den Erzeuger
SAMPLE_SHARE, SAMPLE_MINIMUM = 0.10, 5  # Stichprobe der bestandenen Fälle (E65)
FAULTY = "faulty"  # Urteil einer Person: Der Fall selbst ist falsch oder nicht eindeutig.
_OPEN_WEIGHTS = {"claude": "anthropic", "gpt": "openai", "gemini": "google", "gemma": "google", "mistral": "mistral", "mixtral": "mistral",
                 "ministral": "mistral", "llama": "meta", "qwen": "alibaba", "deepseek": "deepseek"}


def family(path, name, external):
    """Familie eines Modells (E58): der Anbieter, bei eigenen Modellen die Herkunft der Gewichte. Unbekannte bilden je Name eine eigene."""
    if external:
        return path
    lowered = name.lower()
    return next((found for start, found in _OPEN_WEIGHTS.items() if start in lowered), lowered)


def shares(families, count=CASES):
    """Wie viele Fälle jedes Modell erzeugt. ``families``: Familie je Modell in fester Reihenfolge. Leer, wenn nur eine Familie dabei ist."""
    if len(set(families.values())) < 2:
        return {}
    each, rest = divmod(count, len(families))
    return {model: each + (number < rest) for number, model in enumerate(families)}


def testers(families, generator):
    """Modelle, die einen Fall dieses Erzeugers beantworten: nur andere Familien (E57)."""
    return [model for model, found in families.items() if found != families[generator]]


def selection(cases):
    """Fälle zur Prüfung. ``cases``: (Kennung, Wahrheitswert, Antworten). Liefert je ausgewählter Kennung ``deviation`` oder ``sample``.

    Eine unbrauchbare Antwort (``None``) sagt nichts über den Fall und löst keine Prüfung aus. Die Stichprobe ist nicht vorhersehbar
    gestreut, aber für dieselben Fälle wiederholbar.
    """
    chosen, passed = {}, []
    for case, expected, answers in cases:
        if any(answer is not None and answer != expected for answer in answers):
            chosen[case] = "deviation"
        elif answers and all(answer == expected for answer in answers):
            passed.append(case)
    size = min(len(passed), max(SAMPLE_MINIMUM, ceil(SAMPLE_SHARE * len(passed))))
    return chosen | {case: "sample" for case in sorted(passed, key=lambda case: hashlib.sha256(str(case).encode()).hexdigest())[:size]}


def decision(verdicts):
    """Ergebnis der Prüfung, sobald zwei Personen übereinstimmen (E55), sonst ``None``. Nach zwei verschiedenen Urteilen braucht es ein drittes."""
    if not verdicts:
        return None
    verdict, count = Counter(verdicts).most_common(1)[0]
    return verdict if count > 1 else None


def figures(rows):
    """Kennzahlen eines Modells. ``rows``: je beantwortetem Fall ``expected``, ``result``, ``careful``, ``verdict`` (oder ``None``), ``cost``, ``milliseconds``.

    Ein verworfener Fall zählt nicht. Sonst gilt das Urteil der Prüfung vor dem Wahrheitswert des Erzeugers.
    """
    counted = [row | {"expected": row["expected"] if row["verdict"] is None else row["verdict"]} for row in rows if row["verdict"] != FAULTY]
    share = lambda items, good: round(sum(map(good, items)) / len(items), 3) if items else None
    costs = [row["cost"] for row in rows if row["cost"] is not None]
    return {"cases": len(counted), "correct": share(counted, lambda row: row["result"] == row["expected"]),
            "usable": share(counted, lambda row: row["result"] is not None),
            "careful": share([row for row in counted if row["careful"]], lambda row: row["result"] == row["expected"]),
            "confirmed": sum(row["verdict"] is not None for row in counted), "discarded": len(rows) - len(counted),
            "cost_usd": round(sum(costs), 4) if costs else None, "milliseconds": sum(row["milliseconds"] for row in rows)}
