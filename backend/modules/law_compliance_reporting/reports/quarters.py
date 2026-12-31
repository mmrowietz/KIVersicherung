"""Quartale als Berichtszeitraum, zum Beispiel ``2026-Q4``."""
import re
from dataclasses import dataclass
from datetime import date

from ....database.clock import day_start

_CODE = re.compile(r"(20[0-9]{2})-Q([1-4])")


@dataclass(frozen=True, order=True)
class Quarter:
    year: int
    number: int

    @property
    def code(self):
        return f"{self.year}-Q{self.number}"

    @property
    def label(self):
        return f"{self.number}. Quartal {self.year}"

    @property
    def start(self):
        return date(self.year, 3 * self.number - 2, 1).isoformat()

    @property
    def end(self):
        """Erster Tag nach dem Quartal."""
        return self.next().start

    def next(self):
        return Quarter(self.year + 1, 1) if self.number == 4 else Quarter(self.year, self.number + 1)

    def previous(self):
        return Quarter(self.year - 1, 4) if self.number == 1 else Quarter(self.year, self.number - 1)

    def span(self, known_at):
        """Grenzen für Abfragen: fachliche Tage, Zeitstempel und Kenntnisstand. Das Ende gehört nicht mehr dazu."""
        return {"start": self.start, "end": self.end, "start_stamp": day_start(self.start), "end_stamp": day_start(self.end), "known": known_at}


def parse(value):
    found = _CODE.fullmatch(value) if isinstance(value, str) else None
    if not found:
        raise ValueError("Bitte ein Quartal im Format JJJJ-Q1 bis JJJJ-Q4 angeben.")
    return Quarter(int(found[1]), int(found[2]))


def of_day(day):
    day = date.fromisoformat(day)
    return Quarter(day.year, (day.month + 2) // 3)


def between(first, last):
    """Alle Quartale von ``first`` bis ``last``, beide eingeschlossen."""
    result = []
    while first <= last:
        result.append(first)
        first = first.next()
    return result
