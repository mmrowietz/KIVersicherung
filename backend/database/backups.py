"""Dateien der Sicherungen: erstellen, prüfen, wiederherstellen und nach Ablauf löschen, siehe docs/betrieb/it-betrieb.md.

Jede Sicherung ist ein Ordner mit gepackten Kopien und ``inhalt.json``. Sie lässt sich ohne die Datenbank der Anwendung
wiederherstellen. Zielsystem ist ein verschlüsselter Speicher an einem anderen Ort.
"""
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tarfile
import tempfile
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .paths import DATABASES, backup_dir, data_dir

MANIFEST, ATTACHMENTS = "inhalt.json", "anhaenge"
_NAME = re.compile(r"\d{8}T\d{12}")
PLACES = {"inside": "im Datenordner selbst, nicht getrennt", "same_disk": "eigener Ordner auf demselben Datenträger", "separate": "anderer Datenträger"}


class BackupError(RuntimeError):
    """Die Sicherung ist nicht möglich oder unvollständig."""


def place():
    """Wie gut der Ort vom Bestand getrennt ist."""
    root, data = backup_dir().resolve(), data_dir().resolve()
    if root == data or data in root.parents:
        code = "inside"
    else:
        existing = next(path for path in (root, *root.parents) if path.exists())
        code = "same_disk" if data.exists() and existing.stat().st_dev == data.stat().st_dev else "separate"
    return {"code": code, "label": PLACES[code]}


def _private(path):
    """Neue Datei, die nur der Besitzer lesen kann."""
    return os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb")


def _digest(path):
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _counts(db):
    tables = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    return {name: db.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0] for name in tables}


def _pack(plain, packed):
    with open(plain, "rb") as source, _private(packed) as target, gzip.GzipFile(fileobj=target, mode="wb", compresslevel=1, mtime=0) as archive:
        shutil.copyfileobj(source, archive, 1 << 20)


def _save_database(source, folder):
    """Kopie und Zählung stammen aus derselben Lesetransaktion, spätere Schreibvorgänge verfälschen den Vergleich nicht."""
    plain = folder / source.name
    _private(plain).close()
    with closing(sqlite3.connect(source, timeout=30, isolation_level=None)) as db:
        db.execute("BEGIN")
        counts = _counts(db)
        with closing(sqlite3.connect(plain)) as copy:
            db.backup(copy)
        db.execute("COMMIT")
    packed = folder / f"{source.name}.gz"
    _pack(plain, packed)
    entry = {"name": source.name, "file": packed.name, "bytes": packed.stat().st_size, "packed_sha256": _digest(packed), "sha256": _digest(plain), "tables": counts}
    plain.unlink()
    return entry


def _attachments(folder):
    return sorted(path for path in folder.iterdir() if path.is_file() and not path.is_symlink() and path.suffix != ".part") if folder.is_dir() else []


def _save_attachments(folder):
    files = _attachments(data_dir() / ATTACHMENTS)
    if not files:
        return []
    packed, contents = folder / f"{ATTACHMENTS}.tar.gz", {}
    with _private(packed) as target, tarfile.open(fileobj=target, mode="w:gz", compresslevel=1) as archive:
        for path in files:
            try:
                digest = _digest(path)
                archive.add(path, arcname=path.name, recursive=False)
            except FileNotFoundError:
                continue  # Während der Sicherung gelöscht
            contents[path.name] = digest
    return [{"name": ATTACHMENTS, "file": packed.name, "bytes": packed.stat().st_size, "packed_sha256": _digest(packed), "files": contents}]


def _clear_leftovers(root):
    """Ein Absturz kann ungepackte Kopien hinterlassen. Nach einem Tag arbeitet daran niemand mehr."""
    for path in (*root.glob(".teil-*"), *root.glob(".probe-*")):
        if path.is_dir() and not path.is_symlink() and path.stat().st_mtime < time.time() - 86400:
            shutil.rmtree(path, ignore_errors=True)


