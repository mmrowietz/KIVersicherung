"""Marktkatalog in ``market.db``, getrennt von Kunden, Verträgen und eigenen Tarifen."""
import json
from datetime import datetime, timedelta
from pathlib import Path

from ..modules.market import directory, landscape, models, providers, register_file, repository, tariffs
from ..modules.market.lines import COMPARED
from ..modules.market.repository import UnknownEntry  # noqa: F401 - Teil der Schnittstelle
from . import clock
from .own_files import OwnDatabase, immutable
from .paths import market_path

CAPTURES = Path(__file__).resolve().parents[1] / "modules" / "market" / "captures"
_TABLES = ("market_sources", "market_source_reviews", "market_products", "market_values", "market_snapshots", "market_fetches", "market_fetch_results")
_TABLES_V2 = ("market_register_imports", "market_insurers", "market_pages", "market_page_checks")
_TABLES_V3 = ("market_provider_imports", "market_providers", "market_places")
_TABLES_V4 = ("market_tariff_scans", "market_tariff_suggestions", "market_tariff_decisions", "market_product_providers")
REGISTER_DAYS, PAGE_DAYS, RETRY_DAYS = 7, 30, 1  # Abstände der regelmäßigen Abrufe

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

_V2 = """
ALTER TABLE market_products ADD COLUMN insurer TEXT;
ALTER TABLE market_snapshots ADD COLUMN text_sha256 TEXT;
CREATE INDEX market_products_insurer ON market_products(insurer);
CREATE INDEX market_fetches_url ON market_fetches(source_id, url, id);
CREATE TABLE market_register_imports (
    id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES market_sources(id), snapshot_id INTEGER NOT NULL REFERENCES market_snapshots(id),
    origin TEXT NOT NULL CHECK (origin IN ('fetch', 'file')), rules TEXT NOT NULL, entries INTEGER NOT NULL CHECK (entries > 0),
    added INTEGER NOT NULL, changed INTEGER NOT NULL, ended INTEGER NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE TABLE market_insurers (
    id INTEGER PRIMARY KEY, import_id INTEGER NOT NULL REFERENCES market_register_imports(id), entry TEXT NOT NULL, name TEXT NOT NULL, home_country TEXT NOT NULL,
    identifier TEXT NOT NULL, lei TEXT, access TEXT NOT NULL, commercial_name TEXT, website TEXT, started TEXT, present INTEGER NOT NULL CHECK (present IN (0, 1))
);
CREATE INDEX market_insurers_entry ON market_insurers(entry, id);
CREATE TABLE market_pages (
    id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES market_products(id), source_id INTEGER NOT NULL REFERENCES market_sources(id),
    url TEXT NOT NULL, kind TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, UNIQUE (product_id, url)
);
CREATE INDEX market_pages_source ON market_pages(source_id, url);
CREATE TABLE market_page_checks (
    id INTEGER PRIMARY KEY, page_id INTEGER NOT NULL REFERENCES market_pages(id), snapshot_id INTEGER NOT NULL REFERENCES market_snapshots(id),
    recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX market_page_checks_page ON market_page_checks(page_id, id);
""" + immutable(_TABLES_V2, "Einträge des Marktkatalogs werden nicht geändert.")

_V3 = """
CREATE TABLE market_provider_imports (id INTEGER PRIMARY KEY, file TEXT NOT NULL UNIQUE, read_on TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL);
CREATE TABLE market_providers (
    id INTEGER PRIMARY KEY, import_id INTEGER NOT NULL REFERENCES market_provider_imports(id), entry TEXT NOT NULL, name TEXT NOT NULL,
    website TEXT, site TEXT, lines TEXT NOT NULL, present INTEGER NOT NULL CHECK (present IN (0, 1))
);
CREATE INDEX market_providers_entry ON market_providers(entry, id);
CREATE TABLE market_places (
    id INTEGER PRIMARY KEY, import_id INTEGER NOT NULL REFERENCES market_provider_imports(id), site TEXT NOT NULL, url TEXT NOT NULL, line TEXT NOT NULL,
    kind TEXT NOT NULL, title TEXT NOT NULL, method TEXT NOT NULL, documents INTEGER NOT NULL, present INTEGER NOT NULL CHECK (present IN (0, 1))
);
CREATE INDEX market_places_address ON market_places(site, url, line, id);
""" + immutable(_TABLES_V3, "Einträge des Marktkatalogs werden nicht geändert.")

