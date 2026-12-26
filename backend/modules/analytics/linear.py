"""Kleinste Quadrate ohne Fremdbibliothek, für wenige Spalten."""
from math import sqrt
from statistics import NormalDist

_TINY = 1e-9


def reduced(rows):
    """Zeilenstufenform und Spalten mit führender Eins."""
    rows, pivots = [list(map(float, row)) for row in rows], []
    for column in range(len(rows[0]) if rows else 0):
        best = max(range(len(pivots), len(rows)), key=lambda i: abs(rows[i][column]), default=None)
        if best is None or abs(rows[best][column]) < _TINY:
            continue
        place = len(pivots)
        rows[place], rows[best] = rows[best], rows[place]
        lead = rows[place][column]
        rows[place] = [value / lead for value in rows[place]]
        for i, row in enumerate(rows):
            if i != place and abs(row[column]) > _TINY:
                factor = row[column]
                rows[i] = [value - factor * other for value, other in zip(row, rows[place])]
        pivots.append(column)
    return rows[:len(pivots)], pivots


def dependent(rows):
    """Spalten, deren Beitrag sich aus den Daten nicht eindeutig bestimmen lässt, und Spalten für die Rechnung."""
    form, pivots = reduced(rows)
    width = len(rows[0]) if rows else 0
    free = [column for column in range(width) if column not in pivots]
    unclear = set(free) | {pivot for row, pivot in zip(form, pivots) if any(abs(row[column]) > _TINY for column in free)}
    return unclear, pivots


def fit(rows, values):
    """Koeffizienten, Kehrmatrix-Diagonale und Residuen. Die Spalten müssen unabhängig sein."""
    width = len(rows[0])
    normal = [[sum(row[i] * row[j] for row in rows) for j in range(width)] + [sum(row[i] * y for row, y in zip(rows, values))]
              + [float(i == j) for j in range(width)] for i in range(width)]
    solved, pivots = reduced(normal)
    if pivots[:width] != list(range(width)):
        raise ValueError("Die Angaben reichen für diese Rechnung nicht aus.")
    factors = [row[width] for row in solved]
    left = [y - sum(a * b for a, b in zip(row, factors)) for row, y in zip(rows, values)]
    return factors, [solved[i][width + 1 + i] for i in range(width)], left


def t_quantile(share, freedom):
    """Quantil der t-Verteilung nach Cornish und Fisher, ab drei Freiheitsgraden ausreichend genau."""
    z = NormalDist().inv_cdf(share)
    return (z + (z ** 3 + z) / (4 * freedom) + (5 * z ** 5 + 16 * z ** 3 + 3 * z) / (96 * freedom ** 2)
            + (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / (384 * freedom ** 3))


def spread(residuals, freedom):
    return sqrt(sum(value ** 2 for value in residuals) / freedom)
