"""Anbieter mit Website und Fundstellen ihrer Leistungen. Grundlage sind mitgelieferte Dateien mit recherchierten Adressen."""
import json
from pathlib import Path
from urllib.parse import urlsplit

from .directory import _like, _paged
from .lines import LINES
from .models import choice, fields, text
from .repository import _insert

FILES = Path(__file__).parent / "provider_lists"
KINDS = {"documents": "Bedingungen und Informationsblätter", "product": "Produktseite"}
METHODS = {"visit": "Seite geöffnet", "search": "Über eine Suchmaschine gefunden, nicht geöffnet"}
FOUND = {"documents": "Mit Dokumentseite", "product": "Nur mit Produktseite", "none": "Ohne Fundstelle"}
_PROVIDER = ("name", "website", "site", "lines")
_PLACE = ("kind", "title", "method", "documents")
_PROVIDERS = "SELECT * FROM market_providers WHERE id IN (SELECT MAX(id) FROM market_providers GROUP BY entry) AND present = 1"
_PLACES = "SELECT * FROM market_places WHERE id IN (SELECT MAX(id) FROM market_places GROUP BY site, url, line) AND present = 1"
# Anbieter teilen sich oft eine Website. Produktseiten gelten nur für gemeldete Sparten, ohne Meldung nur bei eigener Website.
_ALONE = f"p.lines = '' AND p.site IN (SELECT site FROM ({_PROVIDERS}) GROUP BY site HAVING COUNT(*) = 1)"
_BELONGS = f"f.site = p.site AND (f.line = '' OR {_ALONE} OR instr(p.lines, ' ' || f.line || ' ') > 0 OR f.line = 'tierhalterhaftpflicht' AND instr(p.lines, ' privathaftpflicht ') > 0)"


def _address(value):
    value = text(value, "Eine Adresse", 500)
    parts = urlsplit(value)
    if parts.scheme != "https" or not parts.hostname or parts.username or any(sign in value for sign in " \"<>\\"):
        raise ValueError("Adressen beginnen mit https:// und enthalten keine Zugangsdaten.")
    return value


def read(content):
    """Geprüfter Inhalt einer Datei: Stand, Anbieter je Kennung und Fundstellen je Website, Adresse und Sparte."""
    data = fields(json.loads(content), ("read_on", "sources", "providers", "places"))
    providers, places = {}, {}
    for item in data["providers"]:
        fields(item, ("entry", "name", "website", "lines"))
        website = item["website"] and _address(item["website"])
        lines = sorted(choice(line, LINES, "Sparte") for line in item["lines"])
        providers[text(item["entry"], "Eine Kennung", 100)] = {"name": text(item["name"], "Ein Name", 300), "website": website,
                                                                "site": urlsplit(website).hostname if website else None, "lines": f" {' '.join(lines)} " if lines else ""}
    sites = {item["site"] for item in providers.values()}
    for item in data["places"]:
        fields(item, ("site", "url", "kind", "line", "title", "documents", "method"))
        if item["site"] not in sites or type(item["documents"]) is not int or item["documents"] < 0:
            raise ValueError("Jede Fundstelle gehört zur Website eines Anbieters.")
        if (item["kind"] == "product") != (item["line"] is not None):
            raise ValueError("Nur Produktseiten nennen eine Sparte.")
        line = choice(item["line"], LINES, "Sparte") if item["line"] else ""
        places[item["site"], _address(item["url"]), line] = {"kind": choice(item["kind"], KINDS, "Art"), "title": text(item["title"], "Ein Titel", 120),
                                                              "method": choice(item["method"], METHODS, "Herkunft"), "documents": item["documents"]}
    if not providers or len(providers) != len(data["providers"]) or len(places) != len(data["places"]):
        raise ValueError("Die Datei ist leer oder enthält Einträge doppelt.")
    return data["read_on"], providers, places


def _store(db, table, keys, names, known, found, import_id):
    """Speichert nur Änderungen. Was fehlt, gilt als entfallen."""
    changes = 0
    for key in known.keys() | found.keys():
        old, new = known.get(key), found.get(key)
        if new and not (old and old["present"] and all(old[name] == new[name] for name in names)) or not new and old["present"]:
            _insert(db, table, {"import_id": import_id, **dict(zip(keys, key)), **{name: (new or old)[name] for name in names}, "present": int(bool(new))})
            changes += 1
    return changes


def import_file(db, name, content, actor, now):
    """Jede Datei zählt einmal. Liefert die Zahl der Änderungen."""
    if db.execute("SELECT 1 FROM market_provider_imports WHERE file = ?", (name,)).fetchone():
        return 0
    read_on, providers, places = read(content)
    import_id = _insert(db, "market_provider_imports", {"file": name, "read_on": read_on, "recorded_by": actor, "recorded_at": now})
    old_providers = {(row["entry"],): row for row in db.execute("SELECT * FROM market_providers WHERE id IN (SELECT MAX(id) FROM market_providers GROUP BY entry)")}
    old_places = {(row["site"], row["url"], row["line"]): row for row in db.execute("SELECT * FROM market_places WHERE id IN (SELECT MAX(id) FROM market_places GROUP BY site, url, line)")}
    return (_store(db, "market_providers", ("entry",), _PROVIDER, old_providers, {(entry,): item for entry, item in providers.items()}, import_id)
            + _store(db, "market_places", ("site", "url", "line"), _PLACE, old_places, places, import_id))


def search(db, words, line, found, page):
    has = lambda kind: f"EXISTS (SELECT 1 FROM ({_PLACES}) f WHERE {_BELONGS} AND f.kind = '{kind}')"
    rank = f"CASE WHEN {has('documents')} THEN 'documents' WHEN {has('product')} THEN 'product' ELSE 'none' END"
    query, values = f"SELECT p.*, {rank} AS found FROM ({_PROVIDERS}) p WHERE 1 = 1", []
    if words:
        query += " AND (p.name LIKE ? ESCAPE '\\' OR p.site LIKE ? ESCAPE '\\')"
        values += [_like(words)] * 2
    if line:
        query += f" AND (instr(p.lines, ' ' || ? || ' ') > 0 OR EXISTS (SELECT 1 FROM ({_PLACES}) f WHERE {_BELONGS} AND f.line = ?))"
        values += [line, line]
    counts = {key: 0 for key in FOUND} | dict(db.execute(f"SELECT found, COUNT(*) FROM ({query}) GROUP BY found", values).fetchall())
    if found:
        query = f"SELECT * FROM ({query}) WHERE found = ?"
        values.append(found)
    result, rows = _paged(db, query, "name COLLATE NOCASE, id", values, page)
    last = db.execute("SELECT read_on FROM market_provider_imports ORDER BY id DESC LIMIT 1").fetchone()
    return result | {"counts": counts, "read_on": last and last["read_on"], "providers": [_view(db, row) for row in rows]}


def _view(db, row):
    places = db.execute(f"SELECT f.* FROM ({_PLACES}) f JOIN market_providers p ON p.id = ? WHERE {_BELONGS} ORDER BY f.kind, f.line, f.id", (row["id"],)).fetchall()
    return {"entry": row["entry"], "name": row["name"], "website": row["website"], "site": row["site"], "found": row["found"], "lines": [LINES[line] for line in row["lines"].split()],
            "places": [{"url": item["url"], "kind": item["kind"], "line": item["line"], "label": LINES[item["line"]] if item["line"] else item["title"], "title": item["title"],
                        "documents": item["documents"], "opened": item["method"] == "visit"} for item in places]}
