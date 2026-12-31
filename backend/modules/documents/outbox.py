"""Simulierte Postablage für Schreiben mit einem Code. Der Code steht nur hier, die Datenbank kennt seinen Hashwert.

Zielsystem ist ein Druckdienstleister, siehe ``docs/vertrag/automatischer-abschluss.md``.
"""
import os

from ...database.paths import data_dir


def _file(letter_id):
    return data_dir() / "postausgang" / f"{letter_id}.txt"


def post(letter_id, content):
    target = _file(letter_id)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        file.write(content)


def discard(letter_id):
    _file(letter_id).unlink(missing_ok=True)
