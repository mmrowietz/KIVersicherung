"""Zuordnung eines Teilschadens zu Leistungen nach den Deckungsmerkmalen der Produktversion.

Die Regel ordnet nur zu, was eindeutig versichert ist. Alles Nachteilige oder Unklare geht mit Begründung an eine Person. Eine Zuordnung ist
weder eine Entscheidung noch eine Zahlung.
"""
from decimal import Decimal
from math import prod

from ..products.claim_rules import LATER_KINDS
from ..products.coverage_features import FEATURES

RULESET = "schadenzuordnung-v1"
UNKNOWN = "unknown"  # Der Kunde weiß es nicht. Das ist keine fehlende Antwort.
OUTCOMES = {"assigned": "Zugeordnet", "review": "Eine Person prüft die Zuordnung", "not_covered": "Nicht gedeckt"}


def is_detailed(version):
    return version.general_exclusions is not None


def _holds(condition, facts):
    """``True`` oder ``False``, ``None`` bei fehlender Angabe. Lässt eine Bedingung jeden Wert zu, braucht sie keine Angabe."""
    if len(condition.values) == len(FEATURES[condition.feature].values):
        return True
    value = facts.get(condition.feature, UNKNOWN)
    return None if value == UNKNOWN else value in condition.values


def _exclusions(version, coverage):
    return [*coverage.exclusions, *(item for item in version.general_exclusions if coverage.id not in item.except_for)]


def examine(version, coverage, facts):
    """``state``: covered, excluded oder open. ``features`` sind die fehlenden Merkmale, solange die Leistung noch möglich ist."""
    failed, missing = [], []
    for condition in coverage.requires:
        holds = _holds(condition, facts)
        if holds is False:
            failed.append(f"{condition.describe()['label']} passt nicht")
        elif holds is None:
            missing.append(condition.feature)
    for exclusion in _exclusions(version, coverage):
        held = [(condition.feature, _holds(condition, facts)) for condition in exclusion.when]
        if all(holds is True for _, holds in held):
            failed.append("Ausschluss: " + exclusion.text)
        elif not any(holds is False for _, holds in held):
            missing += [feature for feature, holds in held if holds is None]
    if failed:
        return {"state": "excluded", "reasons": failed, "features": ()}
    return {"state": "open" if missing else "covered", "reasons": [], "features": tuple(dict.fromkeys(missing))}


def results(version, facts):
    return {coverage.id: examine(version, coverage, facts) for coverage in version.contents}


def covering(version, facts):
    """Alle deckenden Leistungen, die speziellste zuerst."""
    found = results(version, facts)
    return sorted((item for item in version.contents if found[item.id]["state"] == "covered"), key=_breadth)


def _breadth(coverage):
    """Anteil der Fälle, die eine Leistung zulässt. Die speziellere Leistung hat den kleineren."""
    return prod(len(c.values) / len(FEATURES[c.feature].values) for c in coverage.requires)


def _kind_of(version, coverage_id, stated):
    kinds = [kind.code for kind in version.claim_rules.kinds if kind.coverage_id == coverage_id]
    return next((code for code in stated if code in kinds), kinds[0])


def _refines(kind, stated):
    return kind in stated or kind in LATER_KINDS and LATER_KINDS[kind][1] in stated


def _coverages(version, ids, leading):
    contents = {item.id: item for item in version.contents}
    return [{"coverage_id": key, "title": contents[key].title, "leading": int(key == leading),
             "coverage_limit": str(contents[key].limit) if contents[key].limit is not None else None} for key in ids]


def _finding(outcome, basis, reasons, coverages, reason=None):
    return {"outcome": outcome, "basis": basis, "reasons": reasons, "coverages": coverages, "reason": reason, "ruleset": RULESET}


def not_covered(reason):
    """Der Vertrag bietet an diesem Tag oder für diese Schadenart keinen Schutz."""
    return _finding("not_covered", "contract", [reason], [])


