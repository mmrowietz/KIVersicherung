"""Versicherungsjahre eines Vertrags."""
import calendar
from datetime import date, timedelta


def one_year_later(start):
    try:
        return start.replace(year=start.year + 1)
    except ValueError:  # 29. Februar
        return date(start.year + 1, 3, 1)


def months_later(start, months):
    """Gleicher Tag nach Monaten, sonst der letzte Tag des Monats."""
    years, month = divmod(start.month - 1 + months, 12)
    year, month = start.year + years, month + 1
    return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))


def year_end_from(start, earliest, term_starts=()):
    """Erstes Ende eines Versicherungsjahres, das nicht vor ``earliest`` liegt.

    ``term_starts`` sind Verlängerungstage. Dort endet das Versicherungsjahr und beginnt neu.
    """
    end = start
    while end == start or end < earliest:
        end = min([one_year_later(end), *(day for day in term_starts if day > end)])
    return end


def _holidays(year):
    """Bundesweite gesetzliche Feiertage. Feiertage einzelner Länder fehlen."""
    a, b, c = year % 19, year // 100, year % 100  # Ostersonntag nach dem gregorianischen Kalender
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    w = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * w) // 451
    month, day = divmod(h + w - 7 * m + 114, 31)
    easter = date(year, month, day + 1)
    fixed = ((1, 1), (5, 1), (10, 3), (12, 25), (12, 26))
    return {date(year, *item) for item in fixed} | {easter + timedelta(days=n) for n in (-2, 1, 39, 50)}


def next_working_day(day):
    """Der Tag selbst oder der nächste Werktag nach Wochenende und Feiertag (§ 193 BGB)."""
    while day.weekday() >= 5 or day in _holidays(day.year):
        day += timedelta(days=1)
    return day


def month_after_receipt(received, months=1):
    """Letzter Tag, an dem der Kunde innerhalb der Monatsfrist handeln kann. Der Tag des Zugangs zählt nicht mit."""
    return next_working_day(months_later(received, months))
