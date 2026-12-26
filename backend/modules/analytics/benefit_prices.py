"""Preis je Leistung aus Beiträgen am festen Profil und Nachbau ganzer Tarife mit gemessener Abweichung.

Verglichen werden nur Tarife desselben Anbieters. Dessen Kosten und Gewinn sind unbekannt und fallen dabei heraus. Ein Ergebnis ist eine
Schätzung mit Bandbreite. Leistungen, die immer gemeinsam vorkommen, bilden ein Paket.
"""
from math import exp, log

from . import linear

VERSION = "preis-je-leistung-v1"
FEWEST_FREEDOM = 3
STATES = {"estimated": "Geschätzt", "package": "Nur als Paket", "constant": "Nicht schätzbar, kein Anbieter hat Tarife mit und ohne", "inseparable": "Nicht trennbar von anderen Leistungen"}


def _centred(tariffs, values):
    """Abweichung vom Mittel des Anbieters."""
    groups = {}
    for tariff, value in zip(tariffs, values):
        groups.setdefault(tariff["provider"], []).append(value)
    return [value - sum(groups[t["provider"]]) / len(groups[t["provider"]]) for t, value in zip(tariffs, values)]


def _packages(tariffs, benefits):
    """Leistungen mit gleichem Muster innerhalb der Anbieter gehören zusammen."""
    packages = {}
    for key in benefits:
        column = _centred(tariffs, [float(key in tariff["benefits"]) for tariff in tariffs])
        packages.setdefault(tuple(round(value, 9) for value in column), []).append(key)
    return packages


def estimate(tariffs, premiums, benefits):
    """``premiums``: ein Beitrag je Tarif, alle für dasselbe Profil. Die Bandbreiten gelten gemeinsam zu 95 %."""
    packages, result = _packages(tariffs, benefits), []
    for column, keys in packages.items():
        if not any(column):
            result += [{"benefits": [key], "state": "constant"} for key in keys]
    columns = [(column, keys) for column, keys in packages.items() if any(column)]
    providers = len({tariff["provider"] for tariff in tariffs})
    if columns:
        rows = [list(row) for row in zip(*(column for column, _ in columns))]
        unclear, used = linear.dependent(rows)
        freedom = len(tariffs) - providers - len(used)
        if freedom < FEWEST_FREEDOM:
            raise ValueError("Zu wenige Tarife für eine Schätzung. Nötig sind mehr Tarife je Anbieter.")
        factors, diagonal, left = linear.fit([[row[i] for i in used] for row in rows], _centred(tariffs, premiums))
        sure = [i for i in used if i not in unclear]
        reach = linear.t_quantile(1 - 0.025 / max(len(sure), 1), freedom) * linear.spread(left, freedom)
        for i, (_, keys) in enumerate(columns):
            if i in unclear:
                result.append({"benefits": keys, "state": "inseparable"})
                continue
            price, wide = factors[used.index(i)], reach * diagonal[used.index(i)] ** 0.5
            result.append({"benefits": keys, "state": "package" if len(keys) > 1 else "estimated",
                           "price": f"{price:.2f}", "low": f"{price - wide:.2f}", "high": f"{price + wide:.2f}"})
    return {"prices": sorted(result, key=lambda item: benefits.index(item["benefits"][0])), "tariffs": len(tariffs), "providers": providers}


def _row(profile, levels):
    age = (profile["age"] - 45) / 10
    return [1.0, age, age ** 2, *(float(profile[name] == value) for name, value in levels)]


def replicate(profiles, premiums):
    """Nachbau eines Tarifs aus zwei Dritteln der Profile. Die Abweichung stammt nur aus dem ungesehenen Drittel."""
    levels = [(name, value) for name in profiles[0] if name != "age" for value in sorted({p[name] for p in profiles})[1:]]
    unseen = [i for i in range(len(profiles)) if (i * 7 + i // 3) % 3 == 0]
    seen = [i for i in range(len(profiles)) if i not in unseen]
    factors, _, _ = linear.fit([_row(profiles[i], levels) for i in seen], [log(premiums[i]) for i in seen])
    errors = [abs(exp(sum(a * b for a, b in zip(_row(profiles[i], levels), factors))) / premiums[i] - 1) for i in unseen]
    return {"mean": round(sum(errors) / len(errors), 4), "largest": round(max(errors), 4), "seen": len(seen), "unseen": len(unseen)}
