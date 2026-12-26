"""Marktkatalog in ``market.db``, getrennt von Kunden, Verträgen und eigenen Tarifen."""
import json
from datetime import datetime, timedelta
from pathlib import Path

from ..modules.market import models, repository
from ..modules.market.repository import UnknownEntry  # noqa: F401 - Teil der Schnittstelle
from . import clock
from .own_files import OwnDatabase, immutable
from .paths import market_path

CAPTURES = Path(__file__).resolve().parents[1] / "modules" / "market" / "captures"
_TABLES = ("market_sources", "market_source_reviews", "market_products", "market_values", "market_snapshots", "market_fetches", "market_fetch_results")

_V1 = """
CREATE TABLE market_sources (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, url TEXT NOT NULL UNIQUE, host TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE TABLE market_source_reviews (
    id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES market_sources(id),
    robots TEXT NOT NULL CHECK (robots IN ('allowed', 'disallowed', 'missing', 'unread')), terms TEXT NOT NULL CHECK (terms IN ('permitted', 'silent', 'forbidden', 'unread')),
    terms_url TEXT, decision TEXT NOT NULL CHECK (decision IN ('approved', 'manual', 'rejected')), reason TEXT NOT NULL,
    max_per_day INTEGER, min_interval INTEGER, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL,
    CHECK (decision <> 'approved' OR (terms NOT IN ('forbidden', 'unread') AND robots <> 'unread' AND max_per_day > 0 AND min_interval > 0))
);
CREATE INDEX market_source_reviews_source ON market_source_reviews(source_id, id);
CREATE TABLE market_products (
    id INTEGER PRIMARY KEY, provider TEXT NOT NULL, name TEXT NOT NULL, line TEXT NOT NULL, market TEXT NOT NULL,
    recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, UNIQUE (provider, name, line, market)
);
CREATE TABLE market_values (
    id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES market_products(id), topic TEXT NOT NULL, topics TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('insured', 'not_insured', 'unknown')), limit_amount TEXT, deductible TEXT, currency TEXT NOT NULL, note TEXT,
    source_id INTEGER NOT NULL REFERENCES market_sources(id), url TEXT NOT NULL, location TEXT NOT NULL CHECK (location <> ''), edition TEXT, read_on TEXT NOT NULL,
    recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL,
    CHECK (state = 'insured' OR (limit_amount IS NULL AND deductible IS NULL))
);
CREATE INDEX market_values_product ON market_values(product_id, topic, id);
CREATE TABLE market_snapshots (
    id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES market_sources(id), sha256 TEXT NOT NULL, media_type TEXT NOT NULL, content BLOB NOT NULL,
    recorded_at TEXT NOT NULL, UNIQUE (source_id, sha256)
);
CREATE TABLE market_fetches (
    id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES market_sources(id), review_id INTEGER NOT NULL REFERENCES market_source_reviews(id),
    url TEXT NOT NULL, started_by TEXT NOT NULL, started_at TEXT NOT NULL
);
CREATE INDEX market_fetches_source ON market_fetches(source_id, started_at);
CREATE TRIGGER market_fetches_need_approval BEFORE INSERT ON market_fetches
WHEN NOT EXISTS (SELECT 1 FROM market_source_reviews WHERE id = NEW.review_id AND source_id = NEW.source_id AND decision = 'approved'
                 AND id = (SELECT MAX(id) FROM market_source_reviews WHERE source_id = NEW.source_id))
BEGIN SELECT RAISE(ABORT, 'Ohne freigegebene Quelle startet kein Abruf.'); END;
CREATE TABLE market_fetch_results (
    fetch_id INTEGER PRIMARY KEY REFERENCES market_fetches(id), outcome TEXT NOT NULL CHECK (outcome IN ('new', 'unchanged', 'failed', 'blocked')),
    detail TEXT NOT NULL, snapshot_id INTEGER REFERENCES market_snapshots(id), recorded_at TEXT NOT NULL,
    CHECK ((outcome IN ('new', 'unchanged')) = (snapshot_id IS NOT NULL))
);
""" + immutable(_TABLES, "Einträge des Marktkatalogs werden nicht geändert.")