_V4 = """
CREATE TABLE market_tariff_scans (
    id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES market_sources(id), url TEXT NOT NULL, snapshot_id INTEGER NOT NULL REFERENCES market_snapshots(id),
    rules TEXT NOT NULL, found TEXT NOT NULL CHECK (json_valid(found)), recorded_at TEXT NOT NULL, UNIQUE (url, snapshot_id, rules)
);
CREATE TABLE market_tariff_suggestions (
    id INTEGER PRIMARY KEY, scan_id INTEGER NOT NULL REFERENCES market_tariff_scans(id), url TEXT NOT NULL, name TEXT NOT NULL, name_key TEXT NOT NULL,
    recorded_at TEXT NOT NULL, UNIQUE (url, name_key)
);
CREATE TABLE market_tariff_decisions (
    id INTEGER PRIMARY KEY, suggestion_id INTEGER NOT NULL UNIQUE REFERENCES market_tariff_suggestions(id), decision TEXT NOT NULL CHECK (decision IN ('accepted', 'assigned', 'rejected')),
    product_id INTEGER REFERENCES market_products(id), reason TEXT, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL,
    CHECK ((decision = 'rejected') = (product_id IS NULL)), CHECK ((decision = 'rejected') = (reason IS NOT NULL))
);
CREATE INDEX market_tariff_decisions_product ON market_tariff_decisions(product_id, id);
CREATE TABLE market_product_providers (
    id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES market_products(id), entry TEXT NOT NULL, recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX market_fetches_address ON market_fetches(url, id);
CREATE INDEX market_product_providers_product ON market_product_providers(product_id, id);
""" + immutable(_TABLES_V4, "Einträge des Marktkatalogs werden nicht geändert.")

_DATABASE = OwnDatabase(market_path, (_V1, _V2, _V3, _V4), "Der Marktkatalog")
writing, reading = _DATABASE.writing, _DATABASE.reading


def overview():
    with reading() as db:
        return {"products": repository.products(db) if db else [], "sources": repository.sources(db) if db else []}


def privathaftpflicht_landscape():
    with reading() as db:
        return landscape.build(db) if db else landscape.build_empty()


def product_history(product_id):
    with reading() as db:
        if db is None:
            raise UnknownEntry("Dieser Tarif ist nicht bekannt.")
        item = directory.details(db, product_id)
        if not item["compared"]:
            return item | {"provider_link": None, "candidates": [], "suggested": None}
        pages = [page["url"] for page in item["pages"]] + [value["url"] for value in item["history"]]
        found = tariffs.suggested(db, product_id)
        return item | {"provider_link": tariffs.linked(db, product_id), "candidates": tariffs.candidates(db, pages),
                       "suggested": found and {**found, "read_on": clock.business_day(found["fetched_at"])}}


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
        if values["insurer"]:
            directory.insurer(db, values["insurer"])
        return repository.add_product(db, values, actor, clock.utc_now())


def add_value(product_id, data, actor):
    data = dict(models.fields(data, ("source_id", "topic", "state", "url", "location", "read_on"), ("limit", "deductible", "note", "edition")))
    source_id = data.pop("source_id")
    with writing() as db:
        source = repository.find_source(db, source_id if type(source_id) is int else -1)
        found = repository.add_value(db, product_id, source["id"], models.value(data, clock.today(), source["host"], repository.find_product(db, product_id)["line"]), actor, clock.utc_now())
        if found is None:
            raise ValueError("Diese Angabe ist bereits gespeichert.")
        return found


def add_values(product_id, data, actor):
    """Mehrere Angaben derselben Seite in einem Schritt. Stammen sie aus dem gezeigten Inhalt, gilt dieser als geprüft."""
    data = tariffs.value_list(data)
    source_id, snapshot_id, now = data["source_id"], data.get("snapshot_id"), clock.utc_now()
    with writing() as db:
        product, source = repository.find_product(db, product_id), repository.find_source(db, source_id if type(source_id) is int else -1)
        if product["line"] != COMPARED:
            raise ValueError("Leistungen gesammelt zu erfassen geht nur in der Sparte mit Vergleichsthemen.")
        added = 0
        for item in data["values"]:
            values = models.value({**item, "url": data["url"], "read_on": data["read_on"]}, clock.today(), source["host"], product["line"])
            added += repository.add_value(db, product_id, source["id"], values, actor, now) is not None
        if snapshot_id is not None:
            for page in directory.open_pages(db, product_id, data["url"], snapshot_id):
                directory.check_page(db, page, snapshot_id, actor, now)
    return added


def add_place_sources(actor):
    with writing() as db:
        return tariffs.add_place_sources(db, actor, clock.utc_now())


def next_address(source_id):
    with reading() as db:
        if db is None:
            raise UnknownEntry("Diese Quelle ist nicht bekannt.")
        repository.find_source(db, source_id)
        return tariffs.next_address(db, source_id)


def scan_tariffs():
    """Wertet neue Inhalte aus, nach einer Regeländerung auch die gespeicherten. Liefert die Zahl neuer Vorschläge."""
    with reading() as db:
        if db is None or not tariffs.pending(db):
            return 0
    with writing() as db:
        return tariffs.scan(db, clock.utc_now())


def tariff_suggestions():
    with reading() as db:
        if not db:
            return {"open": [], "gone": [], "products": [], "automatic": [], "quality": None}
        return tariffs.suggestions(db) | {"automatic": tariffs.automatic(db), "quality": tariffs.quality(db)}


def decide_tariff(suggestion_id, data, actor):
    with writing() as db:
        return tariffs.decide(db, suggestion_id, data, actor, clock.utc_now())


