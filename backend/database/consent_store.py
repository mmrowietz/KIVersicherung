"""Einwilligung in die Sofortbearbeitung durch KI: Einstellung des Kunden, Wahl je Schaden und Widerruf."""
from contextlib import closing

from . import claim_store, clock
from .store import open_store
from ..modules.billing.payments import text_input
from ..modules.claims import consents
from ..modules.customers import identity
from ..modules.customers.privacy import measures


def _known(db, customer_id):
    if not isinstance(customer_id, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
        raise ValueError("Kunde nicht gefunden.")
    return identity.canonical(db, customer_id)


def _wish(granted, notice_version):
    if not isinstance(granted, bool):
        raise ValueError("Bitte angeben, ob Sie einwilligen.")
    if granted:
        consents.require_notice(notice_version)


def _view(db, members, internal=False):
    result = {**consents.setting(db, members), "notice": consents.notice()}
    return result | {"claims": len(consents.given_claims(db, members)), "changes": consents.history(db, members)} if internal else result


def instant_decision(customer_id, internal=False, path=None):
    with closing(open_store(path)) as db:
        root = _known(db, customer_id)
        measures.require_unrestricted(db, root)
        return _view(db, identity.members(db, root), internal)


def _withdraw_all(db, root, members, actor, reason=None):
    now, state = clock.utc_now(), consents.setting(db, members)
    if state["granted"] or state["outdated"]:
        consents.record(db, root, None, False, "setting", actor, now, reason)
    for claim_id in consents.given_claims(db, members):
        consents.record(db, root, claim_id, False, "setting", actor, now, reason)


def change_instant_decision(customer_id, granted, actor, notice_version=None, path=None):
    """Einwilligen gilt für künftige Schäden, der Widerruf für alle. Dieselbe Wahl erneut zu speichern, ändert nichts."""
    _wish(granted, notice_version)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        root = _known(db, customer_id)
        measures.require_open(db, root)
        members = identity.members(db, root)
        if not granted:
            _withdraw_all(db, root, members, actor)
        elif not consents.setting(db, members)["granted"]:
            consents.record(db, root, None, True, "setting", actor, clock.utc_now())
        return _view(db, members)


def withdraw_instant_decision(customer_id, reason, actor, path=None):
    """Widerruf für den Kunden, etwa nach einem Anruf. Einwilligen kann nur der Kunde selbst."""
    reason = text_input(reason, "Eine Begründung", required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        root = _known(db, customer_id)
        measures.require_unrestricted(db, root)
        members = identity.members(db, root)
        _withdraw_all(db, root, members, actor, reason)
        return _view(db, members, True)


def change_claim_instant_decision(claim_id, granted, actor, *, customer_id, notice_version=None, path=None):
    """Wahl des Kunden für einen gemeldeten Schaden."""
    _wish(granted, notice_version)

    def change(db, claim, members, recorded):
        state = consents.of_claim(db, claim["id"])
        if granted and not claim_store.undecided(claim):
            raise ValueError("Über diesen Schaden ist schon entschieden.")
        if state["granted"] != granted or state["outdated"]:
            consents.record(db, claim["customer_id"], claim["id"], granted, "claim", actor, recorded)
    return claim_store.write_claim(claim_id, change, customer_id, path)
