"""Deckungsprüfung: Bestand am Schadentag Versicherungsschutz für diese Schadenart?"""
from . import coverage
from ..billing import dunning
from ..disclosure import journal as disclosures
from ..policies import holders, tariffs
from ..products.catalog import product_version

# Weicht eine dieser Angaben ab, hat sich der Vertragsstand seit der Zuordnung geändert.
_RELEVANT = ("outcome", "decision_reason", "product_id", "product_version", "coverage_id", "coverage_limit")


def rules(version):
    if version.claim_rules is None:
        raise ValueError("Für diese Produktversion ist keine Schadenmeldung vorgesehen.")
    return version.claim_rules


def _stand(db, policy_id, day):
    """Vertragsstand an diesem Tag nach heutigem Kenntnisstand, ``None`` vor Beginn und nach Ablauf."""
    return db.execute("""
        SELECT v.id, json_extract(v.snapshot, '$.status') AS status
        FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
        WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from <= ?
          AND (i.business_valid_to IS NULL OR ? < i.business_valid_to)
    """, (policy_id, day, day)).fetchone()


def _started(db, policy_id, day):
    return db.execute("SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'issue' AND effective_at <= ?",
                      (policy_id, day)).fetchone() is not None


def _problem(db, policy_id, customer_id, day, stand, coverage, version):
    if stand is None or stand["status"] != "active":
        if stand is not None and stand["status"] == "revoked":
            return "Der Vertrag wurde widerrufen."
        return ("Der Versicherungsschutz war am Schadentag beendet." if _started(db, policy_id, day) else
                "Der Versicherungsschutz hatte am Schadentag noch nicht begonnen.")
    if not holders.same(db, holders.holder_at(db, policy_id, day), customer_id):
        return "Der Kunde war am Schadentag nicht Versicherungsnehmer dieses Vertrags."
    if coverage is None:
        return f"Diese Schadenart ist im Tarif {version.version} nicht versichert."
    return None


def assess(db, policy_id, customer_id, day, damage_kind):
    """Ergebnis mit Grund, Produktversion und Leistungsgrenze. Es ist keine Zusage einer Leistung."""
    version = tariffs.at(db, policy_id, day)
    kind = rules(version).kind(damage_kind)
    coverage = next((item for item in version.contents if item.id == kind.coverage_id), None)
    stand = _stand(db, policy_id, day)
    problem = _problem(db, policy_id, customer_id, day, stand, coverage, version)
    return {
        "outcome": "not_insured" if problem else "insured",
        "decision_reason": problem or "Am Schadentag bestand Versicherungsschutz für diese Schadenart.",
        "policy_version_id": stand["id"] if stand else None,
        "product_id": version.product.id, "product_version": version.version,
        "coverage_id": coverage.id if coverage else None,
        "coverage_limit": str(coverage.limit) if coverage and coverage.limit is not None else None,
        "currency": version.premium_model.currency, "ruleset": version.claim_rules.version,
    }


def _doubts(db, policy_id, customer_id, day):
    """Zahlungsverzug, falsche Angaben oder Gefahrerhöhung, durch die der Schutz entfallen sein kann. Die Regel lehnt deshalb nie selbst ab."""
    if dunning.lapsed(db, policy_id, holders.holder_at(db, policy_id, day), day):
        initial = dunning.first_premium_open(db, policy_id, holders.holder_at(db, policy_id, day), day)
        return [f"Am Schadentag war {'der erste' if initial else 'ein'} Beitrag nach Ablauf der letzten Mahnfrist offen. "
                f"Der Schutz kann nach {'§ 37' if initial else '§ 38'} Abs. 2 VVG entfallen sein."]
    return disclosures.claim_doubts(db, policy_id, customer_id, day)


def examine(db, policy_id, customer_id, day, stated, facts=None, estimated=None, corrected=False):
    """Schadenart, Deckungsprüfung und Befund. ``stated`` nennt die geltende und die gemeldete Schadenart, ``corrected`` eine Berichtigung durch eine Person."""
    version, kind = tariffs.at(db, policy_id, day), stated[0]
    result = assess(db, policy_id, customer_id, day, kind)
    if result["outcome"] != "insured":
        return kind, result, coverage.not_covered(result["decision_reason"])
    doubts = _doubts(db, policy_id, customer_id, day)
    if corrected:
        finding = coverage.by_person(version, kind, [result["coverage_id"]], "Schadenart berichtigt")[1]
        if doubts:
            finding = dict(finding, outcome="review", basis="kind", reasons=doubts, reason=None)
    elif facts is not None and coverage.is_detailed(version):
        kind, finding = coverage.by_facts(version, facts, stated, doubts)
    else:
        kind, finding = coverage.by_kind(version, kind, doubts)
    exceeded = coverage.limit_doubt(finding, estimated, result["currency"])
    if exceeded and finding["basis"] != "person":
        finding = dict(finding, outcome="review", reasons=[*(finding["reasons"] if finding["outcome"] == "review" else ()), exceeded])
    return kind, assess(db, policy_id, customer_id, day, kind), finding


def confirm(db, claim, item, coverage_ids, reason):
    """Zuordnung durch eine Person. Fehlt der Schutz schon nach dem Vertrag, lässt er sich so nicht herstellen."""
    result = assess(db, claim["policy_id"], claim["customer_id"], claim["occurred_on"], item["damage_kind"])
    version = tariffs.at(db, claim["policy_id"], claim["occurred_on"])
    kind, finding = coverage.by_person(version, item["damage_kind"], coverage_ids, reason)
    if finding["outcome"] == "assigned":
        result = assess(db, claim["policy_id"], claim["customer_id"], claim["occurred_on"], kind)
        if result["outcome"] != "insured":
            raise ValueError(result["decision_reason"])
        return kind, result, finding
    return kind, dict(result, **_REFUSED), finding


_REFUSED = {"outcome": "not_insured", "decision_reason": "Nach Prüfung durch eine Person deckt keine Leistung diesen Schaden.",
            "coverage_id": None, "coverage_limit": None}


def reassess(db, policy_id, customer_id, day, item):
    """Deckung nach heutigem Vertragsstand. Hat eine Person die Deckung verneint, zählt nur, ob sich der Vertrag geändert hat."""
    result = assess(db, policy_id, customer_id, day, item["damage_kind"])
    if result["outcome"] == "insured" and (item["finding"]["outcome"], item["finding"]["basis"]) == ("not_covered", "person"):
        return dict(result, **_REFUSED)
    return result


def first_premium_note(db, claim):
    """Hinweis ohne Folge: Der Schutz entfällt nur, wenn der Versicherer gesondert auf § 37 VVG hingewiesen hat. Das tut erst die letzte Mahnung."""
    holder = holders.holder_at(db, claim["policy_id"], claim["occurred_on"])
    if not dunning.first_premium_open(db, claim["policy_id"], holder, claim["occurred_on"]):
        return None
    return "Der erste Beitrag war am Schadentag fällig und offen. Ohne gesonderten Hinweis nach § 37 Abs. 2 VVG bleibt der Schutz bestehen. Den Hinweis enthält erst die letzte Mahnung."


def deductible(item):
    """Selbstbeteiligung der geprüften Leistung. Sie folgt aus der unveränderlichen Produktversion."""
    contents = product_version(item["product_id"], item["product_version"]).contents
    found = next((content.deductible for content in contents if content.id == item["coverage_id"]), None)
    return str(found) if found else None


def differs(first, second):
    return any(first[key] != second[key] for key in _RELEVANT)
