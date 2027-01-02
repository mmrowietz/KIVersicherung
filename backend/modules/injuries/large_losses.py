"""Großschäden: Ab welcher Leistung zwei Personen der Geschäftsleitung zustimmen müssen (E67)."""
from dataclasses import dataclass
from decimal import Decimal

from ..claims import models
from ..governance import journal as governance

KIND = "large_loss"
ZERO = Decimal("0.00")


@dataclass(frozen=True)
class LargeLossRules:
    version: str
    threshold: Decimal

    def __post_init__(self):
        if not self.version or self.threshold <= 0:
            raise ValueError("Die Regel für Großschäden ist ungültig.")


RULES = LargeLossRules("grossschaden-demo-v1", Decimal("50000"))


def benefit(items, new=None):
    """Summe der Leistungen aller Teilschäden. ``new`` ersetzt Beträge je Nummer, ``None`` steht für keine Leistung."""
    new = new or {}
    return sum((Decimal((new[item["position"]] if item["position"] in new else (item["decision"] or item["advance"] or {}).get("amount")) or 0) for item in items), ZERO)


def of_claim(db, claim_id):
    """Vorlagen zu diesem Schaden mit dem Stand des Beschlusses, neueste zuerst."""
    rows = db.execute("SELECT * FROM claim_large_losses WHERE claim_id = ? ORDER BY id DESC", (claim_id,)).fetchall()
    known = {item["id"]: item for item in governance.resolutions(db)} if rows else {}
    return [dict(row, **{key: known[row["resolution_id"]][key] for key in ("state", "state_label", "votes", "decided_at")}) for row in rows]


def approved(db, claim_id):
    """Betrag, bis zu dem die Geschäftsleitung zuletzt zugestimmt hat."""
    return next((Decimal(item["up_to"]) for item in of_claim(db, claim_id) if item["state"] == "adopted"), ZERO)


def require(db, claim, total, before=ZERO):
    """``before`` ist die Summe vor diesem Schritt. Nur ein Anstieg braucht die Zustimmung."""
    if total <= RULES.threshold or total <= before:
        return
    limit = approved(db, claim["id"])
    if total > limit:
        raise ValueError(f"Großschaden: Die Leistungen zu diesem Schaden betragen zusammen {total:.2f} EUR. Über {RULES.threshold:.2f} EUR entscheiden zwei Personen der Geschäftsleitung. "
                         + (f"Zugestimmt haben sie bis {limit:.2f} EUR." if limit else "Ihre Zustimmung fehlt noch."))


def read(up_to, reason):
    amount = models.amount(up_to, "Der Betrag")
    if amount is None or Decimal(amount) <= RULES.threshold:
        raise ValueError(f"Vorgelegt wird ein Betrag über {RULES.threshold:.2f} EUR.")
    return Decimal(amount), models.text(reason, "Die Begründung", models.MAX_DESCRIPTION, required=True)


def wording(claim, labels, up_to, reason, annuities):
    """Was die Geschäftsleitung liest. Gesundheitsdaten stehen nur in der Gesundheitsakte."""
    lines = [f"Zum Schaden {claim['number']} vom {claim['occurred_on']} sollen Leistungen bis zusammen {up_to:.2f} EUR möglich sein.", "", "Teilschäden:"]
    for item in claim["items"]:
        granted = (item["decision"] or item["advance"] or {}).get("amount")
        limit = f"Leistungsgrenze {item['coverage_limit']} EUR" if item["coverage_limit"] else "ohne Leistungsgrenze"
        lines.append(f"- Nr. {item['position']}, {labels.get(item['damage_kind'], item['damage_kind'])}: bisher {granted or '0.00'} EUR, gezahlt {item['paid']} EUR, {limit}")
    lines += [f"- Rente {item['number']}: {item['state_label']}, Rückstellung {item['reserve']['amount'] if item['reserve'] else 'noch offen'}" for item in annuities]
    return "\n".join([*lines, "", "Begründung der Schadenbearbeitung:", reason, "",
                      "Gesundheitsdaten stehen nur in der Gesundheitsakte. Wer sie für die Entscheidung braucht, lässt sich dort eintragen."])
