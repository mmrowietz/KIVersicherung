"""Produktentwicklung in ``analysis.db``: erzeugte Schäden, Leistungsideen, As-if-Auswertungen, künstliche Tarife und Preisschätzungen.

Die Ablage öffnet nie den Vertragsbestand. Alle Zeilen sind unveränderlich, eine neue Rechnung ergibt einen neuen Eintrag.
"""
import json

from ..modules.analytics import as_if, benefit_prices, claim_samples, tariff_samples
from ..modules.claims import coverage as assignment
from ..modules.products import coverage_features
from ..modules.products.demo_tariff import DETAILED_DEMO_VERSION as PRODUCT  # Neueste Version mit gegliederten Leistungen
from . import clock
from .own_files import OwnDatabase, immutable
from .paths import analysis_path

SHOWN = 20  # Neueste Einträge je Art
RULE_ACTOR = "Rechenregel"
TABLES = ("claim_samples", "claim_sample_cases", "benefit_ideas", "benefit_simulations", "tariff_samples", "tariff_sample_tariffs", "benefit_price_estimates")
_BY = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL"
_V1 = f"""
CREATE TABLE claim_samples (
    id INTEGER PRIMARY KEY, contracts INTEGER NOT NULL, years INTEGER NOT NULL, seed INTEGER NOT NULL, ruleset TEXT NOT NULL, feature_version TEXT NOT NULL,
    cases INTEGER NOT NULL, {_BY}, UNIQUE (contracts, years, seed, ruleset, feature_version)
);
CREATE TABLE claim_sample_cases (
    id INTEGER PRIMARY KEY, sample_id INTEGER NOT NULL REFERENCES claim_samples(id), facts TEXT NOT NULL CHECK (json_valid(facts)), amount TEXT NOT NULL
);
CREATE INDEX claim_sample_cases_sample ON claim_sample_cases(sample_id);
CREATE TABLE benefit_ideas (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, definition TEXT NOT NULL CHECK (json_valid(definition)), product_id TEXT NOT NULL, product_version TEXT NOT NULL,
    feature_version TEXT NOT NULL, {_BY}
);
CREATE TABLE benefit_simulations (
    id INTEGER PRIMARY KEY, idea_id INTEGER NOT NULL REFERENCES benefit_ideas(id), sample_id INTEGER NOT NULL REFERENCES claim_samples(id),
    product_version TEXT NOT NULL, ruleset TEXT NOT NULL, assignment_ruleset TEXT NOT NULL, result TEXT NOT NULL CHECK (json_valid(result)), {_BY}
);
CREATE INDEX benefit_simulations_idea ON benefit_simulations(idea_id);
CREATE TABLE tariff_samples (
    id INTEGER PRIMARY KEY, providers INTEGER NOT NULL, seed INTEGER NOT NULL, ruleset TEXT NOT NULL, profiles TEXT NOT NULL CHECK (json_valid(profiles)),
    given TEXT NOT NULL CHECK (json_valid(given)), {_BY}, UNIQUE (providers, seed, ruleset)
);
CREATE TABLE tariff_sample_tariffs (
    id INTEGER PRIMARY KEY, sample_id INTEGER NOT NULL REFERENCES tariff_samples(id), provider TEXT NOT NULL, tariff TEXT NOT NULL,
    benefits TEXT NOT NULL CHECK (json_valid(benefits)), premiums TEXT NOT NULL CHECK (json_valid(premiums)), UNIQUE (sample_id, provider, tariff)
);
CREATE TABLE benefit_price_estimates (
    id INTEGER PRIMARY KEY, sample_id INTEGER NOT NULL REFERENCES tariff_samples(id), ruleset TEXT NOT NULL, profile TEXT NOT NULL CHECK (json_valid(profile)),
    result TEXT NOT NULL CHECK (json_valid(result)), {_BY}
);
CREATE INDEX benefit_price_estimates_sample ON benefit_price_estimates(sample_id);
""" + immutable(TABLES, "Einträge der Produktentwicklung werden nicht geändert.")

_DATABASE = OwnDatabase(analysis_path, (_V1,), "Die Datenbank der Produktentwicklung")
writing, reading = _DATABASE.writing, _DATABASE.reading