def by_kind(version, kind, doubts):
    """Zuordnung allein nach der Schadenart. Bei gegliederten Leistungen reicht sie nicht aus."""
    coverage_id = version.claim_rules.kind(kind).coverage_id
    reasons = [*(["Ohne abgeschlossenen Schadendialog fehlen Angaben zu den Merkmalen der Leistungen."] if is_detailed(version) else []), *doubts]
    return kind, _finding("review" if reasons else "assigned", "kind", reasons or ["Die Schadenart gehört im Tarif zu genau dieser Leistung."],
                          _coverages(version, [coverage_id], coverage_id))


def by_facts(version, facts, stated, doubts):
    """``stated``: gemeldete und bisher geltende Schadenart, die geltende zuerst. Ergebnis sind Schadenart der führenden Leistung und Befund."""
    found = results(version, facts)
    contents = {item.id: item for item in version.contents}
    ids = [item.id for item in covering(version, facts)]
    open_ = [key for key, item in found.items() if item["state"] == "open"]
    reasons = list(doubts)
    if open_:
        missing = dict.fromkeys(FEATURES[feature].label for key in open_ for feature in found[key]["features"])
        reasons.append(f"Offen, ob auch „{'“, „'.join(contents[key].title for key in open_)}“ gilt. Nicht bekannt: {', '.join(missing)}.")
    if len(ids) > 1 and _breadth(contents[ids[0]]) == _breadth(contents[ids[1]]):
        reasons.append("Zwei gleich spezielle Leistungen decken den Schaden. Welche führt, ist festzulegen.")
    if ids:
        leading = ids[0]
        kind = _kind_of(version, leading, stated)
        if not _refines(kind, stated):
            reasons.append("Die Antworten passen nicht zur gemeldeten Schadenart.")
    else:
        kind = stated[0]
        leading = version.claim_rules.kind(kind).coverage_id
        ids = [leading]
        if found[leading]["state"] == "excluded":
            reasons.append(f"Nach den Antworten deckt „{contents[leading].title}“ den Schaden nicht: {'; '.join(found[leading]['reasons'])}")
        if not open_:
            reasons.append("Nach den Antworten deckt keine Leistung den Schaden.")
    return kind, _finding("review" if reasons else "assigned", "dialogue", reasons or [
        "Alle Merkmale der Leistung sind nach den Antworten erfüllt, kein Ausschluss greift."], _coverages(version, ids, leading))


def by_person(version, kind, coverage_ids, reason):
    """Eine Person legt die Leistungen fest, die erste führt. Ohne Leistung ist der Teilschaden nicht gedeckt."""
    known = {item.id for item in version.contents}
    if not isinstance(coverage_ids, list) or not all(isinstance(key, str) for key in coverage_ids) or len(set(coverage_ids)) != len(coverage_ids):
        raise ValueError("Die Leistungen werden als Liste ohne Wiederholung angegeben, die führende zuerst.")
    if not set(coverage_ids) <= known:
        raise ValueError("Bitte nur Leistungen des Tarifs am Schadentag auswählen.")
    if not coverage_ids:
        return kind, _finding("not_covered", "person", [], [], reason)
    if not any(item.coverage_id == coverage_ids[0] for item in version.claim_rules.kinds):
        raise ValueError("Zur führenden Leistung gibt es keine Schadenart.")
    return _kind_of(version, coverage_ids[0], (kind,)), _finding("assigned", "person", [], _coverages(version, coverage_ids, coverage_ids[0]), reason)


def limit_doubt(finding, estimated, currency):
    leading = next((item for item in finding["coverages"] if item["leading"]), None)
    if estimated and leading and leading["coverage_limit"] and Decimal(estimated) > Decimal(leading["coverage_limit"]):
        return f"Die geschätzte Höhe übersteigt die Grenze der führenden Leistung von {leading['coverage_limit']} {currency}."
    return None
