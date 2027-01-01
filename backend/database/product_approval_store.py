"""Produkte und Tarife freigeben, überwachen und den Verkauf anhalten, siehe docs/vertrag/produktfreigabe.md."""
import hashlib
import json
from contextlib import closing
from datetime import date, timedelta

from . import clock, governance_store
from .store import open_store
from ..modules.billing.payments import text_input
from ..modules.governance import journal as governance
from ..modules.governance.register import MISSING
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import PRODUCT_MONITORING
from ..modules.product_approval import dossier, journal, metrics, rules
from ..modules.products.catalog import NEW_BUSINESS_VERSIONS


class UnknownDossier(LookupError):
    pass


def _text(value, label):
    if not isinstance(value, str) or not (value := value.strip()):
        raise ValueError(f"{label} wird benötigt.")
    if len(value) > rules.MAX_TEXT:
        raise ValueError(f"{label} darf höchstens {rules.MAX_TEXT} Zeichen enthalten.")
    if MISSING in value:
        raise ValueError(f"{label}: Es fehlen noch Angaben, markiert mit „{MISSING}“.")
    return value


def _key(product, version):
    if not isinstance(product, str) or not isinstance(version, str) or (product, version) not in NEW_BUSINESS_VERSIONS:
        raise ValueError("Diese Produktversion ist nicht für Neuanträge vorgesehen.")
    return product, version


def _find(db, dossier_id):
    found = next((item for item in journal.dossiers(db) if item["id"] == dossier_id), None)
    if found is None:
        raise UnknownDossier("Unterlagen nicht gefunden.")
    return found


