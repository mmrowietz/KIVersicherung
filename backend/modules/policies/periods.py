"""Versicherungsjahre eines Vertrags."""
from datetime import date


def one_year_later(start):
    try:
        return start.replace(year=start.year + 1)
    except ValueError:  # 29. Februar
        return date(start.year + 1, 3, 1)


def year_end_from(start, earliest, term_starts=()):
    """Erstes Ende eines Versicherungsjahres, das nicht vor ``earliest`` liegt.

    ``term_starts`` sind Verlängerungstage. Dort endet das Versicherungsjahr und beginnt neu.
    """
    end = start
    while end == start or end < earliest:
        end = min([one_year_later(end), *(day for day in term_starts if day > end)])
    return end
