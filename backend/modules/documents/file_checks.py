"""Prüfung einer Datei vor dem ersten Öffnen: Inhalt statt Dateiendung, keine aktiven Inhalte, optional ein Virenscanner."""
import os
import re
import subprocess
import zlib

RULESET = "attachment-check-demo-v1"
SCAN_SECONDS = 120
MAX_UNPACKED = 50_000_000  # Schutz vor Dateien, die sich beim Entpacken stark vergrößern
TYPES = {"application/pdf": ("pdf", b"%PDF-"), "image/jpeg": ("jpg", b"\xff\xd8\xff"), "image/png": ("png", b"\x89PNG\r\n\x1a\n")}
_ENDINGS = {"image/jpeg": b"\xff\xd9", "image/png": b"IEND\xaeB`\x82"}
# Skripte, Programmstarts, eingebettete Dateien und Formulare mit eigener Logik. Verweise und normaler Text bleiben erlaubt.
# Kurze Namen wie /JS fehlen, sie kommen in Bilddaten zufällig vor. Ein Skript braucht immer auch /JavaScript.
_ACTIVE = re.compile(rb"/(JavaScript|Launch|EmbeddedFiles?|RichMedia|XFA|SubmitForm|ImportData|GoToE)(?![A-Za-z0-9])")
_STREAM = re.compile(rb"stream\r?\n")
ACTIVE = "Die Datei enthält aktive Inhalte wie Skripte oder eingebettete Dateien."
UNREADABLE = "Der Inhalt der Datei lässt sich nicht vollständig prüfen."
INCOMPLETE = "Die Datei ist unvollständig oder beschädigt."
FOUND = "Der Virenscanner hat die Datei beanstandet."
CLEAN = "Keine Beanstandung"


class CheckUnavailable(Exception):
    """Der eingerichtete Virenscanner antwortet nicht. Die Datei bleibt bis zur Wiederholung gesperrt."""


def media_type(data):
    """Dateityp nach dem Inhalt oder ``None``. Name und Angabe des Absenders zählen nicht."""
    return next((name for name, (_, start) in TYPES.items() if data.startswith(start)), None)


def extension(name):
    return TYPES[name][0]


def _plain_names(data):
    """In PDF-Namen darf jedes Zeichen als ``#xx`` stehen."""
    return re.sub(rb"#([0-9A-Fa-f]{2})", lambda match: bytes([int(match[1], 16)]), data)


def _packed_problem(head, content, unpacked):
    """Objektstrom: Darin stehen weitere Objekte. Liefert den Einwand und die Größe des entpackten Inhalts."""
    if b"/Filter" in head:
        if re.findall(rb"/([A-Za-z0-9]+Decode)", head) != [b"FlateDecode"] or b"/Predictor" in head or unpacked >= MAX_UNPACKED:
            return UNREADABLE, 0
        try:
            unpacker = zlib.decompressobj()
            content = unpacker.decompress(content, MAX_UNPACKED - unpacked)
        except zlib.error:
            return UNREADABLE, 0
        if not unpacker.eof:
            return UNREADABLE, 0
    return ACTIVE if _ACTIVE.search(_plain_names(content)) else None, len(content)


def _pdf_problem(data):
    if b"%%EOF" not in data[-2048:]:
        return INCOMPLETE
    names, unpacked, last = _plain_names(data), 0, 0
    if _ACTIVE.search(names):
        return ACTIVE
    if re.search(rb"/Encrypt(?![A-Za-z0-9])", names):
        return UNREADABLE
    for match in _STREAM.finditer(data):
        head, last = _plain_names(data[last:match.start()]), match.start()
        if b"/ObjStm" in head:
            problem, size = _packed_problem(head, data[match.end():max(match.end(), data.find(b"endstream", match.end()))], unpacked)
            if problem:
                return problem
            unpacked += size
    return None


def _scan(data):
    """``None`` ohne eingerichteten Scanner, sonst sein Name und ob er etwas gefunden hat. Schnittstelle wie bei ClamAV."""
    command = os.environ.get("KIV_FILE_SCANNER")
    if not command:
        return None, False
    try:
        done = subprocess.run([command, "--no-summary", "-"], input=data, capture_output=True, timeout=SCAN_SECONDS)
    except (OSError, subprocess.SubprocessError) as error:
        raise CheckUnavailable(type(error).__name__) from None
    if done.returncode not in (0, 1):
        raise CheckUnavailable(f"Rückgabewert {done.returncode}")
    return os.path.basename(command), done.returncode == 1


def check(kind, data):
    """Liefert Ergebnis, Grund und Name des Scanners."""
    problem = _pdf_problem(data) if kind == "application/pdf" else None if _ENDINGS[kind] in data[-4096:] else INCOMPLETE
    if problem:
        return "blocked", problem, None
    scanner, found = _scan(data)
    return ("blocked", FOUND, scanner) if found else ("released", CLEAN, scanner)
