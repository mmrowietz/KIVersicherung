"""Schlägt nach festen Merkmalen vor, überfällige Beiträge gerichtlich geltend zu machen (E40). Freigeben und einreichen bleibt bei einer Person."""
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal

from . import clock, receivables, recovery_statement
from .store import open_store
from ..modules.disputes import recoveries
from ..modules.followups import journal
from ..modules.followups.rules import RECOVERY_PROPOSALS as RULES
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import RECOVERY_PROPOSALS as PROCESS

PROVISIONS = "§§ 195, 199 BGB"


def _ripe(db, entry, today):
    """Seit der Wartezeit durchsetzbar, nicht verjährt und noch nie vorgeschlagen. Was eine Person verworfen hat, schlägt die Regel nicht erneut vor."""
    earlier = str(date.fromisoformat(today) - timedelta(days=RULES.grace_days))
    owner = entry["policy_id"], entry["customer_id"], None, None
    waited = {item["key"] for item in receivables.of_owner(db, *owner, earlier)}
    known = {item["key"] for recovery in recoveries.of_policy(db, entry["policy_id"], (entry["customer_id"],)) for item in recovery["items"]}
    return [item for item in receivables.of_owner(db, *owner, today) if item["key"] in waited - known
            and recovery_statement.limitation(db, {**item["columns"], "due_date": item["due"]}, today)["state"] == "running"]


def _propose(db, entry, today, recorded):
    if not oversight.may_run(db, PROCESS, RULES.version):
        return False
    items = _ripe(db, entry, today)
    total = sum((Decimal(item["open"]) for item in items), Decimal("0.00"))
    if total * 100 < RULES.minimum_cents:
        return False
    owner = {"policy_id": entry["policy_id"], "customer_id": entry["customer_id"], "claim_id": None, "recourse_id": None}
    reason = f"Beiträge von zusammen {total} {items[0]['currency']} sind seit mindestens {RULES.grace_days} Tagen zu Ende gemahnt (Regel {RULES.version})."
    recovery_id = recoveries.create(db, owner, "payment_order", reason, sorted(items, key=lambda item: (item["due"], item["label"])), None,
                                    journal.ACTOR, recorded)
    journal.record(db, PROCESS, RULES.version, "recovery", recovery_id, "proposed", reason,
                   {"customer_id": entry["customer_id"], "items": [item["key"] for item in items], "total": str(total)}, PROVISIONS, recorded,
                   policy_id=entry["policy_id"])
    return True


def supervise(today=None, path=None):
    """Tageslauf: Liefert die Zahl der geprüften Forderungen, der Vorschläge und der Fehler."""
    changed = failed = 0
    with closing(open_store(path)) as db:
        day = today or clock.today()
        found = [entry for entry in receivables.available(db, day) if entry["claim_id"] is None]
        for entry in found:
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    changed += _propose(db, entry, day, clock.utc_now())
            except Exception as error:  # Ein fehlerhafter Fall darf die übrigen nicht aufhalten.
                failed += 1
                print(f"Forderung zu Vertrag {entry['policy_id']}: {type(error).__name__}, wird wiederholt.")
    return len(found), changed, failed
