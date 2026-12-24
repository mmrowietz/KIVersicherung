"""Erweitert vorhandene lokale Datenbanken vor dem Start der Webapp."""
from contextlib import closing

from ..calculation_history import migrate_existing
from ..paths import contracts_path
from ..store import open_store


def migrate_existing_databases():
    if contracts_path().is_file():
        with closing(open_store()):
            pass
    migrate_existing()
