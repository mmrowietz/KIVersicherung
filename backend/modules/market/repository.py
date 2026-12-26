"""Zeilen des Marktkatalogs in ``market.db``. Einträge werden nur ergänzt, der neueste gilt."""
import hashlib

from .models import DECISIONS, KINDS, ROBOTS, TERMS
from .lines import COMPARED, topics_version
from .topics import STATES


class UnknownEntry(LookupError):
    pass


def _insert(db, table, values):
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", tuple(values.values())).lastrowid


def find_source(db, source_id):
    row = db.execute("SELECT * FROM market_sources WHERE id = ?", (source_id,)).fetchone()
    if row is None:
        raise UnknownEntry("Diese Quelle ist nicht bekannt.")
    return row


def latest_review(db, source_id):
    return db.execute("SELECT * FROM market_source_reviews WHERE source_id = ? ORDER BY id DESC LIMIT 1", (source_id,)).fetchone()


def add_source(db, values, actor, now):
    if db.execute("SELECT 1 FROM market_sources WHERE url = ?", (values["url"],)).fetchone():
        raise ValueError("Diese Quelle ist bereits eingetragen.")
    return _insert(db, "market_sources", {**values, "recorded_by": actor, "recorded_at": now})


def add_review(db, source_id, values, actor, now):
    find_source(db, source_id)
    return _insert(db, "market_source_reviews", {"source_id": source_id, **values, "recorded_by": actor, "recorded_at": now})


def add_product(db, values, actor, now):
    if db.execute("SELECT 1 FROM market_products WHERE provider = ? AND name = ? AND line = ? AND market = 'DE'", (values["provider"], values["name"], values["line"])).fetchone():
        raise ValueError("Dieser Tarif ist bereits eingetragen.")
    return _insert(db, "market_products", {**values, "market": "DE", "recorded_by": actor, "recorded_at": now})


def find_product(db, product_id):
    row = db.execute("SELECT * FROM market_products WHERE id = ?", (product_id,)).fetchone()
    if row is None:
        raise UnknownEntry("Dieser Tarif ist nicht bekannt.")
    return row


_SAME = ("state", "limit_amount", "deductible", "note", "url", "location", "edition", "read_on", "source_id")


def add_value(db, product_id, source_id, values, actor, now):
    """``None``, wenn genau diese Angabe schon gilt."""
    line = find_product(db, product_id)["line"]
    values = {**values, "source_id": source_id}
    if line != COMPARED:  # Gleiche Leistung in anderer Schreibweise bleibt dieselbe
        names = (row["topic"] for row in db.execute("SELECT DISTINCT topic FROM market_values WHERE product_id = ?", (product_id,)))
        values["topic"] = next((name for name in names if name.casefold() == values["topic"].casefold()), values["topic"])
    known = db.execute("SELECT * FROM market_values WHERE product_id = ? AND topic = ? ORDER BY id DESC LIMIT 1", (product_id, values["topic"])).fetchone()
    if known and all(known[name] == values[name] for name in _SAME):
        return None
    if known and values["read_on"] < known["read_on"]:
        raise ValueError("Zu diesem Thema gibt es schon eine später gelesene Angabe.")
    return _insert(db, "market_values", {"product_id": product_id, **values, "topics": topics_version(line), "recorded_by": actor, "recorded_at": now})


def _value(row):
    return {**{key: row[key] for key in ("topic", "state", "deductible", "currency", "note", "url", "location", "edition", "read_on", "recorded_by", "recorded_at")},
            "limit": row["limit_amount"], "state_label": STATES[row["state"]], "source": row["source_name"]}


def products(db):
    """Tarife der Sparte mit Vergleichsthemen."""
    found = [dict(row) for row in db.execute("SELECT id, provider, name, line, market FROM market_products WHERE line = ? ORDER BY provider, id", (COMPARED,))]
    values = {}
    for row in db.execute("""SELECT v.*, s.name AS source_name FROM market_values v JOIN market_sources s ON s.id = v.source_id
                             WHERE v.id IN (SELECT MAX(id) FROM market_values GROUP BY product_id, topic)"""):
        values.setdefault(row["product_id"], {})[row["topic"]] = _value(row)
    return [dict(item, values=values.get(item["id"], {})) for item in found]


