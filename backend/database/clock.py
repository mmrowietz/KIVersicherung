"""Zeitquellen und Prüfung von Datumsangaben.

Zeitstempel der technischen Gültigkeit sind UTC. Ein fachlicher Tag ist der Kalendertag in Deutschland, unabhängig von
der Zeitzone des Servers. Er wird nur hier aus einem Zeitstempel abgeleitet, nie mit ``[:10]`` oder ``date.today()``.
"""
from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

BUSINESS_ZONE = ZoneInfo("Europe/Berlin")


def _utc_stamp(moment):
    return moment.astimezone(timezone.utc).isoformat(timespec="microseconds")


def utc_now():
    return _utc_stamp(datetime.now(timezone.utc))


def business_day(stamp):
    """Fachlicher Tag eines Zeitstempels, zum Beispiel 2026-01-02 für 2026-01-01T23:30:00+00:00."""
    moment = datetime.fromisoformat(stamp)
    if moment.tzinfo is None:
        raise ValueError("Der Zeitstempel benötigt eine Zeitzone.")
    return moment.astimezone(BUSINESS_ZONE).date().isoformat()


def today():
    """Heutiger fachlicher Tag."""
    return business_day(utc_now())


def day_start(day):
    """Beginn eines fachlichen Tages als UTC-Zeitstempel, für Vergleiche mit gespeicherten Zeitstempeln."""
    return _utc_stamp(datetime.combine(date.fromisoformat(day), time(), BUSINESS_ZONE))


def effective_date(value):
    try:
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError
    except ValueError:
        raise ValueError("Ein Datum im Format JJJJ-MM-TT wird benötigt.") from None
    return value


def local_moment(value):
    """Zeitstempel zu einer deutschen Ortszeit auf die Minute, etwa 2026-01-01T09:30 aus einem Eingabefeld."""
    try:
        moment = datetime.strptime(value, "%Y-%m-%dT%H:%M")
    except (ValueError, TypeError):
        raise ValueError("Ein Zeitpunkt im Format JJJJ-MM-TTThh:mm wird benötigt.") from None
    return _utc_stamp(moment.replace(tzinfo=BUSINESS_ZONE))


def recorded_cutoff(value):
    if value is None:
        return utc_now()
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise ValueError
        return _utc_stamp(stamp)
    except (ValueError, TypeError):
        raise ValueError("Der Kenntniszeitpunkt benötigt eine Zeitzone.") from None
