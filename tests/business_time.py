"""Fachlicher Tag für Tests, unabhängig von der Zeitzone des Rechners und von einer gestellten Uhr."""
from datetime import date, datetime, timezone

from backend.database.clock import business_day


def today():
    return date.fromisoformat(business_day(datetime.now(timezone.utc).isoformat()))
