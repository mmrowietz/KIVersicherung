"""Versicherer aus dem CSV-Export des EIOPA-Registers, begrenzt auf in Deutschland tätige."""
import csv
import io
import re
from datetime import datetime
from urllib.parse import urlsplit

VERSION = "anbieterverzeichnis-v1"
ACCESS = {"domestic": "Sitz in Deutschland", "branch": "Niederlassung", "services": "Dienstleistungsverkehr aus dem Ausland",
          "third_country": "Niederlassung aus einem Drittland", "branch_services": "Dienstleistungsverkehr einer Niederlassung"}
_ACCESS = {"domestic undertaking": "domestic", "eea branch": "branch", "eea fps": "services", "3rd country branch": "third_country", "fps for eea branches": "branch_services"}
_COLUMNS = {"home": "home country", "identifier": "identification code", "lei": "lei", "name": "official name of the entity", "access": "cross border status",
            "active_in": "eu country where the entity operates", "commercial_name": "local/commercial name", "registration_end": "registration end date",
            "started": "operation start date", "ended": "operation end date", "website": "website address"}
FIELDS = ("name", "home_country", "identifier", "lei", "access", "commercial_name", "website", "started")


def _decoded(content):
    for encoding in ("utf-16" if content[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeError:
            continue
    raise ValueError("Das Verzeichnis ist nicht lesbar.")


def table(content):
    """Zeilen als Wörterbücher. Ohne die erwarteten Spalten ist die Datei kein Verzeichnis."""
    text = _decoded(content)
    for delimiter in (",", ";", "\t", "|"):
        rows = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
        try:
            for _, row in zip(range(10), rows):
                header = [cell.strip().casefold() for cell in row]
                if set(_COLUMNS.values()) <= set(header):
                    places = {name: header.index(column) for name, column in _COLUMNS.items()}
                    return [{name: row[place].strip() for name, place in places.items()} for row in _complete(rows, len(header))]
        except csv.Error:
            continue
    raise ValueError("Das Verzeichnis hat nicht die erwarteten Spalten.")


def _complete(rows, width):
    for row in rows:
        if not any(cell.strip() for cell in row):
            continue
        if len(row) < width:
            raise ValueError("Das Verzeichnis enthält eine unvollständige Zeile.")
        yield row


def _day(value):
    if not value:
        return None
    for form in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, form).date().isoformat()
        except ValueError:
            continue
    raise ValueError("Das Verzeichnis enthält ein unlesbares Datum.")


def _website(value):
    """Nur als Verweis verwendbar, sonst leer. Das Register enthält hier auch freie Texte."""
    if not value or re.search(r"[\s\\<>\"]", value):
        return None
    try:
        parts = urlsplit(value if "://" in value else f"https://{value}")
        host, plain = parts.hostname, not (parts.username or parts.password or parts.port)
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not plain or not host or not re.fullmatch(r"[^.]+(\.[^.]+)+", host):
        return None
    return f"https://{host}{parts.path if parts.path != '/' else ''}"[:300]


def insurers(content, today):
    """Je Versicherer und Zugangsart ein Eintrag, der heute gilt."""
    found = {}
    for row in table(content):
        if row["active_in"][:2].upper() != "DE":
            continue
        ends = [end for end in (_day(row["registration_end"]), _day(row["ended"])) if end]
        if ends and min(ends) < today:
            continue
        access = _ACCESS.get(row["access"].casefold())
        if not access or not row["name"] or not row["identifier"]:
            raise ValueError("Das Verzeichnis enthält einen Eintrag ohne Name, Kennung oder bekannte Zugangsart.")
        home = row["home"][:2].upper()
        found.setdefault(f"{home}:{row['identifier']}:{access}", {
            "name": row["name"][:300], "home_country": home, "identifier": row["identifier"][:60], "lei": row["lei"][:20] or None, "access": access,
            "commercial_name": row["commercial_name"][:300] or None, "website": _website(row["website"]), "started": _day(row["started"])})
    if not found:
        raise ValueError("Das Verzeichnis nennt keinen in Deutschland tätigen Versicherer.")
    return found
