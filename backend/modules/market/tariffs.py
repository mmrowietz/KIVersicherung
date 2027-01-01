"""Tarifvorschläge: Quellen aus Fundstellen, Erkennung auf gespeicherten Seiten, Entscheidung einer Person und Verknüpfung mit dem Anbieter."""
import json
from urllib.parse import urlsplit

from . import tariff_rules
from .directory import add_page
from .lines import COMPARED, LINES
from .models import amount, choice, fields, product as product_input, text
from .page_text import is_html
from .providers import _PLACES, _PROVIDERS
from .repository import UnknownEntry, _blocked, _insert, add_product, add_source, find_product, latest_review
from .topics import TOPICS

# Stand je Website. Die Reihenfolge bestimmt, welche von mehreren Quellen einer Website zählt.
SOURCE_STATES = ("approved", "blocked", "registered", "manual", "rejected")
DECISIONS = {"new": "accepted", "assign": "assigned", "reject": "rejected"}
_PRODUCT_PLACES = f"SELECT * FROM ({_PLACES}) WHERE kind = 'product' AND line = '{COMPARED}'"
_LINKS = "SELECT * FROM market_product_providers WHERE id IN (SELECT MAX(id) FROM market_product_providers GROUP BY product_id)"


def host(url):
    return urlsplit(url).hostname


def source_states(db):
    """Je Website die maßgebliche Quelle mit ihrem Stand: ``{Website: (Stand, Nummer)}``."""
    found = {}
    for source in db.execute("SELECT * FROM market_sources WHERE kind <> 'register' ORDER BY id").fetchall():
        review = latest_review(db, source["id"])
        state = "registered" if review is None else "blocked" if review["decision"] == "approved" and _blocked(db, review) else review["decision"]
        known = found.get(source["host"])
        if known is None or SOURCE_STATES.index(state) < SOURCE_STATES.index(known[0]):
            found[source["host"]] = (state, source["id"])
    return found


def add_place_sources(db, actor, now):
    """Eine Quelle je Website mit Produktseite. Sie ist nur eingetragen und nicht freigegeben."""
    known, added = {row["host"] for row in db.execute("SELECT host FROM market_sources WHERE kind <> 'register'")}, 0
    for place in db.execute(f"{_PRODUCT_PLACES} ORDER BY site, url").fetchall():
        name = host(place["url"])
        if name not in known:
            add_source(db, {"name": f"{name}, Produktseite {LINES[COMPARED]}"[:120], "kind": "product_page", "url": place["url"], "host": name}, actor, now)
            known.add(name)
            added += 1
    return added


def watched(db):
    """Produktseiten, die abgerufen werden dürfen: Fundstellen und eingetragene Produktseiten freigegebener Quellen."""
    states, found = source_states(db), {}
    for row in db.execute(f"{_PRODUCT_PLACES} ORDER BY id").fetchall():
        state, source_id = states.get(host(row["url"]), (None, None))
        if state == "approved":
            found[row["url"]] = source_id
    for row in db.execute("SELECT * FROM market_sources WHERE kind = 'product_page' ORDER BY id").fetchall():
        if states[row["host"]] == ("approved", row["id"]):
            found.setdefault(row["url"], row["id"])
    return found


def next_address(db, source_id):
    """Die am längsten nicht abgerufene Produktseite der Quelle."""
    addresses = [url for url, owner in watched(db).items() if owner == source_id]
    if not addresses:
        raise ValueError("Diese Quelle ist nicht für Abrufe freigegeben oder hat keine Produktseite.")
    last = lambda url: db.execute("SELECT COALESCE(MAX(started_at), '') FROM market_fetches WHERE url = ?", (url,)).fetchone()[0]
    return min(addresses, key=lambda url: (last(url), url))


def _snapshot(db, url):
    return db.execute("""SELECT s.id, s.source_id, s.media_type, r.recorded_at FROM market_fetches f JOIN market_fetch_results r ON r.fetch_id = f.id JOIN market_snapshots s ON s.id = r.snapshot_id
                         WHERE f.url = ? ORDER BY f.id DESC LIMIT 1""", (url,)).fetchone()


def _scan(db, url):
    """Erkennung auf dem neuesten Inhalt der Seite oder ``None``."""
    snapshot = _snapshot(db, url)
    row = snapshot and db.execute("SELECT * FROM market_tariff_scans WHERE url = ? AND snapshot_id = ? ORDER BY id DESC LIMIT 1", (url, snapshot["id"])).fetchone()
    return row and {**dict(row), "found": {item["name"].casefold(): item for item in json.loads(row["found"])}, "fetched_at": snapshot["recorded_at"]}


