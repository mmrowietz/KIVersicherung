"""Zahl der Fälle, die auf einen angehaltenen Ablauf warten. Sie gehen nicht verloren, nach der Fortsetzung bearbeitet er sie."""
from contextlib import closing

from ..automation import worker
from ..database import access_store, adjustment_store, clock, conclusion_store, delivery_store, refund_store, renewal_store, termination_store, withdrawal_store
from ..database.store import open_store
from ..modules.bank import journal as bank
from ..modules.billing import dunning
from ..modules.billing import service as billing
from ..modules.readings import journal as reading_journal
from ..modules.claims import analysis_journal
from ..modules.customers import triage
from ..modules.disputes import letters
from ..modules.oversight import register

_FIND = {register.CONCLUSION: lambda db, today: conclusion_store.open_applications(db), register.WITHDRAWALS: lambda db, today: withdrawal_store.open_declarations(db),
         register.RENEWALS: renewal_store.policies_due, register.ADJUSTMENTS: adjustment_store.policies_due, register.INVOICES: billing.policies_due_for_follow_up,
         register.DUNNING: dunning.policies_to_check, register.PROPOSALS: termination_store.policies_to_propose, register.REFUNDS: refund_store.policies_due,
         register.BANK: lambda db, today: bank.pending(db),
         register.EVENTS: worker.policies_open, register.DELIVERY: delivery_store.policies_due,
         register.CLAIM_ANALYSIS: lambda db, today: analysis_journal.waiting(db),
         register.MESSAGE_TRIAGE: lambda db, today: reading_journal.waiting(db, triage.APPLICATION),
         register.LETTER_READING: lambda db, today: reading_journal.waiting(db, letters.APPLICATION),
         register.INVITATIONS: lambda db, today: access_store.portal_access.due(db, None)}


def counts(codes, path=None):
    """Je Ablauf die Zahl der wartenden Anträge, Verträge oder Aufträge. Abläufe ohne solche Fälle fehlen."""
    if not (chosen := [code for code in codes if code in _FIND]):
        return {}
    with closing(open_store(path)) as db:
        return {code: len(_FIND[code](db, clock.today())) for code in chosen}
