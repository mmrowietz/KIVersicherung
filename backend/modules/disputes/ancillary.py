"""Verzugszinsen, Gerichtsgebühr und Verjährung einer Forderung gegen einen Verbraucher. Reine Berechnung ohne Datenbank.

Stand der Zahlen und Quellen: ``docs/schaden/eigene-klagen.md``. Die Berechnung ist vorsichtig: Im Zweifel beginnen Zinsen später und endet die Verjährung früher.
"""
import calendar
from bisect import bisect_right
from datetime import date, timedelta
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

VERSION = "ancillary-demo-v1"
SURCHARGE = Decimal("5")   # § 288 Abs. 1 BGB, Prozentpunkte über dem Basiszinssatz
YEARS, TITLE_YEARS = 3, 30  # §§ 195, 197 Abs. 1 Nr. 3 BGB
AFTERMATH_MONTHS = 6       # § 204 Abs. 2 BGB
WARN_DAYS = 180
CENT = Decimal("0.01")

# Basiszinssatz nach § 247 BGB, je Halbjahr bekannt gegeben von der Deutschen Bundesbank. Eine neue Zeile je Halbjahr genügt.
BASE_RATES = (
    ("2013-01-01", "-0.13"), ("2013-07-01", "-0.38"), ("2014-01-01", "-0.63"), ("2014-07-01", "-0.73"), ("2015-01-01", "-0.83"), ("2016-07-01", "-0.88"),
    ("2023-01-01", "1.62"), ("2023-07-01", "3.12"), ("2024-01-01", "3.62"), ("2024-07-01", "3.37"), ("2025-01-01", "2.27"), ("2025-07-01", "1.27"),
    ("2026-07-01", "1.52"), ("2027-01-01", "2.02"))
KNOWN_UNTIL = "2027-06-30"

# § 34 GKG in der Fassung ab 1. Juni 2025: bis zu diesem Wert je angefangenem Schritt so viel mehr.
FEES_SINCE = "2025-06-01"
_FIRST, _FIRST_FEE = 500, Decimal("40.00")
_STEPS = ((2_000, 500, "21.00"), (10_000, 1_000, "22.50"), (25_000, 3_000, "30.50"), (50_000, 5_000, "40.50"), (200_000, 15_000, "140.00"),
          (500_000, 30_000, "210.00"), (None, 50_000, "210.00"))
ORDER_MINIMUM = Decimal("38.00")  # Nr. 1100 KV GKG
FACTORS = {"payment_order": Decimal("0.5"), "recovery": Decimal("3")}  # Nr. 1100 und 1210 KV GKG


def _cents(value):
    return value.quantize(CENT, ROUND_HALF_UP)


def rate_on(day):
    """Zinssatz im Jahr für diesen Tag."""
    position = bisect_right([start for start, _ in BASE_RATES], day)
    if not position:
        raise ValueError(f"Für den {day} ist kein Basiszinssatz hinterlegt.")
    return Decimal(BASE_RATES[position - 1][1]) + SURCHARGE


def interest(balances, start, until):
    """Taggenaue Zinsen vom ersten Verzugstag bis einschließlich ``until``.

    ``balances`` nennt ab welchem Tag welcher Betrag offen ist, aufsteigend. Zinsen werden nicht verzinst (§ 289 BGB).
    """
    if start is None or start > until:
        return Decimal("0.00")
    end = str(date.fromisoformat(until) + timedelta(days=1))
    years = range(int(start[:4]) + 1, int(end[:4]) + 1)
    marks = sorted({start, end, *(day for day, _ in balances), *(day for day, _ in BASE_RATES), *(f"{year}-01-01" for year in years)})
    marks = [mark for mark in marks if start <= mark <= end]
    result = Decimal(0)
    for begin, stop in zip(marks, marks[1:]):
        amount = next((Decimal(value) for day, value in reversed(balances) if day <= begin), Decimal(0))
        days = (date.fromisoformat(stop) - date.fromisoformat(begin)).days
        result += amount * rate_on(begin) / 100 * days / (366 if calendar.isleap(date.fromisoformat(begin).year) else 365)
    return _cents(result)


def fee(value):
    """Einfache Gebühr nach dem Streitwert. Zinsen und Kosten zählen nicht mit (§ 43 Abs. 1 GKG)."""
    value = Decimal(value)
    if value <= 0:
        raise ValueError("Der Streitwert muss positiv sein.")
    result, reached = _FIRST_FEE, _FIRST
    for limit, step, more in _STEPS:
        if value <= reached:
            break
        top = value if limit is None else min(value, limit)
        result += Decimal(more) * (Decimal(top - reached) / step).to_integral_value(ROUND_CEILING)
        reached = limit
        if limit is None:
            break
    return result


def _order_fee(value):
    return max(_cents(fee(value) * FACTORS["payment_order"]), ORDER_MINIMUM)


def court_fee(route, value, former_value=None):
    """Gerichtsgebühr und Anrechnung. ``former_value`` ist der Betrag des Mahnbescheids, dem die Klage folgt."""
    if route == "payment_order":
        return _order_fee(value), Decimal("0.00")
    credit = _order_fee(min(Decimal(value), Decimal(former_value))) if former_value else Decimal("0.00")
    return _cents(fee(value) * FACTORS[route]), credit


def _later(day, years=0, months=0):
    year, month = divmod(day.year * 12 + day.month - 1 + years * 12 + months, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def limitation(arisen_on, proceedings, today):
    """Letzter Tag vor der Verjährung und ihr Stand.

    ``proceedings`` nennt je Verfahren über diese Forderung ``filed_on``, ``ended_on`` und ``title_on``. Verhandlungen, Anerkenntnis und andere Gründe,
    die den Ablauf hinausschieben, kennt die Berechnung nicht.
    """
    titles = [item["title_on"] for item in proceedings if item["title_on"]]
    if titles:
        return _state("titled", _later(date.fromisoformat(max(titles)), years=TITLE_YEARS), today)
    begin = date(date.fromisoformat(arisen_on).year + 1, 1, 1)
    last = date(begin.year + YEARS - 1, 12, 31)
    counted = begin
    for item in sorted(proceedings, key=lambda entry: entry["filed_on"]):
        filed = date.fromisoformat(item["filed_on"])
        if filed > last:
            continue
        if item["ended_on"] is None:
            return {"state": "suspended", "on": None, "warn": False}
        start, stop = max(filed, counted), _later(date.fromisoformat(item["ended_on"]), months=AFTERMATH_MONTHS)
        if stop > start:
            last, counted = last + (stop - start), stop
    return _state("running", last, today)


def _state(state, last, today):
    now = date.fromisoformat(today)
    return {"state": "expired" if last < now else state, "on": str(last), "warn": last < now + timedelta(days=WARN_DAYS)}
