"""Verbindungen zum Vertragsbestand. Das Schema wird versioniert migriert."""
import json
import sqlite3
from pathlib import Path

from .paths import contracts_path


def connect(path=None):
    from .migrations.runner import migrate  # Migrationen verwenden Fachmodule.

    path = Path(path) if path else contracts_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    migrate(db, path)
    return db


def open_store(path=None):
    return connect(path)


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)