def pending(db):
    """Seiten, deren neuester Inhalt mit der geltenden Regel noch nicht ausgewertet ist."""
    result = []
    for url in watched(db):
        snapshot = _snapshot(db, url)
        if snapshot and not db.execute("SELECT 1 FROM market_tariff_scans WHERE url = ? AND snapshot_id = ? AND rules = ?", (url, snapshot["id"], tariff_rules.VERSION)).fetchone():
            result.append((url, snapshot))
    return result


def scan(db, now):
    """Wertet ausstehende Inhalte aus. Je Seite und Name entsteht höchstens ein Vorschlag. Liefert die Zahl der neuen."""
    added = 0
    for url, snapshot in pending(db):
        content = db.execute("SELECT content FROM market_snapshots WHERE id = ?", (snapshot["id"],)).fetchone()["content"]
        found = tariff_rules.tariffs(content) if is_html(snapshot["media_type"]) else []
        scan_id = _insert(db, "market_tariff_scans", {"source_id": snapshot["source_id"], "url": url, "snapshot_id": snapshot["id"], "rules": tariff_rules.VERSION,
                                                      "found": json.dumps(found, ensure_ascii=False), "recorded_at": now})
        for item in found:
            key = item["name"].casefold()
            if not db.execute("SELECT 1 FROM market_tariff_suggestions WHERE url = ? AND name_key = ?", (url, key)).fetchone():
                _insert(db, "market_tariff_suggestions", {"scan_id": scan_id, "url": url, "name": item["name"], "name_key": key, "recorded_at": now})
                added += 1
    return added


def candidates(db, urls):
    """Gesellschaften, zu denen die Seiten gehören können. Solche mit gemeldeter Sparte stehen vorn."""
    hosts, urls = {host(url) for url in urls}, set(urls)
    sites = hosts | {row["site"] for row in db.execute(f"SELECT site, url FROM ({_PLACES})") if row["url"] in urls}
    found = [row for row in db.execute(_PROVIDERS) if row["site"] in sites]
    declares = lambda row: f" {COMPARED} " in row["lines"]
    return [{"entry": row["entry"], "name": row["name"], "declares": declares(row)} for row in sorted(found, key=lambda row: (not declares(row), row["name"].casefold()))]


def _provider(db, entry):
    row = isinstance(entry, str) and db.execute(f"SELECT * FROM ({_PROVIDERS}) WHERE entry = ?", (entry,)).fetchone()
    if not row:
        raise ValueError("Dieser Anbieter steht nicht im Verzeichnis.")
    return row


def links(db):
    return {row["product_id"]: row["entry"] for row in db.execute(_LINKS)}


def linked(db, product_id):
    """Geltender Anbieter des Tarifs oder ``None``."""
    entry = links(db).get(product_id)
    return entry and {"entry": entry, "name": db.execute("SELECT name FROM market_providers WHERE entry = ? ORDER BY id DESC LIMIT 1", (entry,)).fetchone()["name"]}


def link(db, product_id, entry, actor, now):
    """``None``, wenn die Verknüpfung schon gilt."""
    find_product(db, product_id)
    _provider(db, entry)
    if links(db).get(product_id) == entry:
        return None
    return _insert(db, "market_product_providers", {"product_id": product_id, "entry": entry, "recorded_by": actor, "recorded_at": now})


def _view(db, row):
    scan_ = _scan(db, row["url"])
    current = scan_ and scan_["found"].get(row["name_key"])
    origin = db.execute("SELECT s.*, q.name AS source_name, q.host FROM market_tariff_scans s JOIN market_sources q ON q.id = s.source_id WHERE s.id = ?", (row["scan_id"],)).fetchone()
    item = current or next(item for item in json.loads(origin["found"]) if item["name"].casefold() == row["name_key"])
    known = [topic for topic, value in item["benefits"].items() if value["state"] != "unknown"]
    return {"id": row["id"], "name": row["name"], "url": row["url"], "host": origin["host"], "basis": tariff_rules.BASES[item["basis"]], "excerpt": item["excerpt"], "rules": (scan_ if current else origin)["rules"],
            "fetched_at": scan_ and scan_["fetched_at"], "known": len(known), "topics": len(TOPICS), "gone": current is None}


