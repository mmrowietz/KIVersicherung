"""Freigaben, Verkaufsstopps und Kennzahlen. Der Stand des Verkaufs folgt aus den Einträgen und wird nicht gespeichert.

Eine Version ist im Verkauf, wenn eine Freigabe zu ihrem heutigen Inhalt passt und danach niemand den Verkauf angehalten hat.
"""
import json

from . import dossier, rules
from ..data_protection import gate
from ..governance import journal as governance
from ..products.catalog import NEW_BUSINESS_VERSIONS, product_version
from ...database.clock import business_day

KIND = "product"
STATES = {"on_sale": "Im Verkauf", "stopped": "Verkauf angehalten", "changed": "Seit der Freigabe geändert", "missing": "Nicht freigegeben"}


def dossiers(db):
    """Unterlagen mit Stellungnahme und Beschluss, neueste zuerst."""
    opinions = {row["dossier_id"]: dict(row) for row in db.execute("SELECT * FROM product_opinions").fetchall()}
    rows = db.execute("SELECT * FROM product_dossiers ORDER BY id DESC").fetchall()
    resolutions = [item for item in governance.resolutions(db) if item["kind"] == KIND] if rows else []
    result = []
    for row in rows:
        item = dict(row) | {"opinion": opinions.get(row["id"])}
        for key in ("content", "tariff", "metrics"):
            item[key] = json.loads(item[key])
        found = next((entry for entry in resolutions if item["sha256"] in entry["content"]), None)
        item["resolution"] = found and {key: found[key] for key in ("id", "state", "state_label", "decided_at")}
        item["released"] = bool(item["opinion"] and found and found["state"] == "adopted")
        result.append(item)
    return result


def _releases(db, listed):
    """Freigaben je Version. Die Übernahme beim Einführen dieser Regel gilt nur in Beständen, die es schon gab."""
    result = {}
    for item in listed:
        if item["released"]:
            result.setdefault((item["product_id"], item["version"]), []).append({
                "adopted": False, "fingerprint": item["fingerprint"], "on": business_day(item["resolution"]["decided_at"]), "at": item["resolution"]["decided_at"],
                "prepared_at": item["recorded_at"], "channels": item["content"]["channels"], "dossier_id": item["id"], "metrics": item["metrics"]})
    if not gate.required(db):
        for row in db.execute("SELECT * FROM product_adoptions").fetchall():
            result.setdefault((row["product_id"], row["version"]), []).append({
                "adopted": True, "fingerprint": row["fingerprint"], "on": row["effective_at"], "at": row["recorded_at"], "prepared_at": row["recorded_at"],
                "channels": list(rules.CHANNELS), "dossier_id": None, "metrics": []})
    return {key: max(items, key=lambda entry: (not entry["adopted"], entry["at"])) for key, items in result.items()}


def latest_metrics(db):
    """Letzte Messung je Produkt."""
    rows = db.execute("SELECT * FROM product_metrics WHERE id IN (SELECT MAX(id) FROM product_metrics GROUP BY product_id)").fetchall()
    return {row["product_id"]: dict(row) | {"content": json.loads(row["content"])} for row in rows}


def _open_findings(measured, release):
    """Abweichungen, die bei der Freigabe noch nicht vorlagen oder seither deutlich schlechter wurden."""
    accepted = {entry["code"]: entry["value"] for entry in (release or {}).get("metrics", ()) if entry["deviating"]}
    below = {limit.code for limit in rules.LIMITS if limit.below}
    result = []
    for entry in measured:
        known = accepted.get(entry["code"])
        worse = known is None or (entry["value"] * rules.WORSE < known if entry["code"] in below else entry["value"] > known * rules.WORSE)
        if entry["deviating"] and worse:
            result.append(entry)
    return result


def standings(db):
    """Stand jeder Version, die das Programm für Neuanträge vorsieht."""
    listed, metrics = dossiers(db), latest_metrics(db)
    releases, stops = _releases(db, listed), {}
    for row in db.execute("SELECT * FROM product_stops ORDER BY id").fetchall():
        stops[row["product_id"], row["version"]] = dict(row)
    result = []
    for product, version in sorted(NEW_BUSINESS_VERSIONS):
        key = (product, version)
        release, stop, measured = releases.get(key), stops.get(key), metrics.get(product)
        if stop and release and release["prepared_at"] > stop["recorded_at"]:  # Erst neue Unterlagen heben den Stopp auf
            stop = None
        state = ("stopped" if stop else "missing" if release is None
                 else "on_sale" if release["fingerprint"] == dossier.fingerprint(product, version) else "changed")
        result.append({"product": product, "version": version, "name": product_version(product, version).product.name, "state": state, "state_label": STATES[state],
                       "release": release, "stop": stop, "channels": release["channels"] if state == "on_sale" else [],
                       "review_on": rules.review_due(release["on"], release["adopted"]) if state == "on_sale" else None,
                       "findings": _open_findings(measured["content"], release) if measured and state == "on_sale" else [],
                       "latest": next((item for item in listed if (item["product_id"], item["version"]) == key), None)})
    return result


def on_sale(db, channel=None):
    """Versionen mit gültiger Freigabe, mit ``channel`` nur für diesen Vertriebsweg."""
    return {(item["product"], item["version"]) for item in standings(db) if item["state"] == "on_sale" and (channel is None or channel in item["channels"])}


def require_on_sale(db, product, version, channel=None):
    if (product, version) not in on_sale(db, channel):
        raise ValueError("Dieser Tarif wird zurzeit nicht angeboten.")
