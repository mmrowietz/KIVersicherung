"""Zustimmung der Geschäftsleitung zu einem Großschaden, für Tests mit Leistungen über der Grenze."""
from contextlib import closing

from backend.database import clock, large_loss_store
from backend.database.store import open_store
from backend.modules.governance import journal as governance

VOTERS = ("lena", "max")


def adopt(claim_id):
    """Zwei Mitglieder stimmen der letzten Vorlage zu. Ihre Rollen prüft sonst die Schnittstelle."""
    with closing(open_store()) as db, db:
        resolution, = db.execute("SELECT resolution_id FROM claim_large_losses WHERE claim_id = ? ORDER BY id DESC LIMIT 1", (claim_id,)).fetchone()
        for name in VOTERS:
            governance.insert(db, "governance_votes", {"resolution_id": resolution, "outcome": "approved", "reason": None}, name, clock.utc_now())


def allow(claim_id, up_to, actor="anna"):
    large_loss_store.submit(claim_id, up_to, "Hoher Schaden", actor)
    adopt(claim_id)