def _blocked(db, review):
    return review is not None and db.execute("""SELECT 1 FROM market_fetch_results r JOIN market_fetches f ON f.id = r.fetch_id
        WHERE f.review_id = ? AND r.outcome = 'blocked'""", (review["id"],)).fetchone() is not None


def sources(db):
    result = []
    for row in db.execute("SELECT * FROM market_sources ORDER BY name, id").fetchall():
        review = latest_review(db, row["id"])
        fetches = db.execute("SELECT COUNT(*) AS n, MAX(started_at) AS last FROM market_fetches WHERE source_id = ?", (row["id"],)).fetchone()
        result.append({"id": row["id"], "name": row["name"], "kind": row["kind"], "kind_label": KINDS[row["kind"]], "url": row["url"], "fetches": fetches["n"], "last_fetch": fetches["last"],
                       "blocked": _blocked(db, review), "review": review and {
                           "decision": review["decision"], "decision_label": DECISIONS[review["decision"]], "robots": ROBOTS[review["robots"]], "terms": TERMS[review["terms"]],
                           "terms_url": review["terms_url"], "reason": review["reason"], "max_per_day": review["max_per_day"], "min_interval": review["min_interval"],
                           "recorded_by": review["recorded_by"], "recorded_at": review["recorded_at"]}})
    return result


def begin_fetch(db, source_id, url, actor, now, day_start, earliest):
    """Trägt den Abruf ein, bevor er beginnt. ``earliest(sekunden)`` liefert den Zeitpunkt, vor dem der letzte Abruf begonnen haben muss."""
    find_source(db, source_id)
    review = latest_review(db, source_id)
    if review is None or review["decision"] != "approved":
        raise ValueError("Diese Quelle ist nicht für Abrufe freigegeben.")
    if _blocked(db, review):
        raise ValueError("Die Quelle hat den letzten Abruf abgewiesen. Weitere Abrufe brauchen eine neue Prüfung.")
    if db.execute("SELECT COUNT(*) FROM market_fetches WHERE source_id = ? AND started_at >= ?", (source_id, day_start)).fetchone()[0] >= review["max_per_day"]:
        raise ValueError("Die Zahl der Abrufe für heute ist erreicht.")
    if db.execute("SELECT 1 FROM market_fetches WHERE source_id = ? AND started_at > ?", (source_id, earliest(review["min_interval"]))).fetchone():
        raise ValueError(f"Zwischen zwei Abrufen liegen mindestens {review['min_interval']} Sekunden.")
    return _insert(db, "market_fetches", {"source_id": source_id, "review_id": review["id"], "url": url, "started_by": actor, "started_at": now})


def add_snapshot(db, source_id, content, media_type, now, text_digest=None):
    digest = hashlib.sha256(content).hexdigest()
    known = db.execute("SELECT id FROM market_snapshots WHERE source_id = ? AND sha256 = ?", (source_id, digest)).fetchone()
    return (known["id"], False) if known else (_insert(db, "market_snapshots", {
        "source_id": source_id, "sha256": digest, "media_type": media_type or "", "content": content, "recorded_at": now, "text_sha256": text_digest}), True)


def finish_fetch(db, fetch_id, outcome, detail, now, content=None, media_type=None, text_digest=None):
    """Gleicher Inhalt wird nur einmal gespeichert."""
    snapshot_id = None
    if content is not None:
        source_id = db.execute("SELECT source_id FROM market_fetches WHERE id = ?", (fetch_id,)).fetchone()["source_id"]
        snapshot_id, new = add_snapshot(db, source_id, content, media_type, now, text_digest)
        outcome = "new" if new else "unchanged"
    _insert(db, "market_fetch_results", {"fetch_id": fetch_id, "outcome": outcome, "detail": detail, "snapshot_id": snapshot_id, "recorded_at": now})
    return outcome