def suggestions(db):
    """Offene Vorschläge und übernommene Tarife, die ihre Seite nicht mehr nennt."""
    opened = db.execute("""SELECT s.* FROM market_tariff_suggestions s WHERE NOT EXISTS (SELECT 1 FROM market_tariff_decisions d WHERE d.suggestion_id = s.id)
                           ORDER BY s.url, s.id""").fetchall()
    taken = db.execute("""SELECT s.*, d.product_id, p.provider, p.name AS product_name FROM market_tariff_suggestions s JOIN market_tariff_decisions d ON d.suggestion_id = s.id
                          JOIN market_products p ON p.id = d.product_id ORDER BY s.id""").fetchall()
    known = {url: candidates(db, [url]) for url in {row["url"] for row in opened}}
    gone = [row for row in taken if (scan_ := _scan(db, row["url"])) and row["name_key"] not in scan_["found"]]
    return {"open": [_view(db, row) | {"candidates": known[row["url"]]} for row in opened],
            "gone": [{"product_id": row["product_id"], "provider": row["provider"], "name": row["product_name"], "url": row["url"]} for row in gone],
            "products": [{"id": row["id"], "label": f"{row['provider']}, {row['name']}"} for row in db.execute("SELECT * FROM market_products WHERE line = ? ORDER BY provider, name", (COMPARED,))]}


def decide(db, suggestion_id, data, actor, now):
    """Neuer Tarif, vorhandener Tarif oder Ablehnung. Jeder Vorschlag wird einmal entschieden."""
    row = db.execute("SELECT s.*, c.source_id FROM market_tariff_suggestions s JOIN market_tariff_scans c ON c.id = s.scan_id WHERE s.id = ?", (suggestion_id,)).fetchone()
    if row is None:
        raise UnknownEntry("Dieser Vorschlag ist nicht bekannt.")
    decision = choice(data.get("decision") if isinstance(data, dict) else None, DECISIONS, "Entscheidung")
    if db.execute("SELECT 1 FROM market_tariff_decisions WHERE suggestion_id = ?", (suggestion_id,)).fetchone():
        raise ValueError("Über diesen Vorschlag ist schon entschieden.")
    product_id, reason, entry = None, None, data.get("entry")
    if decision == "reject":
        reason = text(fields(data, ("decision", "reason"))["reason"], "Eine Begründung", 300)
    elif decision == "new":
        fields(data, ("decision", "name"), ("entry", "provider"))
        provider = _provider(db, entry)["name"] if entry else data.get("provider")
        product_id = add_product(db, product_input({"provider": provider, "name": data["name"]}), actor, now)
    else:
        product_id = fields(data, ("decision", "product_id"), ("entry",))["product_id"]
        if find_product(db, product_id if type(product_id) is int else -1)["line"] != COMPARED:
            raise ValueError("Der Tarif gehört zu einer anderen Sparte.")
    if product_id:
        if entry:
            link(db, product_id, entry, actor, now)
        if not db.execute("SELECT 1 FROM market_pages WHERE product_id = ? AND url = ?", (product_id, row["url"])).fetchone():
            add_page(db, product_id, row["source_id"], row["url"], "product_page", actor, now)
    _insert(db, "market_tariff_decisions", {"suggestion_id": suggestion_id, "decision": DECISIONS[decision], "product_id": product_id, "reason": reason, "recorded_by": actor, "recorded_at": now})
    return product_id


STAGES = {"suggestion": "Vorschlag offen", "recorded": "Tarif erfasst", "decided": "Vorschläge entschieden, kein Tarif zugeordnet", "nothing": "Kein Tarif erkannt", "waiting": "Noch nicht abgerufen",
          "blocked": "Abruf abgewiesen, neue Prüfung nötig", "registered": "Prüfung der Quelle offen", "manual": "Nur von Hand lesbar", "rejected": "Quelle abgelehnt",
          "missing": "Quelle fehlt", "no_page": "Keine Produktseite bekannt"}


def stage_finder(db):
    """Liefert eine Funktion, die zu Website und Produktseiten eines Anbieters den Stand der Tariferfassung nennt."""
    states, watched_, scans = source_states(db), watched(db), {}
    for url in watched_:
        found = _scan(db, url)
        scans.setdefault(host(url), []).append("waiting" if not found else "decided" if found["found"] else "nothing")
    waiting = {host(row["url"]) for row in db.execute("SELECT url FROM market_tariff_suggestions WHERE id NOT IN (SELECT suggestion_id FROM market_tariff_decisions)")}

    def stage(website, pages, recorded):
        hosts = {host(url) for url in pages}
        own = hosts | ({host(website)} if website else set())
        reached = [states[name][0] for name in own if name in states]
        if own & waiting:
            return "suggestion"
        if recorded:
            return "recorded"
        if not reached:
            return "missing" if hosts else "no_page"
        best = min(reached, key=SOURCE_STATES.index)
        if best != "approved":
            return best
        return min((state for name in own for state in scans.get(name, ())), key=list(STAGES).index, default="waiting")
    return stage


