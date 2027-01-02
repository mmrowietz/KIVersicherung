"""Großschäden der Geschäftsleitung vorlegen. Abgestimmt wird auf der Seite „Leitung und Beschlüsse“."""
from . import clock, governance_store
from .claim_store import _LABELS, write_claim
from ..modules.governance import journal as governance
from ..modules.injuries import annuities, large_losses


def submit(claim_id, up_to, reason, actor, path=None):
    """Legt die Leistung bis zu diesem Betrag vor. Das kann nur, wer den Schaden prüft."""
    amount, reason = large_losses.read(up_to, reason)

    def action(db, claim, members, recorded):
        if claim["reviewer"] != actor:
            raise ValueError("Bitte den Schaden zuerst selbst in Prüfung nehmen.")
        if any(item["state"] == "open" for item in large_losses.of_claim(db, claim_id)):
            raise ValueError("Zu diesem Schaden wartet schon eine Vorlage auf die Abstimmung.")
        if amount <= large_losses.approved(db, claim_id):
            raise ValueError("Bis zu diesem Betrag hat die Geschäftsleitung schon zugestimmt.")
        found = annuities.of_claim(db, claim_id, clock.business_day(recorded))
        number = governance_store.submit(db, large_losses.KIND, f"Großschaden {claim['number']}: bis {amount:.2f} EUR",
                                         large_losses.wording(claim, _LABELS, amount, reason, found), {"claim_id": claim_id}, actor, recorded)
        governance.insert(db, "claim_large_losses", {"claim_id": claim_id, "resolution_id": number, "up_to": f"{amount:.2f}", "currency": "EUR", "ruleset": large_losses.RULES.version}, actor, recorded)
    write_claim(claim_id, action, path=path)
