"""Text aus PDF-Dateien der Aufsicht mit dem Programm ``pdftotext`` (Paket poppler-utils).

Ohne das Programm speichert der Abruf nur die Angaben der Seite und holt den Wortlaut nach, sobald es vorhanden ist.
"""
import shutil
import subprocess

from ..modules.law_compliance_reporting.legal.formats import FormatError

TIMEOUT = 60


def available():
    return shutil.which("pdftotext") is not None


def text(content, columns=False):
    """``columns`` liest mehrspaltige Seiten Spalte für Spalte, sonst bleibt die Anordnung der Seite erhalten."""
    if not content.startswith(b"%PDF"):
        raise FormatError("Die Datei ist keine PDF.")
    try:
        result = subprocess.run([shutil.which("pdftotext"), *(() if columns else ("-layout",)), "-enc", "UTF-8", "-", "-"], input=content, capture_output=True, timeout=TIMEOUT, check=True)
    except (subprocess.SubprocessError, OSError):
        raise FormatError("Die PDF ist nicht lesbar.") from None
    return result.stdout.decode("utf-8", "replace")
