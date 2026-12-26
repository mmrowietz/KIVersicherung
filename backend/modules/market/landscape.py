"""Privathaftpflicht im Überblick: Anbieter, ihre Tarife und ob Produktinformationen und Leistungen bekannt sind.

Reine Auswertung des Marktkatalogs. Sie speichert nichts und ändert keinen Bestand.
Ein Tarif gehört zum verknüpften Anbieter, ohne Verknüpfung zum Anbieter mit genau gleichem Namen. Passt keiner,
bleibt der Tarif unter seinem eingetragenen Anbieternamen stehen.
"""
from .lines import COMPARED
from .providers import _BELONGS, _PLACES, _PROVIDERS
from .tariffs import STAGES, links, stage_finder
from .topics import TOPICS

INFO = {"documents": "Bedingungen oder Informationsblätter", "product": "Produktseite", "none": "Keine Fundstelle"}
BENEFITS = {"complete": "Alle Leistungen erfasst", "partial": "Teilweise erfasst", "none": "Nicht erfasst"}
_RANK = {"documents": 2, "product": 1, "none": 0}
_BEST = {"complete": 2, "partial": 1, "none": 0}
_CURRENT_VALUES = "SELECT MAX(id) FROM market_values GROUP BY product_id, topic"


def build_empty():
    """Ohne Marktdatenbank: keine Teilnehmer, aber dieselbe Form."""
    return {"read_on": None, "participants": [], "total": 0, "declared": 0, "counts": {"info": {key: 0 for key in INFO}, "benefits": {key: 0 for key in BENEFITS}, "stages": {key: 0 for key in STAGES}},
            "topics": [{"key": key, "label": topic.label} for key, topic in TOPICS.items()], "info": INFO, "benefit_labels": BENEFITS, "stage_labels": STAGES}


def benefits(states):
    """Leistungsstand eines Tarifs aus dem aktuellen Angaben je Vergleichsthema (Thema -> Zustand)."""
    if not states:
        return "none"
    settled = all(state in ("insured", "not_insured") for state in states.values())
    return "complete" if settled and len(states) == len(TOPICS) else "partial"


def _best(values, rank):
    return max(values, key=lambda value: rank[value]) if values else "none"


def _place(row):
    return {"kind": row["kind"], "title": row["title"], "url": row["url"], "documents": row["documents"]}


def build(db):
    """Teilnehmer der Privathaftpflicht mit Fundstellen und Tarifen. Tarife ohne passenden Anbieter stehen eigen da."""
    read_on = db.execute("SELECT read_on FROM market_provider_imports ORDER BY id DESC LIMIT 1").fetchone()
    providers = [dict(row) for row in db.execute(f"SELECT * FROM ({_PROVIDERS}) WHERE instr(lines, ' {COMPARED} ') > 0 ORDER BY name")]
    places = {}
    for row in db.execute(f"""SELECT p.entry, f.kind, f.title, f.url, f.documents FROM ({_PROVIDERS}) p JOIN ({_PLACES}) f ON {_BELONGS}
                             WHERE f.line IN ('', ?) ORDER BY f.kind, f.title""", (COMPARED,)):
        places.setdefault(row["entry"], []).append(_place(row))
    products = [dict(row) for row in db.execute("SELECT id, provider, name FROM market_products WHERE line = ? ORDER BY provider, name", (COMPARED,))]
    states, sources = {}, {}
    for row in db.execute(f"SELECT product_id, topic, state, url FROM market_values WHERE id IN ({_CURRENT_VALUES})"):
        states.setdefault(row["product_id"], {})[row["topic"]] = row["state"]
        sources.setdefault(row["product_id"], {})[row["url"]] = True
    names, entries, linked, stage = {item["name"] for item in providers}, {item["entry"] for item in providers}, links(db), stage_finder(db)
    for product in products:
        product["entry"] = linked.get(product["id"]) if linked.get(product["id"]) in entries else None
    participants = []
    for item in providers:
        mine = [product for product in products if (product["entry"] == item["entry"] if product["entry"] else product["provider"] == item["name"])]
        participants.append(_participant(f"gdv:{item['entry']}", item["name"], item["website"], True, places.get(item["entry"], []), mine, states, stage))
    free = [product for product in products if not product["entry"] and product["provider"] not in names]
    for name in sorted({product["provider"] for product in free}):
        mine = [product for product in free if product["provider"] == name]
        pages = [{"kind": "product", "title": "Quelle eines erfassten Tarifs", "url": url, "documents": 0}
                 for product in mine for url in sources.get(product["id"], {})]
        participants.append(_participant(f"eingetragen:{name}", name, None, False, pages, mine, states, stage))
    counts = {"info": {key: 0 for key in INFO}, "benefits": {key: 0 for key in BENEFITS}, "stages": {key: 0 for key in STAGES}}
    for item in participants:
        counts["info"][item["info"]] += 1
        counts["benefits"][item["benefits"]] += 1
        counts["stages"][item["stage"]] += 1
    return {"read_on": read_on and read_on["read_on"], "participants": participants, "total": len(participants), "declared": len(providers),
            "counts": counts, "topics": [{"key": key, "label": topic.label} for key, topic in TOPICS.items()], "info": INFO, "benefit_labels": BENEFITS, "stage_labels": STAGES}


def _participant(key, name, website, declared, places, mine, states, stage):
    rows = []
    for product in mine:
        current = states.get(product["id"], {})
        rows.append({"id": product["id"], "name": product["name"], "benefits": benefits(current), "states": current,
                     "recorded": len(current)})
    info = _best([place["kind"] if place["kind"] == "documents" else "product" for place in places], _RANK)
    return {"key": key, "name": name, "website": website, "declared": declared, "info": info, "places": places,
            "stage": stage(website, [place["url"] for place in places if place["kind"] == "product"], bool(mine)), "products": rows, "benefits": _best([row["benefits"] for row in rows], _BEST)}
