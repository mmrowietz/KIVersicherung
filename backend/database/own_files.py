"""Eigene SQLite-Dateien neben dem Vertragsbestand: Schema fortschreiben, schreiben und lesen."""
import sqlite3
from contextlib import closing, contextmanager


def statements(script):
    """``executescript`` würde die Transaktion beenden."""
    pending = ""
    for line in script.splitlines(keepends=True):
        pending += line
        if sqlite3.complete_statement(pending):
            yield pending
            pending = ""


def immutable(tables, message):
    """Trigger, die jede Änderung und Löschung gespeicherter Zeilen verhindern."""
    return "".join(f"""
CREATE TRIGGER {table}_no_{action} BEFORE {action.upper()} ON {table}
BEGIN SELECT RAISE(ABORT, '{message}'); END;""" for table in tables for action in ("update", "delete"))


class OwnDatabase:
    def __init__(self, path, migrations, name):
        self.path, self.migrations, self.name = path, migrations, name

    def _migrate(self, db):
        if db.execute("PRAGMA user_version").fetchone()[0] == len(self.migrations):
            return
        # Zwei Prozesse können gleichzeitig starten, daher zählt der Stand erst mit der Schreibsperre.
        db.execute("BEGIN IMMEDIATE")
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > len(self.migrations):
                raise RuntimeError(f"{self.name} stammt aus einer neueren Programmversion.")
            for number, script in enumerate(self.migrations[version:], version + 1):
                for statement in statements(script):
                    db.execute(statement)
                db.execute(f"PRAGMA user_version = {number}")
            db.commit()
        except BaseException:
            db.rollback()
            raise

    @contextmanager
    def writing(self):
        path = self.path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=10, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("PRAGMA secure_delete = ON")
            self._migrate(db)
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise

    @contextmanager
    def reading(self):
        """Ohne ersten Eintrag gibt es keine Datei, dann ist der Bestand leer. Lesen legt keine an."""
        path = self.path()
        if not path.is_file():
            yield None
            return
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=10, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            if not db.execute("PRAGMA user_version").fetchone()[0]:  # Ein anderer Prozess legt sie gerade an.
                yield None
                return
            self._migrate(db)
            db.execute("PRAGMA query_only = ON")
            db.execute("BEGIN")  # Alle Abfragen sehen denselben Stand
            yield db
