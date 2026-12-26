"""Erzeugte Schäden für die Produktentwicklung. Der Zufall folgt dem Startwert, gleiche Eingaben ergeben dieselben Schäden.

Häufigkeiten und Beträge sind frei erfunden. Bis zur Rechtsprüfung (E27) liest die Auswertung keine gemeldeten Schäden.
"""
from decimal import Decimal
from math import exp, log
from random import Random

from ..products import coverage_features

VERSION = "erzeugte-schaeden-v1"
MAX_CONTRACT_YEARS = 100_000
_MISSING = 0.06  # Anteil fehlender Angaben je Merkmal, das unbekannt sein darf
_USUAL = {"damage_type": "property", "object": "third_party", "activity": "private", "causer": "insured", "claimant": "third_party",
          "intent": "no", "vehicle": "no", "wear": "no", "place": "germany", "enforceable_title": "no"}
_ALWAYS_KNOWN = ("damage_type", "place")
# Schäden je 1.000 Vertragsjahre, typischer Betrag, Streuung und Abweichungen vom üblichen Fall
_CASES = (
    (22, 280, 0.9, {}), (2.4, 4200, 1.3, {"damage_type": "injury"}), (0.8, 900, 0.9, {"damage_type": "financial"}),
    (9, 650, 0.9, {"object": "rented_room"}), (3, 380, 0.8, {"object": "rented_room", "wear": "yes"}),
    (5, 320, 0.8, {"object": "borrowed"}), (4, 420, 0.8, {"activity": "favour"}), (1.5, 360, 0.7, {"activity": "favour", "object": "borrowed"}),
    (2.5, 340, 1.0, {"damage_type": "loss", "object": "private_key"}), (2, 700, 1.1, {"damage_type": "loss", "object": "work_key", "activity": "professional"}),
    (3, 260, 0.8, {"causer": "young_child"}), (1.2, 240, 0.8, {"causer": "young_child", "object": "borrowed"}),
    (0.6, 2600, 1.0, {"causer": "other", "claimant": "insured", "enforceable_title": "yes"}), (2, 900, 1.0, {"causer": "other", "claimant": "insured"}),
    (3.5, 850, 1.0, {"vehicle": "yes"}), (5, 300, 0.9, {"claimant": "household"}), (4, 350, 0.8, {"object": "own", "claimant": "insured"}),
    (2, 1100, 1.0, {"activity": "professional"}), (0.7, 500, 0.8, {"intent": "yes"}),
)


def _poisson(random, mean):
    """Summe über Teilstücke, damit die Rechnung auch bei großen Erwartungswerten genau bleibt."""
    count = 0
    while mean > 0:
        part, product = min(mean, 30), random.random()
        while product > exp(-part):
            product *= random.random()
            count += 1
        mean -= part
    return count


def whole(value, label, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label}: Eine ganze Zahl von {low} bis {high} wird benötigt.")
    return value


def settings(data):
    if not isinstance(data, dict) or set(data) != {"contracts", "years", "seed"}:
        raise ValueError("Benötigt werden Verträge, Jahre und Startwert.")
    values = {"contracts": whole(data["contracts"], "Verträge", 100, 50_000), "years": whole(data["years"], "Jahre", 1, 10),
              "seed": whole(data["seed"], "Startwert", 1, 1_000_000)}
    if values["contracts"] * values["years"] > MAX_CONTRACT_YEARS:
        raise ValueError(f"Höchstens {MAX_CONTRACT_YEARS} Vertragsjahre sind möglich.")
    return values


def generate(contracts, years, seed):
    """Liste aus Merkmalen und Betrag. Fehlende Angaben stehen nicht in den Merkmalen."""
    random, cases = Random(seed), []
    for rate, middle, spread, changes in _CASES:
        for _ in range(_poisson(random, contracts * years * rate / 1000)):
            facts = _USUAL | changes
            if random.random() < 0.12:
                facts["place"] = "europe" if random.random() < 0.8 else "world"
            facts = {key: value for key, value in facts.items() if key in _ALWAYS_KNOWN or random.random() >= _MISSING}
            cases.append({"facts": facts, "amount": str(Decimal(str(round(exp(log(middle) + spread * random.gauss(0, 1)), 2))).quantize(Decimal("0.01")))})
    random.shuffle(cases)
    return cases


assert set(_USUAL) == set(coverage_features.FEATURES), "Jedes Merkmal braucht einen üblichen Wert."
