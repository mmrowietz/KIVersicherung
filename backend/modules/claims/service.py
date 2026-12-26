"""Deckungsprüfung: Bestand am Schadentag Versicherungsschutz für diese Schadenart?"""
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


def deductible(item):
    """Selbstbeteiligung der geprüften Leistung. Sie folgt aus der unveränderlichen Produktversion."""
    contents = product_version(item["product_id"], item["product_version"]).contents
    found = next((content.deductible for content in contents if content.id == item["coverage_id"]), None)
    return str(found) if found else None


def differs(first, second):
    return any(first[key] != second[key] for key in _RELEVANT)
