"""Sperren zwischen Prozessen und Threads. Sie enden auch mit einem Absturz."""
import sqlite3
from contextlib import closing, contextmanager

from ..database.paths import legal_path


@contextmanager
def alone(name):
    """Nur einer arbeitet unter diesem Namen. Liefert, ob die Sperre frei war."""
    path = legal_path().with_name(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=0, isolation_level=None)) as db:
        try:
            db.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError:
            yield False
            return
        yield True


class Busy(RuntimeError):
    """Beim selben Anbieter läuft schon ein Abruf."""


@contextmanager
def provider(source):
    """Je Anbieter läuft höchstens ein Abruf, egal ob Webapp, Server oder Befehlszeile ihn starten."""
    with alone(f"legal-provider-{source}.lock") as free:
        if not free:
            raise Busy("Bei diesem Anbieter läuft schon ein Abruf.")
        yield