def save(data, actor, path=None):
    """Speichert die Unterlagen einer Version. Produktangaben, Tarifprüfung und Kennzahlen ergänzt die Regel."""
    if set(data) != {"product", "version", "channels", *rules.TEXTS}:
        raise ValueError("Die Angaben sind unvollständig oder enthalten unbekannte Felder.")
    product, version = _key(data["product"], data["version"])
    channels = data["channels"]
    if not isinstance(channels, list) or not channels or any(channel not in tuple(rules.CHANNELS) for channel in channels):
        raise ValueError("Bitte mindestens einen Vertriebsweg wählen.")
    content = {"channels": [code for code in rules.CHANNELS if code in channels]} | {code: _text(data[code], label) for code, label in rules.TEXTS.items()}
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        measured = journal.latest_metrics(db).get(product)
        values = {"product_id": product, "version": version, "fingerprint": dossier.fingerprint(product, version),
                  "content": json.dumps(content, ensure_ascii=False, sort_keys=True), "facts": json.dumps(dossier.facts(product, version), ensure_ascii=False, sort_keys=True),
                  "tariff": json.dumps(dossier.tariff_checks(product, version), ensure_ascii=False, sort_keys=True),
                  "metrics": json.dumps(measured["content"] if measured else [], ensure_ascii=False, sort_keys=True), "ruleset": rules.VERSION}
        # Mit Person und Zeitpunkt, damit jede Fassung eine eigene Prüfsumme hat
        values["sha256"] = hashlib.sha256(json.dumps([values, actor, recorded], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        return _find(db, governance.insert(db, "product_dossiers", values, actor, recorded))


def give_opinion(dossier_id, outcome, text, actor, path=None):
    """Stellungnahme der versicherungsmathematischen Funktion (§ 31 Abs. 2 VAG), nur durch die Person im Amt."""
    if outcome not in tuple(rules.OPINIONS):
        raise ValueError("Bitte „Keine Bedenken“ oder „Bedenken“ wählen.")
    text = _text(text, "Die Stellungnahme")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        item = _find(db, dossier_id)
        if governance.holder(db, "actuarial", clock.today()) != actor:
            raise ValueError("Stellung nimmt die bestellte Person für die Versicherungsmathematik.")
        if item["recorded_by"] == actor:
            raise ValueError("Wer die Unterlagen erstellt hat, nimmt nicht selbst Stellung.")
        if item["opinion"]:
            raise ValueError("Zu diesen Unterlagen liegt schon eine Stellungnahme vor.")
        governance.insert(db, "product_opinions", {"dossier_id": dossier_id, "outcome": outcome, "text": text}, actor, clock.utc_now())
        return _find(db, dossier_id)


def _wording(item, name):
    content, open_checks = item["content"], [check for check in item["tariff"] if not check["met"]]
    deviating = [entry["label"] for entry in item["metrics"] if entry["deviating"]]
    return "\n".join((
        f"{name}, Tarif {item['version']}. Unterlagen Nr. {item['id']}, Prüfsumme {item['sha256']}.",
        f"Vertriebsweg: {', '.join(rules.CHANNELS[code] for code in content['channels'])}",
        "Tarifprüfung: " + ("ohne Hinweis" if not open_checks else "; ".join(f"{check['label']} ({check['actual']})" for check in open_checks)),
        "Kennzahlen: " + ("ohne Abweichung" if not deviating else "Abweichung bei " + ", ".join(deviating)),
        f"Zielmarkt: {content['target_market']}", f"Nicht geeignet für: {content['excluded']}", f"Risiken: {content['risks']}",
        f"Stellungnahme der Versicherungsmathematik: {rules.OPINIONS[item['opinion']['outcome']]}. {item['opinion']['text']}"))


def submit(dossier_id, actor, path=None):
    """Legt die neuesten Unterlagen einer Version nach der Stellungnahme der Geschäftsleitung vor."""
    with closing(open_store(path)) as db:
        item = _find(db, dossier_id)
        current = next((entry for entry in journal.standings(db) if (entry["product"], entry["version"]) == (item["product_id"], item["version"])), None)
    if current is None or item["fingerprint"] != dossier.fingerprint(item["product_id"], item["version"]):
        raise ValueError("Das Produkt hat sich seit diesen Unterlagen geändert. Bitte neue Unterlagen speichern.")
    if current["latest"]["id"] != item["id"] or current["stop"] and item["recorded_at"] <= current["stop"]["recorded_at"]:
        raise ValueError("Diese Unterlagen sind überholt. Bitte neue speichern.")
    if not item["opinion"]:
        raise ValueError("Vorher braucht es die Stellungnahme der Versicherungsmathematik.")
    if item["resolution"]:
        raise ValueError("Diese Unterlagen wurden der Geschäftsleitung schon vorgelegt.")
    return governance_store.propose({"kind": journal.KIND, "title": f"Freigabe: {current['name']}, Tarif {item['version']}", "content": _wording(item, current["name"])}, actor, path)


def stop(product, version, reason, actor, path=None):
    """Hält den Verkauf sofort an. Die Rolle prüft die Schnittstelle. Verträge und offene Angebote gelten weiter."""
    product, version = _key(product, version)
    reason = text_input(reason, "Die Begründung", required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if next(item for item in journal.standings(db) if (item["product"], item["version"]) == (product, version))["stop"]:
            raise ValueError("Der Verkauf ist schon angehalten.")
        governance.insert(db, "product_stops", {"product_id": product, "version": version, "reason": reason}, actor, clock.utc_now())
        return next(item for item in journal.standings(db) if (item["product"], item["version"]) == (product, version))


def measure_due(path=None):
    """Misst jedes Produkt einmal im Monat. Ergebnis wie bei allen Läufen: geprüft, angelegt, fehlgeschlagen."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not oversight.may_run(db, PRODUCT_MONITORING, rules.VERSION):
            return 0, 0, 0
        recorded, period = clock.utc_now(), metrics.last_year(clock.today())
        products = {product for product, _ in NEW_BUSINESS_VERSIONS} - {
            row[0] for row in db.execute("SELECT product_id FROM product_metrics WHERE period_end = ?", (period.end,))}
        measured = metrics.measure(db, period, recorded, sorted(products)) if products else {}
        for product, content in measured.items():
            governance.insert(db, "product_metrics", {"product_id": product, "period_start": period.start, "period_end": period.end, "content": json.dumps(content, ensure_ascii=False),
                                                      "deviating": int(any(entry["deviating"] for entry in content)), "ruleset": rules.VERSION}, "system", recorded)
        return len(products), len(measured), 0


def on_sale(channel=None, path=None):
    with closing(open_store(path)) as db:
        return journal.on_sale(db, channel)


def require_on_sale(product, version, channel=None, path=None):
    with closing(open_store(path)) as db:
        journal.require_on_sale(db, product, version, channel)


def problems(db, today):
    """Was im Arbeitskorb stehen soll: Kennung, Titel, Text und Termin der Prüfung."""
    soon = str(date.fromisoformat(today) + timedelta(days=rules.NOTICE_DAYS))
    for item in journal.standings(db):
        key, title, latest = f"{item['product']}-{item['version']}", f"{item['name']}, Tarif {item['version']}", item["latest"]
        waiting = latest and not latest["resolution"] and latest["fingerprint"] == dossier.fingerprint(item["product"], item["version"]) and not (
            item["stop"] and latest["recorded_at"] <= item["stop"]["recorded_at"])
        if waiting:
            yield key, title, "Die Unterlagen können der Geschäftsleitung vorgelegt werden." if latest["opinion"] else "Die Stellungnahme der Versicherungsmathematik fehlt.", None
        elif latest and latest["resolution"] and latest["resolution"]["state"] == "open":
            continue  # Der offene Beschluss steht schon im Arbeitskorb
        elif item["state"] == "missing":
            yield key, title, "Ohne Freigabe wird dieser Tarif nicht angeboten.", None
        elif item["state"] == "changed":
            yield key, title, "Der Tarif hat sich seit der Freigabe geändert und wird nicht mehr angeboten.", None
        elif item["findings"]:
            yield key, title, f"Neue Prüfung nötig, Abweichung: {', '.join(entry['label'] for entry in item['findings'])}.", None
        elif item["state"] == "on_sale" and item["review_on"] <= soon:
            yield key, title, "Die erste Prüfung nach der Übernahme ist fällig." if item["release"]["adopted"] else "Die jährliche Prüfung ist fällig.", item["review_on"]


def overview(user, path=None):
    with closing(open_store(path)) as db:
        standings, listed = journal.standings(db), journal.dossiers(db)
        actuary, measured = governance.holder(db, "actuarial", clock.today()), journal.latest_metrics(db)
    for item in standings:
        item |= {"tariff": dossier.tariff_checks(item["product"], item["version"]), "uses_age": dossier.uses_age(item["product"], item["version"]),
                 "excluded_draft": dossier.excluded_by_rules(item["product"], item["version"])[:rules.MAX_TEXT], "latest": item["latest"] and item["latest"]["id"]}
    for item in listed:
        item["facts"] = json.loads(item["facts"])
    return {"ruleset": rules.VERSION, "versions": standings, "dossiers": listed, "actuary": actuary, "can_advise": actuary == user, "metrics": list(measured.values()),
            "channels": rules.CHANNELS, "texts": rules.TEXTS, "opinions": rules.OPINIONS, "max_text": rules.MAX_TEXT}
