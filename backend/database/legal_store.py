"""Rechtsdatenbank: Fassungen im amtlichen Wortlaut. Gespeicherte Fassungen werden nie geändert.

Eine Fassung eines Rechtsakts verweist auf die Fassungen ihrer Vorschriften. Unveränderte Vorschriften werden geteilt.
``valid_from`` ist die fachliche Gültigkeit, ``recorded_at`` der Kenntnisstand.
"""
import sqlite3
from contextlib import closing, contextmanager

from ..modules.law_compliance_reporting.legal import repository
from ..modules.law_compliance_reporting.legal.register import UnknownAct  # noqa: F401 - Teil der Schnittstelle
from .paths import legal_path

_IMMUTABLE = ("legal_act_versions", "legal_provision_versions", "legal_act_version_provisions", "legal_fetches")

_V1 = """
CREATE TABLE legal_acts (
    id TEXT PRIMARY KEY, source TEXT NOT NULL, reference TEXT NOT NULL, jurisdiction TEXT NOT NULL CHECK (jurisdiction IN ('DE', 'EU')),
    recorded_at TEXT NOT NULL
);
CREATE TABLE legal_act_versions (
    id INTEGER PRIMARY KEY, act_id TEXT NOT NULL REFERENCES legal_acts(id), source_version TEXT NOT NULL,
    title TEXT NOT NULL, status TEXT NOT NULL, valid_from TEXT NOT NULL,
    valid_from_basis TEXT NOT NULL CHECK (valid_from_basis IN ('source', 'observed')),
    content_hash TEXT NOT NULL, format_version TEXT NOT NULL, source_url TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX legal_act_versions_act ON legal_act_versions(act_id, valid_from, id);
CREATE TABLE legal_provision_versions (
    id INTEGER PRIMARY KEY, act_id TEXT NOT NULL REFERENCES legal_acts(id), key TEXT NOT NULL, label TEXT NOT NULL,
    title TEXT NOT NULL, text TEXT NOT NULL, note TEXT NOT NULL, content_hash TEXT NOT NULL, recorded_at TEXT NOT NULL,
    UNIQUE (act_id, key, content_hash)
);
CREATE TABLE legal_act_version_provisions (
    version_id INTEGER NOT NULL REFERENCES legal_act_versions(id), position INTEGER NOT NULL,
    provision_id INTEGER NOT NULL REFERENCES legal_provision_versions(id), PRIMARY KEY (version_id, position)
) WITHOUT ROWID;
CREATE INDEX legal_act_version_provisions_provision ON legal_act_version_provisions(provision_id);
CREATE TABLE legal_fetches (
    id INTEGER PRIMARY KEY, act_id TEXT NOT NULL REFERENCES legal_acts(id), source_version TEXT NOT NULL, started_at TEXT NOT NULL,
    recorded_at TEXT NOT NULL, result TEXT NOT NULL CHECK (result IN ('new', 'unchanged', 'failed')),
    detail TEXT NOT NULL, etag TEXT NOT NULL, format_version TEXT NOT NULL, version_id INTEGER REFERENCES legal_act_versions(id),
    CHECK ((result = 'failed') = (version_id IS NULL))
);
CREATE INDEX legal_fetches_act ON legal_fetches(act_id, source_version, id);
""" + "".join(f"""
CREATE TRIGGER {table}_no_{action} BEFORE {action.upper()} ON {table}
BEGIN SELECT RAISE(ABORT, 'Gespeicherte Rechtsquellen werden nicht geändert.'); END;""" for table in _IMMUTABLE for action in ("update", "delete"))
MIGRATIONS = (_V1,)


def _migrate(db):
    if db.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS):
        return
    # Zwei Prozesse können gleichzeitig starten, daher zählt der Stand erst mit der Schreibsperre.
    db.execute("BEGIN IMMEDIATE")
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            raise RuntimeError("Die Rechtsdatenbank stammt aus einer neueren Programmversion.")
        for number, script in enumerate(MIGRATIONS[version:], version + 1):
            for statement in _statements(script):
                db.execute(statement)
            db.execute(f"PRAGMA user_version = {number}")
        db.commit()
    except BaseException:
        db.rollback()
        raise


def _statements(script):
    """``executescript`` würde die Transaktion beenden."""
    pending = ""
    for line in script.splitlines(keepends=True):
        pending += line
        if sqlite3.complete_statement(pending):
            yield pending
            pending = ""


@contextmanager
def writing():
    path = legal_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        _migrate(db)
        db.execute("BEGIN IMMEDIATE")
        try:
            yield db
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise


@contextmanager
def reading():
    """Ohne ersten Abruf gibt es noch keine Datei, dann ist der Bestand leer. Lesen legt keine an.

    ``mode=rw`` erlaubt SQLite, einen abgebrochenen Abruf zurückzurollen. ``query_only`` verhindert Änderungen.
    """
    path = legal_path()
    if not path.is_file():
        yield None
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only = ON")
        yield db if db.execute("PRAGMA user_version").fetchone()[0] else None  # Ein anderer Prozess legt sie gerade an.


def record_success(act, source_version, parsed, **fetch):
    with writing() as db:
        return repository.record_success(db, act, source_version, parsed, **fetch)


def record_unchanged(act, source_version, **fetch):
    with writing() as db:
        repository.record_unchanged(db, act, source_version, **fetch)


def record_failure(act, source_version, detail, **fetch):
    with writing() as db:
        repository.record_failure(db, act, source_version, detail, **fetch)


def known_etag(act_id, source_version, format_version):
    with reading() as db:
        return repository.known_etag(db, act_id, source_version, format_version) if db else ""


def overview(today):
    with reading() as db:
        return repository.overview(db, today)


def act_details(act_id, today, on=None, known=None):
    with reading() as db:
        return repository.act_details(db, act_id, today, on, known)


def provision_details(act_id, key, today):
    with reading() as db:
        return repository.provision_details(db, act_id, key, today)