class UnknownEntry(LookupError):
    pass


def _insert(db, table, values, actor=None):
    if actor:
        values = {**values, "recorded_by": actor, "recorded_at": clock.utc_now()}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})",
                      tuple(json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for v in values.values())).lastrowid


def _find(db, table, number, message):
    row = db.execute(f"SELECT * FROM {table} WHERE id = ?", (number,)).fetchone()
    if row is None:
        raise UnknownEntry(message)
    return row


def _cases(db, sample_id):
    return [{"facts": json.loads(row["facts"]), "amount": row["amount"]} for row in
            db.execute("SELECT facts, amount FROM claim_sample_cases WHERE sample_id = ? ORDER BY id", (sample_id,))]


def add_claims(data, actor):
    values = claim_samples.settings(data)
    cases = claim_samples.generate(**values)
    with writing() as db:
        known = {**values, "ruleset": claim_samples.VERSION, "feature_version": coverage_features.VERSION}
        if db.execute(f"SELECT 1 FROM claim_samples WHERE {' AND '.join(f'{key} = ?' for key in known)}", tuple(known.values())).fetchone():
            raise ValueError("Diese Schäden sind schon erzeugt. Ein anderer Startwert ergibt neue.")
        number = _insert(db, "claim_samples", {**known, "cases": len(cases)}, actor)
        db.executemany("INSERT INTO claim_sample_cases (sample_id, facts, amount) VALUES (?, ?, ?)",
                       [(number, json.dumps(case["facts"]), case["amount"]) for case in cases])
        return number


def add_idea(data, actor):
    definition = as_if.idea(data, PRODUCT)
    with writing() as db:
        return _insert(db, "benefit_ideas", {"title": definition["title"], "definition": definition, "product_id": PRODUCT.product.id,
                                             "product_version": PRODUCT.version, "feature_version": coverage_features.VERSION}, actor)


def simulate(idea_id, sample_id, actor):
    if type(sample_id) is not int:
        raise ValueError("Bitte erzeugte Schäden auswählen.")
    with writing() as db:
        found = _find(db, "benefit_ideas", idea_id, "Diese Leistungsidee ist nicht bekannt.")
        sample = db.execute("SELECT * FROM claim_samples WHERE id = ?", (sample_id,)).fetchone()
        if sample is None:
            raise ValueError("Diese Schäden sind nicht bekannt.")
        cases, years = _cases(db, sample_id), sample["contracts"] * sample["years"]
        result = as_if.simulate(json.loads(found["definition"]), PRODUCT, cases, years) | {"today": as_if.coverage_costs(PRODUCT, cases, years)}
        return _insert(db, "benefit_simulations", {"idea_id": idea_id, "sample_id": sample_id, "product_version": PRODUCT.version, "ruleset": as_if.VERSION,
                                                   "assignment_ruleset": assignment.RULESET, "result": result}, actor)


def recalculate():
    """Tageslauf: rechnet jede Idee mit den neuesten Schäden neu, wenn es für diesen Stand noch kein Ergebnis gibt. Liefert geprüfte, neue und gescheiterte."""
    with reading() as db:
        sample = db and db.execute("SELECT id FROM claim_samples ORDER BY id DESC LIMIT 1").fetchone()
        if not sample:
            return 0, 0, 0
        ideas = [row["id"] for row in db.execute("SELECT id FROM benefit_ideas ORDER BY id")]
        known = {row["idea_id"] for row in db.execute("SELECT idea_id FROM benefit_simulations WHERE sample_id = ? AND product_version = ? AND ruleset = ? AND assignment_ruleset = ?",
                                                      (sample["id"], PRODUCT.version, as_if.VERSION, assignment.RULESET))}
    added = failed = 0
    for number in ideas:
        if number in known:
            continue
        try:
            simulate(number, sample["id"], RULE_ACTOR)
            added += 1
        except (ValueError, KeyError) as error:  # Eine alte Idee passt nicht mehr zum Produkt. Die übrigen laufen weiter.
            failed += 1
            print(f"Leistungsidee {number}: {type(error).__name__}")
    return len(ideas), added, failed


