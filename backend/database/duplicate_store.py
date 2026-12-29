"""Doppelte Datensätze derselben Person finden und dem Kunden einen Code anbieten.

Zusammengeführt wird erst mit dem Code aus dem Brief, siehe ``access_store.link_contract``. Das Portal nennt keine Angaben des anderen Datensatzes.
"""
from contextlib import closing

from . import access_store, clock, conversation_store
from .store import open_store
from ..auth import access_codes
from ..modules.customers import identity, portal_access
from ..modules.customers.privacy import measures
from ..modules.customers.self_service import DUPLICATES as RULES
from ..modules.customers.self_service import same_identity
from ..modules.followups import journal
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import DUPLICATES as PROCESS
from ..modules.policies import holders

PROVISIONS = "Art. 5, 32 DSGVO"


def _found(db, root, today):
    """Vertrag eines anderen Datensatzes mit gleichem Namen, Geburtsdatum und gleicher Anschrift, oder ``None``."""
    own = identity.version_at(db, root, today)
    if own is None or not own["birth_date"]:
        return None
    rows = db.execute("""
        SELECT v.* FROM customer_time_intervals i JOIN customer_versions v ON v.id = i.version_id
        WHERE v.birth_date = ? AND i.technical_valid_to IS NULL AND i.business_valid_from <= ? AND (i.business_valid_to IS NULL OR ? < i.business_valid_to)
        ORDER BY v.customer_id
    """, (own["birth_date"], today, today)).fetchall()
    for row in rows:
        other = row["customer_id"]
        if other == root or identity.canonical(db, other) != other or not same_identity(row, own) or measures.portal_locked(db, other):
            continue
        members = identity.members(db, other)
        policy_id = next((item for item in holders.ever_held(db, members) if holders.holder_at(db, item, today) in members), None)
        if policy_id:
            return other, policy_id
    return None


def _view(db, found, today):
    if found is None:
        return {"offer": False, "sent": False}
    return {"offer": True, "sent": access_codes.created_since(found[1], clock.day_start(today)) or not portal_access.may_request(db, found[0], today)}


def own_duplicate(customer_id, path=None):
    with closing(open_store(path)) as db:
        root, today = identity.canonical(db, customer_id), clock.today()
        measures.require_open(db, root)
        return _view(db, _found(db, root, today), today)


def request_duplicate_code(customer_id, actor, path=None):
    """Sendet den Code zum anderen Vertrag per Post an die gemeinsame Anschrift."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        root, today = identity.canonical(db, customer_id), clock.business_day(recorded)
        measures.require_open(db, root)
        found = _found(db, root, today)
        if found is None:
            raise ValueError("Es gibt keinen weiteren Datensatz mit Ihren Angaben.")
        if _view(db, found, today)["sent"]:
            raise ValueError("Ein Code ist schon unterwegs oder die Zahl der Briefe ist erreicht. Bitte prüfen Sie Ihre Post.")
        order_id = conversation_id = None
        if oversight.may_run(db, PROCESS, RULES.version):
            order_id = portal_access.order(db, found[1], found[0], "request", recorded)
            outcome, summary = "offered", "Code zur Zusammenführung versendet."
        else:
            conversation_id = conversation_store.open_in(db, root, "general", "Zweiter Datensatz", "Ich werde vermutlich doppelt geführt. Bitte führen Sie meine Daten zusammen.", actor, recorded)
            outcome, summary = "referred", "Die Regel ist angehalten."
        journal.record(db, PROCESS, RULES.version, "customer", root, outcome, summary, {"order_id": order_id}, PROVISIONS, recorded, customer_id=root)
    if order_id:
        try:
            access_store.send(order_id, path)
        except Exception as error:  # Der Auftrag bleibt offen, der Tageslauf sendet ihn.
            print(f"Portalzugang {order_id}: {type(error).__name__}, Versand wird wiederholt.")
    return {"outcome": outcome, "conversation_id": conversation_id}
