"""Inhalt eines Berichts: Werte mit Vorquartal, rechnerische Prüfungen, offene Punkte und nachträgliche Änderungen."""
import hashlib
import json

from . import figures

# Rechnerische Prüfungen. Jede Differenz muss je Produkt null sein.
CHECKS = (
    ("contracts", "Verträge: Bestand des Vorquartals plus neue minus beendete ergibt den Bestand am Quartalsende.",
     lambda now, before: before("contracts_active") + now("contracts_new") - now("contracts_ended") - now("contracts_active")),
    ("premiums", "Beiträge: Berechnet ohne Steuer ergibt verdiente Beiträge plus Veränderung der Beitragsüberträge.",
     lambda now, before: now("premium_net") - now("premium_earned") - now("premium_unearned") + before("premium_unearned")),
    ("tax", "Versicherungsteuer: Beiträge ohne Steuer plus Steuer ergeben die berechneten Beiträge.",
     lambda now, before: now("premium_net") + now("premium_tax") - now("premium_billed")),
    ("accounts", "Kundenkonten: Stand des Vorquartals plus Rechnungen minus Zahlungen ergibt den Stand am Quartalsende.",
     lambda now, before: before("premium_open") - before("customer_credit") + now("premium_billed") - now("premium_received") - now("premium_reversed")
     + now("premium_refunded") - now("premium_open") + now("customer_credit")),
)


def _values(measured, products):
    """Werte je Kennzahl und Produkt, auch die Nullen."""
    return {(figure.code, product): measured.get(figure.code, {}).get(product, 0) for figure in figures.FIGURES for product in products}


def _checks(current, former, products):
    result = []
    for code, label, difference in CHECKS:
        off = sum(abs(difference(lambda name: current[name, product], lambda name: former[name, product])) for product in products)
        result.append({"code": code, "label": label, "passed": not off, "difference": off})
    return result


def _corrections(rows, reported):
    """Zahlen des Vorquartals, die heute anders lauten als im Bericht darüber."""
    known = {(row["code"], row["product"]): row["value"] for row in reported["figures"]}
    return [{"code": row["code"], "label": row["label"], "unit": row["unit"], "product": row["product"], "reported": known.get((row["code"], row["product"]), 0), "now": row["previous"]}
            for row in rows if known.get((row["code"], row["product"]), 0) != row["previous"]]


def build(db, quarter, known_at, lines, previous=None):
    """``lines`` nennt die Sparte je Produkt, ``previous`` den Bericht über das Vorquartal mit Inhalt, Fassung und Stand."""
    measured, before = figures.measure(db, quarter, known_at), figures.measure(db, quarter.previous(), known_at)
    products = sorted({product for values in (*measured.values(), *before.values()) for product, value in values.items() if value} | set(lines))
    current, former = _values(measured, products), _values(before, products)
    rows = [{"code": figure.code, "section": figure.section, "label": figure.label, "unit": figure.unit, "product": product,
             "value": current[figure.code, product], "previous": former[figure.code, product]} for figure in figures.FIGURES for product in products]
    checks = _checks(current, former, products)
    corrections = _corrections(rows, previous["content"]) if previous and previous["ruleset"] == figures.RULESET else []
    points = [f"{count} {text}" for count, text in figures.gaps(db, quarter, known_at)]
    points += [f"Prüfung nicht bestanden: {check['label']}" for check in checks if not check["passed"]]
    if any(row["value"] for row in rows if not row["product"]):
        points.append("Einige Zahlen lassen sich keiner Sparte zuordnen.")
    if previous and previous["state"] != "approved":
        points.append(f"Der Bericht über das {quarter.previous().label} ist nicht freigegeben.")
    if previous and previous["ruleset"] != figures.RULESET:
        points.append("Der Bericht über das Vorquartal entstand nach einer anderen Regelversion. Nachträgliche Änderungen sind nicht verglichen.")
    return {"quarter": quarter.code, "currency": figures.CURRENCY, "lines": {product: lines.get(product, "Ohne Zuordnung") for product in products}, "figures": rows, "checks": checks,
            "open_points": points, "corrections": corrections, "limits": list(figures.LIMITS), "compared_with": previous and previous["id"]}


def encoded(content):
    return json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def values(content):
    """Nur die Werte, für den Vergleich zweier Berechnungen. Produkte ohne Werte zählen nicht."""
    return {(row["code"], row["product"]): (row["value"], row["previous"]) for row in content["figures"] if row["value"] or row["previous"]}


def differences(stored, fresh):
    """Kennzahlen, die sich zwischen zwei Berechnungen unterscheiden, mit beiden Werten des Quartals."""
    old, new, rows = values(stored), values(fresh), {(row["code"], row["product"]): row for content in (fresh, stored) for row in content["figures"]}
    return [{"code": key[0], "label": row["label"], "unit": row["unit"], "product": key[1], "stored": old.get(key, (0, 0))[0], "now": new.get(key, (0, 0))[0],
             "previous_changed": old.get(key, (0, 0))[1] != new.get(key, (0, 0))[1]} for key, row in rows.items() if old.get(key, (0, 0)) != new.get(key, (0, 0))]