def add_tariffs(data, actor):
    values = tariff_samples.settings(data)
    tariffs = tariff_samples.generate(**values)
    with writing() as db:
        if db.execute("SELECT 1 FROM tariff_samples WHERE providers = ? AND seed = ? AND ruleset = ?", (*values.values(), tariff_samples.VERSION)).fetchone():
            raise ValueError("Diese Tarife sind schon erzeugt. Ein anderer Startwert ergibt neue.")
        number = _insert(db, "tariff_samples", {**values, "ruleset": tariff_samples.VERSION, "profiles": tariff_samples.PROFILES,
                                                "given": {key: {"title": title, "price": price} for key, (title, price) in tariff_samples.BENEFITS.items()}}, actor)
        for tariff in tariffs:
            _insert(db, "tariff_sample_tariffs", {"sample_id": number, **tariff})
        return number


def _tariffs(db, sample_id):
    return [dict(row, benefits=json.loads(row["benefits"]), premiums=json.loads(row["premiums"])) for row in
            db.execute("SELECT provider, tariff, benefits, premiums FROM tariff_sample_tariffs WHERE sample_id = ? ORDER BY id", (sample_id,))]


def estimate(sample_id, actor):
    """Die vorgegebenen Preise gehen nicht in die Rechnung ein. Sie stehen im Ergebnis nur zum Vergleich."""
    with writing() as db:
        sample = _find(db, "tariff_samples", sample_id, "Diese Tarife sind nicht bekannt.")
        tariffs, profiles, given = _tariffs(db, sample_id), json.loads(sample["profiles"]), json.loads(sample["given"])
        place = profiles.index(tariff_samples.REFERENCE)
        result = benefit_prices.estimate(tariffs, [tariff["premiums"][place] for tariff in tariffs], list(given))
        for price in result["prices"]:
            price["titles"] = [given[key]["title"] for key in price["benefits"]]
            price["given"] = f"{sum(given[key]['price'] for key in price['benefits']):.2f}"
            if "price" in price:
                price["found"] = float(price["low"]) <= float(price["given"]) <= float(price["high"])
        rebuilt = [{"provider": t["provider"], "tariff": t["tariff"], **benefit_prices.replicate(profiles, t["premiums"])} for t in tariffs]
        result["replicas"] = {"tariffs": rebuilt, "mean": round(sum(r["mean"] for r in rebuilt) / len(rebuilt), 4), "largest": max(r["largest"] for r in rebuilt)}
        return _insert(db, "benefit_price_estimates", {"sample_id": sample_id, "ruleset": benefit_prices.VERSION, "profile": tariff_samples.REFERENCE, "result": result}, actor)


def _rows(db, sql, *fields):
    return [dict(row, **{field: json.loads(row[field]) for field in fields}) for row in db.execute(sql + f" ORDER BY id DESC LIMIT {SHOWN}")]


def overview():
    choices = {"features": [{"key": item.key, "label": item.label, "values": [{"code": code, "label": label} for code, label in item.values]} for item in coverage_features.FEATURES.values()],
               "exclusions": [{"id": item.id, "text": item.text} for item in PRODUCT.general_exclusions], "product": f"{PRODUCT.product.name}, {PRODUCT.version}",
               "groups": as_if.GROUPS, "states": benefit_prices.STATES, "few": as_if.FEW}
    with reading() as db:
        if db is None:
            return choices | {"claims": [], "ideas": [], "simulations": [], "tariffs": [], "estimates": []}
        return choices | {
            "claims": _rows(db, "SELECT * FROM claim_samples"), "ideas": _rows(db, "SELECT * FROM benefit_ideas", "definition"),
            "simulations": _rows(db, "SELECT * FROM benefit_simulations", "result"),
            "tariffs": _rows(db, "SELECT id, providers, seed, ruleset, recorded_by, recorded_at, (SELECT COUNT(*) FROM tariff_sample_tariffs WHERE sample_id = tariff_samples.id) AS tariffs FROM tariff_samples"),
            "estimates": _rows(db, "SELECT * FROM benefit_price_estimates", "profile", "result")}