_DATABASE = OwnDatabase(market_path, (_V1,), "Der Marktkatalog")
writing, reading = _DATABASE.writing, _DATABASE.reading


def overview():
    with reading() as db:
        return {"products": repository.products(db) if db else [], "sources": repository.sources(db) if db else []}


def product_history(product_id):
    with reading() as db:
        if db is None:
            raise UnknownEntry("Dieser Tarif ist nicht bekannt.")
        return repository.history(db, product_id)


def add_source(data, actor):
    values = models.source(data)
    with writing() as db:
        return repository.add_source(db, values, actor, clock.utc_now())


def review_source(source_id, data, actor):
    values = models.review(data)
    with writing() as db:
        return repository.add_review(db, source_id, values, actor, clock.utc_now())


def add_product(data, actor):
    values = models.product(data)
    with writing() as db:
        return repository.add_product(db, values, actor, clock.utc_now())


def add_value(product_id, data, actor):
    data = dict(models.fields(data, ("source_id", "topic", "state", "url", "location", "read_on"), ("limit", "deductible", "note", "edition")))
    source_id = data.pop("source_id")
    with writing() as db:
        source = repository.find_source(db, source_id if type(source_id) is int else -1)
        found = repository.add_value(db, product_id, source["id"], models.value(data, clock.today(), source["host"]), actor, clock.utc_now())
        if found is None:
            raise ValueError("Diese Angabe ist bereits gespeichert.")
        return found


def import_captures(actor):
    """Übernimmt die mitgelieferten, von Hand gelesenen Angaben. Ein zweiter Lauf ändert nichts, spätere eigene Einträge bleiben gültig."""
    added = 0
    with writing() as db:
        now, today = clock.utc_now(), clock.today()
        for path in sorted(CAPTURES.glob("*.json")):
            data, sources = json.loads(path.read_text(encoding="utf-8")), {}
            for entry in data["sources"]:
                values, review = models.source(entry["source"]), models.review(entry["review"])
                if review["decision"] == "approved":
                    raise ValueError("Mitgelieferte Angaben geben keine Quelle frei.")
                known = db.execute("SELECT id FROM market_sources WHERE url = ?", (values["url"],)).fetchone()
                sources[entry["key"]] = known["id"] if known else repository.add_source(db, values, actor, now)
                if not known:
                    repository.add_review(db, sources[entry["key"]], review, actor, now)
                    added += 1
            for item in data["products"]:
                values = models.product({"provider": item["provider"], "name": item["name"]})
                known = db.execute("SELECT id FROM market_products WHERE provider = ? AND name = ?", tuple(values.values())).fetchone()
                product_id = known["id"] if known else repository.add_product(db, values, actor, now)
                for topic, value in item["values"].items():
                    if db.execute("SELECT 1 FROM market_values WHERE product_id = ? AND topic = ?", (product_id, topic)).fetchone():
                        continue
                    source_id = sources[value["source"]]
                    checked = models.value({"topic": topic, "read_on": data["read_on"], "url": repository.find_source(db, source_id)["url"],
                                            **{key: entry for key, entry in value.items() if key != "source"}}, today, repository.find_source(db, source_id)["host"])
                    repository.add_value(db, product_id, source_id, checked, actor, now)
                    added += 1
    return added


def begin_fetch(source_id, url, actor):
    with writing() as db:
        source, now = repository.find_source(db, source_id), clock.utc_now()
        return repository.begin_fetch(db, source_id, models.address(url, source["host"]), actor, now, clock.day_start(clock.today()),
                                      lambda seconds: clock.recorded_cutoff((datetime.fromisoformat(now) - timedelta(seconds=seconds)).isoformat()))


def finish_fetch(fetch_id, outcome, detail="", content=None, media_type=None):
    with writing() as db:
        return repository.finish_fetch(db, fetch_id, outcome, detail, clock.utc_now(), content, media_type)
