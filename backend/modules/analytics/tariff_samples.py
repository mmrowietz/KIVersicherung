"""Künstliche Tarife mit vorgegebenen Preisen je Leistung. Sie prüfen das Verfahren, bevor es freigegebene Marktpreise gibt.

Alle Anbieter, Preise und Einflüsse sind erfunden.
"""
from itertools import product
from math import exp
from random import Random

from .claim_samples import whole

VERSION = "kuenstliche-tarife-v1"
BENEFITS = {"property-damage": ("Sachschäden", 18.0), "personal-injury": ("Personenschäden", 14.0), "rental-damage": ("Schäden an gemieteten Räumen", 7.5),
            "borrowed-items": ("Schäden an geliehenen Sachen", 5.0), "favours": ("Schäden bei Gefälligkeiten", 4.0), "key-loss": ("Verlust privater Schlüssel", 3.0),
            "work-key-loss": ("Verlust beruflicher Schlüssel", 3.5), "young-children": ("Schäden durch kleine Kinder", 4.5), "bad-debt": ("Forderungsausfall", 6.0)}
_BASIC = ("property-damage", "personal-injury")
_KEYS = ("key-loss", "work-key-loss")  # Alle Anbieter verkaufen beide nur zusammen.
_OPTIONAL = ("rental-damage", "borrowed-items", "favours", "young-children", "bad-debt")
FACTORS = {"age": (25, 35, 45, 55, 65, 75), "family": ("single", "couple", "family"), "region": ("land", "stadt", "grossstadt")}
REFERENCE = {"age": 35, "family": "single", "region": "stadt"}
PROFILES = [dict(zip(FACTORS, values)) for values in product(*FACTORS.values())]
_FAMILY, _REGION = {"single": 1.0, "couple": 1.25, "family": 1.4}, {"land": 0.94, "stadt": 1.0, "grossstadt": 1.09}


def settings(data):
    if not isinstance(data, dict) or set(data) != {"providers", "seed"}:
        raise ValueError("Benötigt werden Zahl der Anbieter und Startwert.")
    return {"providers": whole(data["providers"], "Anbieter", 4, 40), "seed": whole(data["seed"], "Startwert", 1, 1_000_000)}


def _factor(profile, slope):
    age = profile["age"] - REFERENCE["age"]
    return exp(slope * age / 100 + 0.00008 * age ** 2) * _FAMILY[profile["family"]] * _REGION[profile["region"]] * (1.03 if profile["age"] >= 65 and profile["region"] == "grossstadt" else 1)


def generate(providers, seed):
    """Je Anbieter vier Tarife mit Beitrag je Profil. Am festen Profil gilt genau der vorgegebene Preis, dazu kommt Zufall je Tarif."""
    random, tariffs = Random(seed), []
    for number in range(1, providers + 1):
        costs, slope, chosen = random.uniform(8, 30), random.uniform(-0.3, 0.5), set()
        while len(chosen) < 4:
            optional = [key for key in _OPTIONAL if random.random() < 0.5]
            chosen.add((*_BASIC, *optional, *(_KEYS if random.random() < 0.5 else ())))
        for place, benefits in enumerate(sorted(chosen, key=lambda item: (len(item), item)), 1):
            base = costs + sum(BENEFITS[key][1] for key in benefits) + random.gauss(0, 0.8)
            tariffs.append({"provider": f"Anbieter {number}", "tariff": f"Tarif {place}", "benefits": list(benefits),
                            "premiums": [round(base * _factor(profile, slope), 2) for profile in PROFILES]})
    return tariffs
