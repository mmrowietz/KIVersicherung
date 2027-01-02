"""Lesender Explorer für die lokal verwendeten SQLite-Datenbanken."""
import sqlite3
from contextlib import closing
from pathlib import Path

from ..modules.billing.mandates import mask_iban
from .paths import ai_path, analysis_path, calculations_path, contracts_path, cross_test_path, legal_path, market_path
from .specifications.areas import AREAS, table_places
from .specifications.datasets import DATASETS


# Diese Spalten erscheinen in jeder Tabelle nur maskiert und sind nicht durchsuchbar.
MASKED = {"iban": mask_iban}
# Bekannte Datenbanken, die der Explorer nur nennt und nie öffnet.
CLOSED = ({"id": "accounts", "name": "Konten und Anmeldung", "file": "auth.db",
           "reason": "Enthält Zugangsdaten und ist im Explorer nicht einsehbar."},
          {"id": "health", "name": "Gesundheitsakten", "file": "health.db",
           "reason": "Enthält Gesundheitsdaten und ist nur für Zuständige einsehbar."},
          {"id": "experiments", "name": "Experimente", "file": "experiments.db",
           "reason": "Enthält Zuweisungen einzelner Kunden und ist im Explorer nicht einsehbar."})
OTHER = {"id": "other", "name": "Ohne Zuordnung", "description": "Tabellen, die noch keinem Datenbestand zugeordnet sind.",
         "datasets": [{"id": "other", "description": "Nicht im Datenbestandskatalog"}]}


def default_databases():
    return {"contracts": ("Verträge und Automatisierung", contracts_path()),
            "calculations": ("Beitragsberechnungen", calculations_path()),
            "legal": ("Rechtsdatenbank", legal_path()),
            "market": ("Marktkatalog", market_path()),
            "analysis": ("Produktentwicklung", analysis_path()),
            "ai": ("KI-Modelle", ai_path()),
            "cases": ("Erzeugte Testfälle", cross_test_path())}


def catalog(databases=None):
    databases = databases or default_databases()
    return [{"id": key, "name": name, "file": path.name, "available": path.is_file()}
            for key, (name, path) in databases.items()]


def identifier(name):
    return '"' + name.replace('"', '""') + '"'


def connect_readonly(database, databases):
    databases = databases or default_databases()
    if database not in databases:
        raise ValueError("Unbekannte Datenbank.")
    path = Path(databases[database][1]).resolve()
    if not path.is_file():
        raise ValueError("Datenbank ist noch nicht vorhanden.")
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    return db


def _tables(db):
    return [row["name"] for row in db.execute("""
        SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
        ORDER BY name
    """)]


def _schema(db, table):
    name = identifier(table)
    columns = [{"name": row["name"], "type": row["type"], "nullable": not bool(row["notnull"]),
                "primary_key": row["pk"]} for row in db.execute("PRAGMA table_info(" + name + ")")]
    references = [{"column": row["from"], "table": row["table"], "target": row["to"]}
                  for row in db.execute("PRAGMA foreign_key_list(" + name + ")")]
    count = db.execute("SELECT COUNT(*) FROM " + name).fetchone()[0]
    return {"name": table, "columns": columns, "references": references, "count": count}


def tables(database, databases=None):
    with closing(connect_readonly(database, databases)) as db:
        return [_schema(db, table) for table in _tables(db)]


def grouped(schemas):
    """Ordnet Tabellen ihrem fachlichen Bereich und Datenbestand zu. Leere Bereiche entfallen."""
    places = table_places()
    found = [{**schema, "area": area, "dataset": dataset}
             for schema in schemas for area, dataset in (places.get(schema["name"], ("other", "other")),)]
    used = {table["dataset"] for table in found}
    descriptions = {item.id: item.description for item in DATASETS}
    areas = [{"id": area.id, "name": area.name, "description": area.description,
              "datasets": [{"id": key, "description": descriptions[key]} for key in area.datasets if key in used]}
             for area in AREAS if used & set(area.datasets)]
    return {"tables": found, "areas": areas + ([OTHER] if "other" in used else [])}


def _value(value, column=None):
    if column in MASKED and value is not None:
        return MASKED[column](value)
    if isinstance(value, bytes):
        return {"type": "blob", "bytes": len(value)}
    return value


def records(database, table, page=1, size=25, query="", databases=None):
    if type(page) is not int or page < 1 or page > 1000000 or type(size) is not int or not 1 <= size <= 100:
        raise ValueError("Ungültige Seitengröße oder Seitennummer.")
    if not isinstance(query, str) or len(query) > 200:
        raise ValueError("Der Suchtext darf höchstens 200 Zeichen enthalten.")
    with closing(connect_readonly(database, databases)) as db:
        if table not in _tables(db):
            raise ValueError("Unbekannte Tabelle.")
        schema = _schema(db, table)
        columns = [column["name"] for column in schema["columns"]]
        name = identifier(table)
        where, params = "", []
        searchable = [column for column in columns if column not in MASKED]
        if query:
            where = " WHERE " + " OR ".join(
                "instr(lower(CAST(" + identifier(column) + " AS TEXT)), lower(?)) > 0" for column in searchable
            )
            params = [query] * len(searchable)
        total = db.execute("SELECT COUNT(*) FROM " + name + where, params).fetchone()[0]
        keys = sorted((column for column in schema["columns"] if column["primary_key"]),
                      key=lambda column: column["primary_key"])
        order = " ORDER BY " + ", ".join(identifier(column["name"]) for column in keys) if keys else ""
        rows = db.execute("SELECT * FROM " + name + where + order + " LIMIT ? OFFSET ?",
                          [*params, size, (page - 1) * size]).fetchall()
        return {"columns": columns, "rows": [{key: _value(row[key], key) for key in columns} for row in rows],
                "total": total, "page": page, "size": size}
