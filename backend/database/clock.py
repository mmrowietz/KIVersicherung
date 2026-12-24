"""Zeitquellen und Prüfung von Datumsangaben."""
from datetime import date, datetime, timezone


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def effective_date(value):
    try:
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError
    except ValueError:
        raise ValueError("Ein Datum im Format JJJJ-MM-TT wird benötigt.") from None
    return value


def recorded_cutoff(value):
    if value is None:
        return utc_now()
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise ValueError
        return stamp.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, TypeError):
        raise ValueError("Der Kenntniszeitpunkt benötigt eine Zeitzone.") from None
