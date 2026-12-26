"""Zeilen zu Anbietern, Seiten der Tarife und deren Prüfung in ``market.db``."""
from .lines import COMPARED, FREE_VERSION, LINES
from .models import KINDS
from .register_file import ACCESS, FIELDS, VERSION
from .repository import UnknownEntry, _blocked, _insert, _value, find_product, find_source, latest_review
from .topics import TOPICS

PAGE_SIZE = 50
_CURRENT = "SELECT MAX(id) FROM market_insurers GROUP BY entry"
# Neuester gespeicherter Inhalt je Seite und Inhalt der letzten Bestätigung
_PAGES = """SELECT p.*, s.name AS source_name,
    (SELECT r.snapshot_id FROM market_fetches f JOIN market_fetch_results r ON r.fetch_id = f.id
     WHERE f.source_id = p.source_id AND f.url = p.url AND r.snapshot_id IS NOT NULL ORDER BY f.id DESC LIMIT 1) AS snapshot_id,
    (SELECT snapshot_id FROM market_page_checks WHERE page_id = p.id ORDER BY id DESC LIMIT 1) AS checked_id
    FROM market_pages p JOIN market_sources s ON s.id = p.source_id"""
_PAGE_STATES = f"""SELECT q.*, CASE WHEN q.snapshot_id IS NULL THEN 'registered'
    WHEN COALESCE(new.text_sha256, new.sha256) = COALESCE(old.text_sha256, old.sha256) THEN 'checked' ELSE 'to_check' END AS state
    FROM ({_PAGES}) q LEFT JOIN market_snapshots new ON new.id = q.snapshot_id LEFT JOIN market_snapshots old ON old.id = q.checked_id"""


