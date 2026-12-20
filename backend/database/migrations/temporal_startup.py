"""Erweitert vorhandene lokale Datenbanken vor dem Start der Webapp."""
from contextlib import closing

from ...automation.store import DEFAULT_PATH
from ..applications import open_store
from ..calculation_history import migrate_existing


def migrate_existing_databases():
    if DEFAULT_PATH.is_file():
        with closing(open_store(DEFAULT_PATH)):
            pass
    migrate_existing()
