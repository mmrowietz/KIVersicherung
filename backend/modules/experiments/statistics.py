"""Auswertung: Anteil der Kunden mit einem Ereignis je Gruppe, Vergleich jeder Variante mit dem Standard."""
from math import exp, lgamma, sqrt
from statistics import NormalDist

VERSION = "experiment-evaluation-v1"
ALPHA, POWER = 0.05, 0.8
UNEVEN = 0.001  # Unterhalb dieser Wahrscheinlichkeit gilt die Aufteilung als fehlerhaft
SMALLEST_GROUP = 30
_NORMAL = NormalDist()


def needed_group(usual, relevant, comparisons=1):
    """Kunden je Gruppe, damit der Test einen Unterschied zwischen zwei Anteilen mit 80 Prozent Sicherheit findet."""
    mean = (usual + relevant) / 2
    first = _NORMAL.inv_cdf(1 - ALPHA / comparisons / 2) * sqrt(2 * mean * (1 - mean))
    second = _NORMAL.inv_cdf(POWER) * sqrt(usual * (1 - usual) + relevant * (1 - relevant))
    return max(SMALLEST_GROUP, int(((first + second) / (usual - relevant)) ** 2) + 1)


def _choose(n, k):
    return lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1)


def exact_test(hits, size, other_hits, other_size):
    """Zweiseitiger exakter Test nach Fisher, auch bei seltenen Ereignissen gültig."""
    total, both = size + other_size, hits + other_hits
    chance = lambda k: _choose(size, k) + _choose(other_size, both - k) - _choose(total, both)
    observed = chance(hits)
    return min(1.0, sum(exp(value) for k in range(max(0, both - other_size), min(both, size) + 1) if (value := chance(k)) <= observed + 1e-9))


def _wilson(hits, size, z):
    share, square = hits / size, z * z / size
    middle, spread = share + square / 2, z * sqrt(share * (1 - share) / size + square / (4 * size))
    return max(0.0, (middle - spread) / (1 + square)), min(1.0, (middle + spread) / (1 + square))


def difference(hits, size, other_hits, other_size, level):
    """Unterschied der Anteile mit Bandbreite nach Newcombe."""
    z = _NORMAL.inv_cdf(1 - level / 2)
    share, other = hits / size, other_hits / other_size
    (low, high), (other_low, other_high) = _wilson(hits, size, z), _wilson(other_hits, other_size, z)
    gap = share - other
    return gap, gap - sqrt((share - low) ** 2 + (other_high - other) ** 2), gap + sqrt((high - share) ** 2 + (other - other_low) ** 2)


def uneven(sizes):
    """Ob die Gruppen stärker abweichen, als es eine gleiche Zuteilung erklärt."""
    expected = sum(sizes) / len(sizes)
    if not expected:
        return False
    # Je Gruppe gegen den Rest, für die Zahl der Gruppen korrigiert.
    share = 1 / len(sizes)
    spread = sqrt(sum(sizes) * share * (1 - share))
    return any(2 * (1 - _NORMAL.cdf(abs(size - expected) / spread)) < UNEVEN / len(sizes) for size in sizes)


def evaluate(groups, standard, primary, secondary, needed):
    """``groups``: Variante → {assigned, viewed, hits: {Kennzahl: Kunden}}. Der Befund stützt sich nur auf die Hauptkennzahl."""
    others = [code for code in groups if code != standard]
    comparisons = []
    for metric in (primary, *secondary):
        level = ALPHA / len(others) / (1 if metric == primary else len(secondary))
        for code in others:
            own, base = groups[code], groups[standard]
            if not own["assigned"] or not base["assigned"]:
                continue
            numbers = own["hits"][metric], own["assigned"], base["hits"][metric], base["assigned"]
            gap, low, high = difference(*numbers, level)
            chance = exact_test(*numbers)
            comparisons.append({"metric": metric, "primary": metric == primary, "variant": code, "difference": round(gap, 6), "low": round(low, 6), "high": round(high, 6),
                                "p": round(chance, 6), "level": level, "clear": chance < level})
    sizes = [group["assigned"] for group in groups.values()]
    if uneven(sizes):
        finding = "uneven"
    elif min(sizes) < needed:
        finding = "too_small"
    else:
        finding = "effect" if any(item["clear"] for item in comparisons if item["primary"]) else "no_effect"
    return {"rule": VERSION, "finding": finding, "needed_group": needed, "groups": groups, "comparisons": comparisons}
