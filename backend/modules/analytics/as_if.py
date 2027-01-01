"""As-if-Auswertung: Welche gespeicherten Schäden hätte eine geplante Leistung gedeckt, und was hätte sie gekostet?

Grundlage ist dieselbe Deckungsregel wie bei echten Teilschäden. Fehlt eine nötige Angabe, zählt der Fall als offen und nie als nicht betroffen.
"""
from decimal import Decimal as D
from decimal import InvalidOperation
from math import sqrt
from types import SimpleNamespace

from ..claims import coverage as rules
from ..products.coverage_features import FEATURES, Condition, require_unique
from ..products.models import Coverage

VERSION = "as-if-v1"
RECALCULATION = "ideen-neuberechnung-v1"  # Wann der Tageslauf eine Idee neu rechnet
IDEA = "idea"
FEW = 30  # Darunter ist die Bandbreite nur ein grober Anhalt.
GROUPS = {"new": "Neu gedeckt", "already": "Heute schon gedeckt", "open": "Offen wegen fehlender Angaben", "unaffected": "Nicht betroffen"}
LIMITS = ("Nicht gemeldete Schäden fehlen. Eine neue Leistung kann mehr Meldungen auslösen, die Kosten wären dann höher.",
          "Verwaltungskosten, geändertes Verhalten und Preisentwicklung sind nicht enthalten.",
          "Die Schäden sind erzeugt. Häufigkeiten und Beträge sind erfunden und sagen nichts über den Markt oder den Bestand.")


def _money(value, label, optional=True):
    if value in (None, "") and optional:
        return None
    try:
        amount = D(value) if isinstance(value, str) else None
    except InvalidOperation:
        amount = None
    if amount is None or not amount.is_finite() or not 0 < amount <= 100_000_000 or amount.as_tuple().exponent < -2:
        raise ValueError(f"{label}: Bitte einen Betrag über 0 mit höchstens zwei Nachkommastellen angeben.")
    return str(amount.quantize(D("0.01")))


def idea(data, version):
    """Prüft eine Leistungsidee. ``lifts`` nennt allgemeine Ausschlüsse der Produktversion, die für sie nicht gelten."""
    if not isinstance(data, dict) or set(data) != {"title", "requires", "lifts", "limit", "deductible"}:
        raise ValueError("Benötigt werden Titel, Merkmale, aufgehobene Ausschlüsse, Grenze und Selbstbehalt.")
    title, requires, lifts = data["title"], data["requires"], data["lifts"]
    if not isinstance(title, str) or not 3 <= len(title.strip()) <= 120:
        raise ValueError("Ein Titel mit 3 bis 120 Zeichen wird benötigt.")
    if not isinstance(requires, dict) or not requires or not all(isinstance(v, list) and all(isinstance(x, str) for x in v) for v in requires.values()):
        raise ValueError("Mindestens ein Merkmal mit seinen Werten wird benötigt.")
    conditions = [Condition(feature, tuple(values)) for feature, values in requires.items()]
    require_unique(conditions)
    if all(len(c.values) == len(FEATURES[c.feature].values) for c in conditions):
        raise ValueError("Mindestens ein Merkmal muss die Leistung eingrenzen.")
    known = {item.id for item in version.general_exclusions}
    if not isinstance(lifts, list) or not all(isinstance(item, str) for item in lifts) or not set(lifts) <= known:
        raise ValueError("Aufheben lassen sich nur allgemeine Ausschlüsse des Tarifs.")
    return {"title": title.strip(), "requires": {c.feature: list(c.values) for c in conditions}, "lifts": sorted(set(lifts)),
            "limit": _money(data["limit"], "Grenze"), "deductible": _money(data["deductible"], "Selbstbehalt")}


def _planned(definition, version):
    coverage = Coverage(IDEA, definition["title"], definition["title"], definition["limit"] and D(definition["limit"]),
                        requires=tuple(Condition(key, tuple(values)) for key, values in definition["requires"].items()),
                        deductible=D(definition["deductible"]) if definition["deductible"] else None)
    exclusions = tuple(SimpleNamespace(text=item.text, when=item.when, except_for=(*item.except_for, *((IDEA,) if item.id in definition["lifts"] else ())))
                       for item in version.general_exclusions)
    return SimpleNamespace(general_exclusions=exclusions), coverage


def payable(coverage, amount):
    left = max(amount - (coverage.deductible or 0), D(0))
    return min(left, coverage.limit) if coverage.limit is not None else left


def _costs(amounts, contract_years):
    """Kosten mit 95-%-Bandbreite. Zahl und Höhe schwanken zufällig, deshalb zählt die Summe der Quadrate."""
    total, spread = sum(amounts, D(0)), 1.96 * sqrt(sum(float(a) ** 2 for a in amounts))
    per_year = lambda value: f"{max(value, 0) / contract_years:.2f}"
    return {"cases": len(amounts), "total": str(total.quantize(D("0.01"))), "per_year": per_year(float(total)),
            "low": per_year(float(total) - spread), "high": per_year(float(total) + spread), "few": len(amounts) < FEW}


def simulate(definition, version, cases, contract_years):
    own, planned = _planned(definition, version)
    found, missing = {key: [] for key in GROUPS}, {}
    for case in cases:
        amount, facts = D(case["amount"]), case["facts"]
        idea_result = rules.examine(own, planned, facts)
        if idea_result["state"] == "excluded":
            found["unaffected"].append(D(0))
            continue
        today, covering = rules.results(version, facts), rules.covering(version, facts)
        extra = max(payable(planned, amount) - (payable(covering[0], amount) if covering else D(0)), D(0))
        if idea_result["state"] == "open" or not covering and any(item["state"] == "open" for item in today.values()):
            unknown = idea_result["features"] or [f for item in today.values() if item["state"] == "open" for f in item["features"]]
            for feature in dict.fromkeys(unknown):
                missing[feature] = missing.get(feature, 0) + 1
            found["open"].append(extra)
        else:
            found["already" if covering else "new"].append(extra)
    certain = [*found["new"], *found["already"]]
    return {"groups": {key: _costs(amounts, contract_years) for key, amounts in found.items()}, "extra": _costs(certain, contract_years),
            "with_open": _costs([*certain, *found["open"]], contract_years), "missing": {FEATURES[key].label: count for key, count in sorted(missing.items())},
            "cases": len(cases), "contract_years": contract_years, "limits": list(LIMITS)}


def coverage_costs(version, cases, contract_years):
    """Heutige Schadenkosten je führender Leistung. Fälle ohne eindeutige Leistung stehen getrennt."""
    paid, unclear, uncovered = {item.id: [] for item in version.contents}, 0, 0
    for case in cases:
        covering = rules.covering(version, case["facts"])
        if covering:
            paid[covering[0].id].append(payable(covering[0], D(case["amount"])))
        elif any(item["state"] == "open" for item in rules.results(version, case["facts"]).values()):
            unclear += 1
        else:
            uncovered += 1
    return {"coverages": [{"id": item.id, "title": item.title, **_costs(paid[item.id], contract_years)} for item in version.contents],
            "unclear": unclear, "uncovered": uncovered}
