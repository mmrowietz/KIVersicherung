"""Kleine Schäden nach Regel in der Schadenakte: was der Kunde und was die Sachbearbeitung sieht."""
from ..modules.claims import demands, small_claim_journal, small_claims


def _answers(demand):
    return demand and {"recorded_at": demand["recorded_at"], **{key: demand[key] for key in ("recipient", "recipient_name", "liability", "child")},
                       "items": [{key: entry[key] for key in ("position", "amount", "currency", "invoice_number", "issuer", "attachment_id")} for entry in demand["items"]]}


def for_customer(db, claim):
    """Formular und eigene Angaben. Auffälligkeiten nennt das Portal nicht, nur dass eine Person prüft."""
    known = demands.of_claim(db, claim["id"])
    current = known[-1] if known else None
    return {"available": small_claims.offered(claim), "notice": {"version": demands.NOTICE_VERSION, "lines": demands.NOTICE}, "liability": demands.LIABILITY,
            "child": demands.CHILD, "comparison": small_claims.COMPARISON_NOTE, "assessments": {item["position"]: item["assessment_id"] for item in claim["items"]}, "current": _answers(current),
            "outdated": bool(current) and small_claim_journal.changed_since(db, claim["id"], current["recorded_at"])}


def for_staff(db, claim):
    """Bis zur Entscheidung bleibt das Ergebnis aus Stufe 1 verborgen, sonst beeinflusst es den Vergleich mit der Person."""
    known, checks = demands.of_claim(db, claim["id"]), small_claim_journal.checks(db, claim["id"])
    last = checks[-1] if checks else None
    hidden = bool(last) and last["stage"] == small_claims.COMPARISON and any(item["decision"] is None for item in claim["items"])
    labels = {"recipient": {"customer": "Kunde, hat bereits bezahlt", "claimant": "Geschädigte Person"}, "liability": {"accepted": "anerkannt", "disputed": "bestritten"}, "child": demands.CHILD}
    return {"demand": _answers(known[-1]) if known else None, "labels": labels, "confirmations": len(known), "hidden": hidden, "check": None if hidden else last,
            "hints": small_claim_journal.hints(db, claim["id"]), "hint_outcomes": small_claims.HINT_OUTCOMES}