def adopt_tariffs():
    """Tageslauf (E43): nur wenn schon eine Datei besteht."""
    with reading() as db:
        if not db:
            return 0, 0, 0
    with writing() as db:
        return tariffs.adopt(db, clock.utc_now())


def link_product(product_id, entry, actor):
    with writing() as db:
        found = tariffs.link(db, product_id, entry, actor, clock.utc_now())
        if found is None:
            raise ValueError("Der Tarif ist schon mit diesem Anbieter verknüpft.")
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
                known = db.execute("SELECT id FROM market_products WHERE provider = ? AND name = ? AND line = ?", (values["provider"], values["name"], values["line"])).fetchone()
                product_id = known["id"] if known else repository.add_product(db, values, actor, now)
                for topic, value in item["values"].items():
                    if db.execute("SELECT 1 FROM market_values WHERE product_id = ? AND topic = ?", (product_id, topic)).fetchone():
                        continue
                    source_id = sources[value["source"]]
                    checked = models.value({"topic": topic, "read_on": data["read_on"], "url": repository.find_source(db, source_id)["url"],
                                            **{key: entry for key, entry in value.items() if key != "source"}}, today, repository.find_source(db, source_id)["host"])
                    repository.add_value(db, product_id, source_id, checked, actor, now)
                    added += 1
        for path in sorted(providers.FILES.glob("*.json")):
            added += providers.import_file(db, path.name, path.read_text(encoding="utf-8"), actor, now)
    return added


_EMPTY = {"total": 0, "page": 1, "pages": 1}


def insurers(text, access, page):
    with reading() as db:
        if db is None:
            return _EMPTY | {"insurers": [], "import": None, "register": {"source": None, "fetchable": False}}
        return directory.insurers(db, text, access, page) | {"import": directory.last_import(db), "register": directory.register_status(db)}


def provider_list(text, line, found, page):
    with reading() as db:
        return providers.search(db, text, line, found, page) if db else _EMPTY | {"counts": dict.fromkeys(providers.FOUND, 0), "read_on": None, "providers": []}


def catalogue(text, line, benefit, to_check, page):
    with reading() as db:
        return directory.catalogue(db, text, line, benefit, to_check, page) if db else _EMPTY | {"products": []}


def add_page(product_id, data, actor):
    with writing() as db:
        values = models.page(data, lambda source_id: repository.find_source(db, source_id)["host"])
        return directory.add_page(db, product_id, values["source_id"], values["url"], values["kind"], actor, clock.utc_now())


def check_page(page_id, snapshot_id, actor):
    with writing() as db:
        return directory.check_page(db, page_id, snapshot_id, actor, clock.utc_now())


def page_content(page_id):
    """Seite und ihr neuester gespeicherter Inhalt oder ``None``."""
    with reading() as db:
        if db is None:
            raise UnknownEntry("Diese Seite ist nicht bekannt.")
        return directory.content(db, page_id)


def register_source():
    with reading() as db:
        source = db and directory.register_source(db)
        if not source:
            raise UnknownEntry("Es ist kein Verzeichnis der Versicherer eingetragen. Bitte zuerst die mitgelieferten Angaben übernehmen.")
        return dict(source)


def import_register_snapshot(source_id, actor):
    """Übernimmt den zuletzt abgerufenen Inhalt der Quelle."""
    with writing() as db:
        row = db.execute("""SELECT s.id, s.content FROM market_fetches f JOIN market_fetch_results r ON r.fetch_id = f.id JOIN market_snapshots s ON s.id = r.snapshot_id
                            WHERE f.source_id = ? ORDER BY f.id DESC LIMIT 1""", (source_id,)).fetchone()
        return directory.import_insurers(db, source_id, row["id"], register_file.insurers(row["content"], clock.today()), "fetch", actor, clock.utc_now())


def import_register_file(content, actor):
    found, source, now = register_file.insurers(content, clock.today()), register_source(), clock.utc_now()
    with writing() as db:
        snapshot_id, _ = repository.add_snapshot(db, source["id"], content, "text/csv", now)
        return directory.import_insurers(db, source["id"], snapshot_id, found, "file", actor, now)


def due():
    now = datetime.fromisoformat(clock.utc_now())
    with reading() as db:
        return directory.due(db, *(clock.recorded_cutoff((now - timedelta(days=days)).isoformat()) for days in (REGISTER_DAYS, PAGE_DAYS, RETRY_DAYS)), tariffs.watched(db)) if db else []


def begin_fetch(source_id, url, actor):
    with writing() as db:
        source, now = repository.find_source(db, source_id), clock.utc_now()
        return repository.begin_fetch(db, source_id, models.address(url, source["host"]), actor, now, clock.day_start(clock.today()),
                                      lambda seconds: clock.recorded_cutoff((datetime.fromisoformat(now) - timedelta(seconds=seconds)).isoformat()))


def finish_fetch(fetch_id, outcome, detail="", content=None, media_type=None, text_digest=None):
    with writing() as db:
        return repository.finish_fetch(db, fetch_id, outcome, detail, clock.utc_now(), content, media_type, text_digest)
