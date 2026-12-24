"""Produktversion eines Vertrags im Zeitverlauf. Sie folgt aus dem Vertragsstand, nicht aus dem Antrag."""
import json

from ...database import application_calculations
from ..products.catalog import product_version


def version_of(snapshot, quote):
    """Produktversion eines Vertragsstands. ``quote`` ist die Berechnung bei Vertragsschluss."""
    return product_version(quote["product"], snapshot.get("tariff_version") or quote["version"])


def calculation(db, snapshot):
    """Berechnung, deren Beitrag für einen Vertragsstand gilt."""
    if snapshot.get("policy_calculation_id"):
        return application_calculations.unpack(db.execute(
            "SELECT * FROM policy_premium_calculations WHERE id = ?", (snapshot["policy_calculation_id"],)).fetchone())
    return application_calculations.by_id(db, snapshot["calculation_id"])


def at(db, policy_id, day):
    """Geltende Produktversion. Vor dem Beginn zählt der erste Stand, nach dem Ende der letzte."""
    issue = db.execute("""
        SELECT snapshot FROM policy_versions WHERE policy_id = ? AND change_key = 'issue' ORDER BY recorded_at DESC, id DESC LIMIT 1
    """, (policy_id,)).fetchone()
    if issue is None:
        raise ValueError("Police nicht gefunden.")
    first = json.loads(issue["snapshot"])
    quote = first.get("quote") or (
        application_calculations.by_id(db, first["calculation_id"]) if "calculation_id" in first else
        application_calculations.latest(db, first["application_id"]))["quote"]
    row = db.execute("""
        SELECT v.snapshot FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
        WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from <= ?
        ORDER BY i.business_valid_from DESC LIMIT 1
    """, (policy_id, day)).fetchone()
    return version_of(json.loads(row["snapshot"]) if row else first, quote)
