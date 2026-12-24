"""Versicherungsjahre eines Vertrags."""
from datetime import date


def one_year_later(start):
    try:
        return start.replace(year=start.year + 1)
    except ValueError:  # 29. Februar
        return date(start.year + 1, 3, 1)


def year_end_from(start, earliest):
    """Erstes Ende eines Versicherungsjahres, das nicht vor ``earliest`` liegt."""
    end = one_year_later(start)
    while end < earliest:
        end = one_year_later(end)
    return end
