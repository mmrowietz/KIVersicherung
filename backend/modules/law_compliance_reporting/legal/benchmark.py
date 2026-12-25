"""Vergleich gemessener Modelle mit Frontier-Modellen als Maßstab. Das Modul kennt weder Netz noch Datenbank.

``candidate`` ist ein selbst betriebenes Modell, das der KI-Agent nach bestandener Messung nutzen darf. ``reference`` ist ein Modell eines
Anbieters. Es dient nur dem Vergleich und wird nie freigegeben.
"""
from math import comb

KINDS = {"candidate": "Eigener Betrieb", "reference": "Frontier-Modell"}
CLEAR = 0.05  # Ab dieser Irrtumswahrscheinlichkeit gilt ein Unterschied als belegt


def cost(prices, prompt_tokens, completion_tokens):
    """Kosten in US-Dollar. ``prices`` nennt den Preis je Million Tokens für Anfrage und Antwort."""
    return round((prompt_tokens * prices[0] + completion_tokens * prices[1]) / 1_000_000, 4)


def pairs(own, other):
    """Vergleicht zwei Modelle an denselben Fällen. Beide Angaben nennen je Fall, ob die Antwort richtig war.

    Nur Fälle, in denen sich die Modelle unterscheiden, sagen etwas über den Abstand (Vorzeichentest, zweiseitig).
    """
    shared = own.keys() & other.keys()
    better, worse = sum(own[case] and not other[case] for case in shared), sum(other[case] and not own[case] for case in shared)
    split = better + worse
    chance = min(1.0, 2 * sum(comb(split, count) for count in range(min(better, worse) + 1)) / 2 ** split) if split else 1.0
    return {"cases": len(shared), "better": better, "worse": worse, "clear": chance < CLEAR}


def ranking(entries):
    """Rangliste je Aufgabe. ``entries``: Messungen mit denselben Fällen, neueste zuerst, mit ``model``, ``kind``, ``correct`` und ``answers`` (je Fall richtig oder nicht).

    Es zählt die neueste Messung je Modell. Maßstab ist die beste Referenz.
    """
    newest = {}
    for item in entries:
        newest.setdefault((item["kind"], item["model"]), item)
    rows = sorted(newest.values(), key=lambda item: (-item["correct"], item["model"]))
    best = next((item for item in rows if item["kind"] == "reference"), None)
    return [{name: value for name, value in item.items() if name != "answers"} | {
        "kind_label": KINDS[item["kind"]], "yardstick": item is best, "gap": pairs(item["answers"], best["answers"]) if best and item is not best else None} for item in rows]