def _like(text):
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _paged(db, query, order, values, page):
    total = db.execute(f"SELECT COUNT(*) FROM ({query})", values).fetchone()[0]
    rows = db.execute(f"{query} ORDER BY {order} LIMIT ? OFFSET ?", (*values, PAGE_SIZE, (page - 1) * PAGE_SIZE)).fetchall()
    return {"total": total, "page": page, "pages": max(1, -(-total // PAGE_SIZE))}, rows


def import_insurers(db, source_id, snapshot_id, found, origin, actor, now):
    """Speichert nur Änderungen. Wer fehlt, gilt als nicht mehr verzeichnet. Ein stark geschrumpftes Verzeichnis wird abgewiesen."""
    known = {row["entry"]: row for row in db.execute(f"SELECT * FROM market_insurers WHERE id IN ({_CURRENT})")}
    present = {entry for entry, row in known.items() if row["present"]}
    if len(found) * 2 < len(present):
        raise ValueError("Das Verzeichnis enthält weniger als die Hälfte der bekannten Versicherer. Es wurde nichts übernommen.")
    added = [entry for entry in found if entry not in present]
    changed = [entry for entry in found if entry in present and any(known[entry][name] != found[entry][name] for name in FIELDS)]
    ended = [entry for entry in present if entry not in found]
    counts = {"entries": len(found), "added": len(added), "changed": len(changed), "ended": len(ended)}
    import_id = _insert(db, "market_register_imports", {"source_id": source_id, "snapshot_id": snapshot_id, "origin": origin, "rules": VERSION, **counts,
                                                        "recorded_by": actor, "recorded_at": now})
    for entry in added + changed:
        _insert(db, "market_insurers", {"import_id": import_id, "entry": entry, **{name: found[entry][name] for name in FIELDS}, "present": 1})
    for entry in ended:
        _insert(db, "market_insurers", {"import_id": import_id, "entry": entry, **{name: known[entry][name] for name in FIELDS}, "present": 0})
    return counts


def insurer(db, entry):
    row = db.execute("SELECT * FROM market_insurers WHERE entry = ? ORDER BY id DESC LIMIT 1", (entry,)).fetchone()
    if row is None or not row["present"]:
        raise ValueError("Dieser Versicherer steht nicht im Verzeichnis.")
    return row


def insurers(db, text, access, page):
    query = f"""SELECT i.*, COALESCE(i.website, (SELECT v.website FROM market_providers v WHERE v.name = i.name COLLATE NOCASE ORDER BY v.id DESC LIMIT 1)) AS address, (SELECT COUNT(*) FROM market_products p WHERE p.insurer = i.entry) AS products FROM market_insurers i
                WHERE i.id IN ({_CURRENT}) AND i.present = 1"""
    values = []
    if text:
        query += " AND (i.name LIKE ? ESCAPE '\\' OR i.commercial_name LIKE ? ESCAPE '\\')"
        values += [_like(text)] * 2
    if access:
        query += " AND i.access = ?"
        values.append(access)
    result, rows = _paged(db, query, "name COLLATE NOCASE, id", values, page)
    return result | {"insurers": [{**{name: row[name] for name in ("entry", *FIELDS, "products")}, "website": row["address"], "access_label": ACCESS[row["access"]]} for row in rows]}


def last_import(db):
    row = db.execute("""SELECT i.entries, i.added, i.changed, i.ended, i.recorded_by, i.recorded_at, s.name AS source, s.url FROM market_register_imports i
                        JOIN market_sources s ON s.id = i.source_id ORDER BY i.id DESC LIMIT 1""").fetchone()
    return row and dict(row)


def catalogue(db, text, line, benefit, to_check, page):
    """Tarife aller Sparten. Die Suche findet auch frei benannte Leistungen, ``benefit`` nur versicherte Vergleichsthemen."""
    latest = "v.id IN (SELECT MAX(id) FROM market_values GROUP BY product_id, topic)"
    query = f"""SELECT p.*, (SELECT COUNT(*) FROM market_values v WHERE v.product_id = p.id AND v.state = 'insured' AND {latest}) AS insured,
                EXISTS (SELECT 1 FROM ({_PAGE_STATES}) g WHERE g.product_id = p.id AND g.state = 'to_check') AS to_check FROM market_products p WHERE 1 = 1"""
    values = []
    if text:
        query += f""" AND (p.provider LIKE ? ESCAPE '\\' OR p.name LIKE ? ESCAPE '\\' OR EXISTS (SELECT 1 FROM market_values v
                      WHERE v.product_id = p.id AND v.topics = ? AND v.topic LIKE ? ESCAPE '\\' AND {latest}))"""
        values += [_like(text), _like(text), FREE_VERSION, _like(text)]
    if line:
        query += " AND p.line = ?"
        values.append(line)
    if benefit:
        query += f" AND EXISTS (SELECT 1 FROM market_values v WHERE v.product_id = p.id AND v.topic = ? AND v.state = 'insured' AND {latest})"
        values.append(benefit)
    if to_check:
        query = f"SELECT * FROM ({query}) WHERE to_check = 1"
    result, rows = _paged(db, query, "provider COLLATE NOCASE, name COLLATE NOCASE, id", values, page)
    return result | {"products": [{"id": row["id"], "provider": row["provider"], "name": row["name"], "line_label": LINES[row["line"]],
                                   "insured": row["insured"], "to_check": bool(row["to_check"])} for row in rows]}


def _topic_label(topic, version):
    return TOPICS[topic].label if version != FREE_VERSION and topic in TOPICS else topic


def _page(db, row):
    last = db.execute("""SELECT f.started_at, r.outcome FROM market_fetches f LEFT JOIN market_fetch_results r ON r.fetch_id = f.id
                         WHERE f.source_id = ? AND f.url = ? ORDER BY f.id DESC LIMIT 1""", (row["source_id"], row["url"])).fetchone()
    review = latest_review(db, row["source_id"])
    return {"id": row["id"], "url": row["url"], "kind_label": KINDS[row["kind"]], "source_id": row["source_id"], "source": row["source_name"], "state": row["state"],
            "snapshot_id": row["snapshot_id"], "last_fetch": last and dict(last),
            "fetchable": bool(review and review["decision"] == "approved" and not _blocked(db, review))}


def details(db, product_id):
    item = find_product(db, product_id)
    rows = db.execute("SELECT v.*, s.name AS source_name FROM market_values v JOIN market_sources s ON s.id = v.source_id WHERE v.product_id = ? ORDER BY v.id DESC", (product_id,))
    history = [_value(row) | {"label": _topic_label(row["topic"], row["topics"])} for row in rows]
    current = {}
    for value in history:
        current.setdefault(value["topic"], value)
    pages = db.execute(f"SELECT * FROM ({_PAGE_STATES}) WHERE product_id = ? ORDER BY id", (product_id,)).fetchall()
    return {"id": item["id"], "provider": item["provider"], "name": item["name"], "line": item["line"], "line_label": LINES[item["line"]], "compared": item["line"] == COMPARED,
            "values": list(current.values()), "history": history, "pages": [_page(db, row) for row in pages]}


def find_page(db, page_id):
    row = db.execute(f"SELECT * FROM ({_PAGE_STATES}) WHERE id = ?", (page_id,)).fetchone()
    if row is None:
        raise UnknownEntry("Diese Seite ist nicht bekannt.")
    return row


def add_page(db, product_id, source_id, url, kind, actor, now):
    find_product(db, product_id)
    find_source(db, source_id)
    if db.execute("SELECT 1 FROM market_pages WHERE product_id = ? AND url = ?", (product_id, url)).fetchone():
        raise ValueError("Diese Seite ist bei diesem Tarif schon eingetragen.")
    return _insert(db, "market_pages", {"product_id": product_id, "source_id": source_id, "url": url, "kind": kind, "recorded_by": actor, "recorded_at": now})


def check_page(db, page_id, snapshot_id, actor, now):
    """Bestätigt genau den angezeigten Inhalt."""
    page = find_page(db, page_id)
    if page["state"] != "to_check":
        raise ValueError("Diese Seite hat keinen ungeprüften Inhalt.")
    if page["snapshot_id"] != snapshot_id:
        raise ValueError("Inzwischen liegt ein neuerer Inhalt vor. Bitte die Seite neu laden.")
    return _insert(db, "market_page_checks", {"page_id": page_id, "snapshot_id": snapshot_id, "recorded_by": actor, "recorded_at": now})


def open_pages(db, product_id, url, snapshot_id):
    """Seiten des Tarifs, deren gezeigter Inhalt noch zu prüfen ist."""
    return [row["id"] for row in db.execute(f"SELECT id FROM ({_PAGE_STATES}) WHERE product_id = ? AND url = ? AND snapshot_id = ? AND state = 'to_check'", (product_id, url, snapshot_id)).fetchall()]


def content(db, page_id):
    page = find_page(db, page_id)
    row = db.execute("SELECT content, media_type, recorded_at FROM market_snapshots WHERE id = ?", (page["snapshot_id"],)).fetchone() if page["snapshot_id"] else None
    return dict(page), row and dict(row)


def register_source(db):
    """Neueste eingetragene Quelle für das Anbieterverzeichnis."""
    return db.execute("SELECT * FROM market_sources WHERE kind = 'register' ORDER BY id DESC LIMIT 1").fetchone()


def register_status(db):
    source = register_source(db)
    if source is None:
        return {"source": None, "fetchable": False}
    review = latest_review(db, source["id"])
    return {"source": source["name"], "fetchable": bool(review and review["decision"] == "approved" and not _blocked(db, review))}


def due(db, register_before, page_before, retry_before, watched):
    """Je freigegebener Quelle höchstens eine fällige Adresse. Der nächste Durchgang holt die nächste, so bleiben die Abstände groß."""
    result = []
    for source in db.execute("SELECT * FROM market_sources ORDER BY id").fetchall():
        review = latest_review(db, source["id"])
        if review is None or review["decision"] != "approved" or _blocked(db, review):
            continue
        register = source["kind"] == "register"
        if register and source["id"] != register_source(db)["id"]:
            continue
        addresses = [source["url"]] if register else [row["url"] for row in db.execute("SELECT DISTINCT url FROM market_pages WHERE source_id = ? ORDER BY id", (source["id"],))]
        if not register:  # Produktseiten zählen auch ohne eingetragenen Tarif
            addresses = list(dict.fromkeys(addresses + [url for url, owner in watched.items() if owner == source["id"]]))
        before, waiting = register_before if register else page_before, []
        for url in addresses:
            last = db.execute("""SELECT f.started_at, COALESCE(r.outcome, 'failed') AS outcome FROM market_fetches f LEFT JOIN market_fetch_results r ON r.fetch_id = f.id
                                 WHERE f.source_id = ? AND f.url = ? ORDER BY f.id DESC LIMIT 1""", (source["id"], url)).fetchone()
            if last is None or last["started_at"] <= (retry_before if last["outcome"] == "failed" else before):
                waiting.append((last["started_at"] if last else "", url))
        if waiting:
            result.append({"source_id": source["id"], "url": min(waiting)[1], "register": register})
    return result
