"""Ablage der Dateianhänge neben den Datenbanken. Zielsystem ist ein Objektspeicher, siehe ``docs/betrieb/dateianhaenge.md``.

Der Rest der Anwendung kennt nur diese vier Funktionen. Der Name einer Datei ist die Kennung ihres Eintrags.
"""
import os
from pathlib import Path

from ...database.paths import data_dir


def _folder():
    return data_dir() / "anhaenge"


def save(file_id, data):
    """Schreibt vollständig oder gar nicht. Eine vorhandene Datei wird nie überschrieben."""
    folder = _folder()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    part = folder / f"{file_id}.part"
    try:
        with open(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.link(part, folder / file_id)
    finally:
        part.unlink(missing_ok=True)


def load(file_id):
    return (_folder() / file_id).read_bytes()


def discard(file_id):
    (_folder() / file_id).unlink(missing_ok=True)


def older_than(moment):
    """Kennungen aller Dateien, die vor diesem Zeitpunkt (Sekunden seit 1970) abgelegt wurden."""
    folder = _folder()
    return [Path(entry.path).name for entry in os.scandir(folder) if entry.is_file(follow_symlinks=False) and entry.stat().st_mtime < moment
            ] if folder.is_dir() else []