def create(contracts=None):
    """Sichert alle vorhandenen Datenbanken und Anhänge. Liefert Name und Inhalt, erst danach ist der Ordner sichtbar."""
    sources = [Path(contracts) if contracts and index == 0 else locate() for index, (locate, _) in enumerate(DATABASES)]
    sources = [path for path in sources if path.is_file()]
    root = backup_dir()
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    _clear_leftovers(root)
    needed = 2 * sum(path.stat().st_size for path in (*sources, *_attachments(data_dir() / ATTACHMENTS)))
    if shutil.disk_usage(root).free < needed:
        raise BackupError("Am Ort der Sicherungen ist zu wenig Speicher frei.")
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    part = Path(tempfile.mkdtemp(prefix=".teil-", dir=root))
    try:
        entries = [_save_database(path, part) for path in sources] + _save_attachments(part)
        content = {"created_at": name, "entries": entries}
        with _private(part / MANIFEST) as file:
            file.write(json.dumps(content, ensure_ascii=False, indent=1, sort_keys=True).encode())
        part.rename(root / name)
    except BaseException:
        shutil.rmtree(part, ignore_errors=True)
        raise
    return name, entries


def names():
    """Vorhandene vollständige Sicherungen, neueste zuerst."""
    root = backup_dir()
    return sorted((path.name for path in root.iterdir() if _NAME.fullmatch(path.name) and not path.is_symlink() and (path / MANIFEST).is_file()), reverse=True) if root.is_dir() else []


def _folder(name):
    if name not in names():
        raise BackupError("Diese Sicherung ist nicht vorhanden.")
    return backup_dir() / name


def _unpack(folder, entry, target):
    packed = folder / entry["file"]
    if not packed.is_file() or _digest(packed) != entry["packed_sha256"]:
        raise BackupError(f"{entry['file']} fehlt oder ist beschädigt.")
    if "files" not in entry:
        plain = target / entry["name"]
        with gzip.open(packed) as source, _private(plain) as file:
            shutil.copyfileobj(source, file, 1 << 20)
        return
    (target / entry["name"]).mkdir(mode=0o700)
    with tarfile.open(packed) as archive:
        for member in archive:
            if not member.isfile() or member.name not in entry["files"]:
                raise BackupError(f"{entry['file']} enthält eine unerwartete Datei.")
            with _private(target / entry["name"] / member.name) as file:
                shutil.copyfileobj(archive.extractfile(member), file)


def _compare(entry, target):
    """Abweichungen der wiederhergestellten Daten von dem, was bei der Sicherung gezählt wurde."""
    path = target / entry["name"]
    if "files" in entry:
        return [] if {file.name: _digest(file) for file in path.iterdir()} == entry["files"] else ["Die Anhänge weichen ab."]
    if _digest(path) != entry["sha256"]:
        return [f"{entry['name']}: Der Inhalt weicht ab."]
    with closing(sqlite3.connect(path)) as db:
        if (state := db.execute("PRAGMA integrity_check(1)").fetchone()[0]) != "ok":
            return [f"{entry['name']}: {state}"]
        found = _counts(db)
    return [f"{entry['name']}: Tabelle {table} enthält {found.get(table)} statt {count} Einträge." for table, count in entry["tables"].items() if found.get(table) != count]


def restore(name, target):
    """Stellt in einen neuen oder leeren Ordner wieder her und vergleicht. Vorhandene Dateien werden nie überschrieben. Liefert Abweichungen."""
    folder, target = _folder(name), Path(target)
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        raise BackupError("Der Zielordner muss neu oder leer sein.")
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        content = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
        problems = []
        for entry in content["entries"]:
            _unpack(folder, entry, target)
            problems += _compare(entry, target)
    except (OSError, EOFError, ValueError, KeyError, tarfile.TarError, sqlite3.DatabaseError) as error:
        raise BackupError(f"Die Sicherung ist nicht lesbar: {type(error).__name__}.") from error
    return problems


def rehearse(name):
    """Stellt zur Probe in einen vorläufigen Ordner wieder her, der danach verschwindet. Liefert Abweichungen."""
    with tempfile.TemporaryDirectory(prefix=".probe-", dir=backup_dir()) as target:
        try:
            return restore(name, target)
        except BackupError as error:
            return [str(error)]


def remove(name):
    """Löscht eine Sicherung. Fehlt sie schon, geschieht nichts."""
    if name in names():
        shutil.rmtree(backup_dir() / name)
