"""Alter aus dem Geburtsdatum zum jeweiligen Wirksamkeitsdatum."""
from datetime import date

from ...database import clock


def parse_birth_date(value):
    try:
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError
        born = date.fromisoformat(value)
    except ValueError:
        raise ValueError("Ein Geburtsdatum im Format JJJJ-MM-TT wird benötigt.") from None
    if value > clock.today():
        raise ValueError("Das Geburtsdatum liegt in der Zukunft.")
    return born


def age_on(birth_date, on):
    born, day = parse_birth_date(birth_date), date.fromisoformat(on)
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def with_age(inputs, on):
    """Tarifeingaben für eine neue Berechnung. Ein mitgeschicktes Alter wird ersetzt."""
    if not isinstance(inputs, dict):
        raise ValueError("Ein Eingabeobjekt wird benötigt.")
    born = inputs.get("birth_date")
    return dict(inputs, age=age_on(born, on) if born is not None else age_on("", on))
