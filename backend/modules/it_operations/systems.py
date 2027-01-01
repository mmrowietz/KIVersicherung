"""Systemverzeichnis nach Art. 8 DORA. Es entsteht aus Code und Konfiguration, niemand pflegt es von Hand.

Werte von Einstellungen stehen nie darin, nur ob sie gesetzt sind. Darunter können Zugangsschlüssel sein.
"""
import os
import platform
import re
import sqlite3
from contextlib import closing
from importlib import metadata
from pathlib import Path
from urllib.parse import urlsplit

from ...database import paths

ROOT = Path(__file__).resolve().parents[3]
FOLDERS = (("anhaenge", "Dateien zu Nachrichten, Schäden und Nachweisen", True), ("postausgang", "Kopien versandter Briefe, der Inhalt steht im Bestand", False),
           ("mailausgang", "Kopien versandter E-Mails, der Inhalt steht im Bestand", False))
ACCESS = {"public": "Ohne Anmeldung", "customer": "Kundenkonto, sensible Aktionen mit zweitem Faktor", "internal": "Rolle internal mit zweitem Faktor, Revision liest",
          "technical": "Rolle technical mit zweitem Faktor, Revision liest", "admin": "Rolle admin mit zweitem Faktor, Revision liest"}

# Abweichende oder weitere Adressen der Rechtsquellen. Die der KI-Anbieter stehen nur beim Modellzugang. Ein Test vergleicht sie mit den Adressen im Programmcode.
HOSTS = {"eu": "publications.europa.eu, eur-lex.europa.eu", "nrw": "nrwesuche.justiz.nrw.de, nrwe.justiz.nrw.de"}


def _databases():
    result = []
    for locate, purpose in paths.DATABASES:
        path = locate()
        entry = {"file": path.name, "purpose": purpose, "present": path.is_file(), "version": None, "tables": None}
        if path.is_file():
            with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)) as db:
                entry["version"] = db.execute("PRAGMA user_version").fetchone()[0]
                entry["tables"] = db.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchone()[0]
        result.append(entry)
    return result


def _inbound():
    from ...api.channels import ROUTES  # Erst beim Aufruf, weil die Schnittstelle dieses Modul verwendet

    return [{"area": area, "read": sum(route[0] == "GET" for route in routes), "write": sum(route[0] != "GET" for route in routes), "access": ACCESS[area]}
            for area, routes in ROUTES.items()]


def _outbound():
    from ...jobs.models.external import PROVIDERS  # Erst beim Aufruf, weil die Abläufe dieses Modul verwenden
    from ..ai.register import PATHS
    from ..law_compliance_reporting.legal.register import SOURCES

    legal = [{"name": item.name, "address": HOSTS.get(code) or urlsplit(item.url).hostname, "data": "Nur Abruf veröffentlichter Texte", "switch": "KIV_LEGAL_UPDATES"} for code, item in SOURCES.items()]
    models = [{"name": item.name, "address": urlsplit(PROVIDERS[item.id].url).hostname if item.id in PROVIDERS else None, "data": "Je Anwendung nach Freigabe des Weges", "switch": "Schalter für KI-Modelle"} for item in PATHS.values()]
    return [*legal, *models, {"name": "Freigegebene Marktquellen", "address": None, "data": "Nur Abruf veröffentlichter Seiten", "switch": "KIV_MARKET_UPDATES"}]


def _providers(enabled):
    """Dienstleister, die im Code angelegt sind. ``used`` heißt: Daten können ohne weitere Einrichtung dorthin gehen."""
    from ..ai.register import PATHS, SWITCH_OF

    found = [{"code": f"ai-{item.id}", "title": item.name, "service": "Sprachmodelle", "used": bool(enabled(SWITCH_OF[item.place]))}
             for item in PATHS.values() if item.place != "own"]
    if (ROOT / ".github" / "workflows").is_dir():
        found.append({"code": "github", "title": "GitHub", "service": "Programmcode und Tests, keine Kundendaten", "used": True})
    return found


def _dependencies():
    found = [{"name": "Python", "requirement": "", "file": "", "installed": platform.python_version()},
             {"name": "SQLite", "requirement": "", "file": "", "installed": sqlite3.sqlite_version}]
    for file in sorted(ROOT.glob("requirements*.txt")):
        for line in file.read_text(encoding="utf-8").splitlines():
            if not (match := re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)\s*([^;#]*)", line)):
                continue
            try:
                installed = metadata.version(match[1])
            except metadata.PackageNotFoundError:
                installed = None
            found.append({"name": match[1], "requirement": match[2].strip(), "file": file.name, "installed": installed})
    return found


def _settings():
    """Namen aus dem Programmcode, damit keine neue Einstellung fehlt."""
    names = {name for file in (ROOT / "backend").rglob("*.py") for name in re.findall(r"\b(?:KIV_[A-Z_]*[A-Z]|[A-Z]+_API_KEY)\b", file.read_text(encoding="utf-8"))}
    return [{"name": name, "set": bool(os.environ.get(name))} for name in sorted(names)]


def collect(enabled):
    """Das ganze Verzeichnis. ``enabled`` nennt, ob ein Schalter für KI-Modelle an ist."""
    return {"databases": _databases(), "folders": [{"name": name, "purpose": purpose, "saved": saved} for name, purpose, saved in FOLDERS], "inbound": _inbound(),
            "outbound": _outbound(), "providers": _providers(enabled), "dependencies": _dependencies(), "settings": _settings()}
