"""Dateianhänge zu Schäden und Anliegen: Annahme, Prüfergebnis und Sicht. Den Inhalt hält ``files``."""
import hashlib
import json
import unicodedata
from uuid import uuid4

from . import file_checks, files
from ...database.clock import business_day

MAX_BYTES = 5_000_000
MAX_FILES = 20  # je Seite und Schaden oder Anliegen
MAX_NAME = 120
STATES = {"pending": "Wird geprüft", "released": "Geprüft", "blocked": "Nicht angenommen"}
WRONG_TYPE = "Erlaubt sind PDF, JPEG und PNG."


class UnknownFile(ValueError):
    pass


class DamagedFile(Exception):
    """Der Inhalt fehlt oder passt nicht zu seiner Prüfsumme."""


def _insert(db, table, values, recorded):
    values = {**values, "recorded_at": recorded, "effective_at": business_day(recorded)}
    db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))


def _name(value):
    """Anzeigename ohne Pfad und Steuerzeichen. Für den Abruf entsteht immer ein eigener Name."""
    value = unicodedata.normalize("NFC", value).replace("\\", "/").rpartition("/")[2] if isinstance(value, str) else ""
    value = " ".join("".join(c for c in value if unicodedata.category(c)[0] != "C").split())
    if not value:
        raise ValueError("Der Dateiname fehlt.")
    stem, dot, ending = value.rpartition(".")
    return value if len(value) <= MAX_NAME else f"{stem[:MAX_NAME - len(ending) - 1]}{dot}{ending}"[:MAX_NAME]


def read(name, data):
    """Prüft Name, Größe und Typ vor dem Speichern."""
    if not data or len(data) > MAX_BYTES:
        raise ValueError(f"Eine Datei darf höchstens {MAX_BYTES // 1_000_000} MB groß und nicht leer sein.")
    kind = file_checks.media_type(data)
    if kind is None:
        raise ValueError(WRONG_TYPE)
    return {"file_name": _name(name), "media_type": kind, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def add(db, target, details, data, customer_id, sender, actor, recorded):
    """Legt Eintrag und Inhalt ab. ``target`` nennt Schaden oder Anliegen. Scheitert die Transaktion, ist ``files.discard`` nötig."""
    column, value = target
    # Nur eigene Dateien zählen. Der Kunde soll aus einer Meldung nicht auf interne Dateien schließen können.
    known = db.execute(f"SELECT sha256 FROM attachments WHERE {column} = ? AND sender = ?", (value, sender)).fetchall()
    if len(known) >= MAX_FILES:
        raise ValueError(f"Hier sind höchstens {MAX_FILES} Dateien möglich.")
    if any(row["sha256"] == details["sha256"] for row in known):
        raise ValueError("Diese Datei ist hier bereits gespeichert.")
    file_id = str(uuid4())
    _insert(db, "attachments", {"id": file_id, "customer_id": customer_id, column: value, "sender": sender, **details,
                                "ruleset": file_checks.RULESET, "recorded_by": actor}, recorded)
    files.save(file_id, data)
    return file_id


_VIEW = """SELECT a.*, c.outcome, c.reason, c.scanner, c.recorded_at AS checked_at
    FROM attachments a LEFT JOIN attachment_checks c ON c.attachment_id = a.id"""


def _described(row):
    state = row["outcome"] or "pending"
    return dict(row, state=state, state_label=STATES[state])


def find(db, file_id):
    row = db.execute(f"{_VIEW} WHERE a.id = ?", (file_id,)).fetchone() if isinstance(file_id, str) else None
    if row is None:
        raise UnknownFile("Datei nicht gefunden.")
    return _described(row)


def listed(db, column, value):
    return [_described(row) for row in db.execute(f"{_VIEW} WHERE a.{column} = ? ORDER BY a.recorded_at, a.id", (value,))]


def pending(db):
    return [row[0] for row in db.execute(f"{_VIEW} WHERE c.attachment_id IS NULL ORDER BY a.recorded_at, a.id")]


def finish(db, file_id, outcome, reason, scanner, recorded):
    """Hält das Ergebnis fest. Bei gleichzeitigen Prüfungen gilt die erste."""
    if not db.execute("SELECT 1 FROM attachment_checks WHERE attachment_id = ?", (file_id,)).fetchone():
        _insert(db, "attachment_checks", {"attachment_id": file_id, "outcome": outcome, "reason": reason, "scanner": scanner,
                                          "ruleset": file_checks.RULESET}, recorded)


def content(item):
    """Inhalt, wie er angenommen wurde."""
    try:
        data = files.load(item["id"])
    except FileNotFoundError:
        raise DamagedFile("Die Datei ist nicht mehr vorhanden.") from None
    if hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise DamagedFile("Die Datei passt nicht zu ihrer Prüfsumme und wird nicht ausgegeben.")
    return data


_PUBLIC = ("id", "file_name", "media_type", "size", "sender", "recorded_at", "state", "state_label", "reason")


def view(item, internal=False):
    """Kunden sehen weder die erfassende Person noch den Virenscanner."""
    return {key: item[key] for key in (*_PUBLIC, *(("recorded_by", "scanner") if internal else ()))}


def download_name(item):
    return f"anhang-{business_day(item['recorded_at'])}-{item['id'][:8]}.{file_checks.extension(item['media_type'])}"


def discard_unneeded(db, erased_hash):
    """Entfernt Inhalte gelöschter und beanstandeter Einträge."""
    for row in db.execute(f"{_VIEW} WHERE a.sha256 = ? OR c.outcome = 'blocked'", (erased_hash,)).fetchall():
        files.discard(row["id"])
    for row in db.execute("SELECT file_id FROM online_death_report_files WHERE sha256 = ?", (erased_hash,)).fetchall():
        files.discard(row[0])


def unknown(db, names):
    """Abgelegte Dateien ohne Eintrag, etwa nach einem Absturz während des Speicherns."""
    wanted = json.dumps(names)
    known = {row[0] for row in db.execute("""SELECT id FROM attachments WHERE id IN (SELECT value FROM json_each(?))
        UNION SELECT file_id FROM online_death_report_files WHERE file_id IN (SELECT value FROM json_each(?))""", (wanted, wanted))}
    return [name for name in names if name not in known]