def suggested(db, product_id):
    """Vorbelegte Leistungen eines übernommenen Tarifs aus dem neuesten Inhalt seiner Seite."""
    row = db.execute("""SELECT s.* FROM market_tariff_suggestions s JOIN market_tariff_decisions d ON d.suggestion_id = s.id WHERE d.product_id = ? ORDER BY d.id DESC LIMIT 1""", (product_id,)).fetchone()
    scan_ = row and _scan(db, row["url"])
    if not scan_:
        return None
    item = scan_["found"].get(row["name_key"])
    return {"url": row["url"], "source_id": scan_["source_id"], "snapshot_id": scan_["snapshot_id"], "fetched_at": scan_["fetched_at"], "rules": scan_["rules"],
            "gone": item is None, "values": item["benefits"] if item else {}}


def quality(db):
    """Von Personen geprüfte Vorschläge. Ein Fehler ist eine Ablehnung oder ein berichtigter Name."""
    rows = db.execute("""SELECT d.decision, s.name, p.name AS product FROM market_tariff_decisions d JOIN market_tariff_suggestions s ON s.id = d.suggestion_id
                         LEFT JOIN market_products p ON p.id = d.product_id WHERE d.recorded_by <> ?""", (tariff_rules.ACTOR,)).fetchall()
    errors = sum(row["decision"] == "rejected" or row["decision"] == "accepted" and row["product"].casefold() != row["name"].casefold() for row in rows)
    rule, reviewed = tariff_rules.ADOPTION, len(rows)
    return {"reviewed": reviewed, "errors": errors, "needed": rule.reviewed, "error_percent": rule.error_percent,
            "active": reviewed >= rule.reviewed and errors * 100 <= rule.error_percent * reviewed}


def adopt(db, now):
    """Eindeutige Vorschläge übernehmen: ein Anbieter, der die Sparte meldet, und der Name steht noch auf der Seite. Liefert geprüfte, übernommene, gescheiterte."""
    if not quality(db)["active"]:
        return 0, 0, 0
    checked = taken = failed = 0
    for item in suggestions(db)["open"]:
        checked += 1
        fitting = [candidate for candidate in item["candidates"] if candidate["declares"]]
        if len(fitting) != 1 or item["gone"] or item["id"] % tariff_rules.ADOPTION.sample_every == 0:
            continue
        entry = fitting[0]["entry"]
        known = db.execute("SELECT id FROM market_products WHERE line = ? AND provider = ? AND name = ? COLLATE NOCASE", (COMPARED, _provider(db, entry)["name"], item["name"])).fetchone()
        data = {"decision": "assign", "product_id": known["id"], "entry": entry} if known else {"decision": "new", "name": item["name"], "entry": entry}
        db.execute("SAVEPOINT adopt")
        try:
            decide(db, item["id"], data, tariff_rules.ACTOR, now)
            taken += 1
        except ValueError:
            db.execute("ROLLBACK TO adopt")
            failed += 1
        db.execute("RELEASE adopt")
    return checked, taken, failed


def automatic(db):
    """Von der Regel übernommene Tarife, in der Oberfläche als „automatisch erkannt“ gekennzeichnet."""
    return [dict(row) for row in db.execute("""SELECT d.product_id, p.provider, p.name, d.recorded_at FROM market_tariff_decisions d JOIN market_products p ON p.id = d.product_id
                                               WHERE d.recorded_by = ? ORDER BY d.id DESC LIMIT 50""", (tariff_rules.ACTOR,))]


def value_list(data):
    """Angaben zu mehreren Themen einer Seite. Die Prüfung je Angabe folgt beim Speichern."""
    data = fields(data, ("source_id", "url", "read_on", "values"), ("snapshot_id",))
    values = data["values"]
    if not isinstance(values, list) or not 0 < len(values) <= len(TOPICS):
        raise ValueError("Bitte mindestens eine Leistung angeben.")
    for item in values:
        fields(item, ("topic", "state", "location"), ("limit", "deductible"))
        amount(item.get("limit"), "Die Grenze")
    if len({str(item["topic"]) for item in values}) != len(values):
        raise ValueError("Jedes Thema darf nur einmal vorkommen.")
    return data
