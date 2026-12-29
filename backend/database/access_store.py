"""Portalzugang nach Regeln: Einladung zum Vertrag, Code auf Wunsch, Einlösung und Zuordnung weiterer Verträge.

Der Auftrag entsteht mit dem Vertrag. ``send`` erzeugt den Code unter der Schreibsperre des Bestands, danach die Schreibsperre der
Konten. Bricht der Versand ab, bleibt der Auftrag offen und der Tageslauf sendet einen neuen Code.
"""
from contextlib import closing
from datetime import date, datetime, timedelta

from . import clock, confirmation_store, settlement
from .customer_store import merge_customers
from .store import open_store
from ..auth import access_codes, one_time_codes
from ..modules.customers import identity, portal_access
from ..modules.customers.privacy import measures
from ..modules.customers.service import ADDRESS_FIELDS
from ..modules.documents import access_letters, outbox
from ..modules.policies import holders

RULES = portal_access.RULES
REQUESTED = ("Gehören Vertragsnummer und Nachname zusammen, senden wir Ihnen einen Code an die Anschrift, die wir für den Vertrag "
             "gespeichert haben. Erhalten Sie kein Schreiben, prüfen Sie bitte Ihre Angaben.")
UNPROVEN = "Vertragsnummer und Code passen nicht zusammen, oder der Code gilt nicht mehr."


class CodeRejected(ValueError):
    pass


def _previous_address(db, customer, today, recorded):
    """Anschrift vor der Frist, bei neueren Kunden die erste, falls sie von der heutigen abweicht. Weitere Änderungen verdecken sie nicht."""
    day = str(date.fromisoformat(today) - timedelta(days=RULES.notice_days))
    known = (datetime.fromisoformat(recorded) - timedelta(days=RULES.notice_days)).isoformat()
    before = identity.version_at(db, customer["id"], day, known) or db.execute(
        "SELECT * FROM customer_versions WHERE customer_id = ? ORDER BY recorded_at, id LIMIT 1", (customer["id"],)).fetchone()
    return before if any(before[field] != customer[field] for field in ADDRESS_FIELDS) else None


def _send(db, order, recorded):
    today = clock.business_day(recorded)
    customer_id = identity.canonical(db, order["customer_id"])
    members = identity.members(db, customer_id)
    state = access_codes.account_state(members)
    if measures.portal_locked(db, customer_id):
        return "blocked", []
    if state == "closed" or state == "own" and order["occasion"] == "contract":
        return "has_account" if order["occasion"] == "contract" else "blocked", []
    customer, code, expires_on = settlement.recipient(db, customer_id), one_time_codes.new_code(), RULES.expires_on(today)
    replaced = access_codes.issue(order["id"], customer_id, members, order["policy_id"], code, expires_on, recorded)
    previous = _previous_address(db, customer, today, recorded)
    if previous:
        access_letters.address_notice(db, order, dict(customer, **{field: previous[field] for field in ADDRESS_FIELDS}), recorded)
    access_letters.code_letter(db, order, code, expires_on, state == "own", customer, recorded)
    return "sent", replaced


def send(order_id, path=None):
    """Führt einen offenen Auftrag aus. Wiederholte und gleichzeitige Aufrufe senden nur ein Schreiben."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        order = portal_access.find(db, order_id)
        if order is None:
            return None
        recorded = clock.utc_now()
        outcome, replaced = _send(db, order, recorded)
        portal_access.finish(db, order_id, outcome, recorded)
    for other in replaced:
        outbox.discard(other)
    return outcome


def due_orders(path=None, policy_id=None):
    with closing(open_store(path)) as db:
        return portal_access.due(db, policy_id)


def expire(path=None):
    """Beendet abgelaufene Codes und entfernt ihre Schreiben aus der Postablage."""
    recorded = clock.utc_now()
    over = access_codes.expire(clock.business_day(recorded), recorded)
    for order_id in over:
        outbox.discard(order_id)
    return len(over)


def _text(value, limit):
    return " ".join(value.split()) if isinstance(value, str) and len(value) <= limit else ""


def _contract(db, number):
    return db.execute("SELECT id, customer_id FROM issued_policies WHERE id = ?", (_text(number, 160).casefold(),)).fetchone()


def _members(db, policy, today):
    """Datensätze des heutigen Versicherungsnehmers. Leer, wenn sein Portalzugang gesperrt ist."""
    holder = policy and identity.canonical(db, holders.holder_at(db, policy["id"], today))
    return (holder, identity.members(db, holder)) if holder and not measures.portal_locked(db, holder) else (None, [])


def request_code(contract_number, last_name, path=None):
    """Code für einen neuen Zugang oder ein vergessenes Passwort. Die Antwort ist immer dieselbe."""
    name, order_id = _text(last_name, 160).casefold(), None
    if not name or not _text(contract_number, 160):
        raise ValueError("Vertragsnummer und Nachname werden benötigt.")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        policy = _contract(db, contract_number)
        holder, members = _members(db, policy, today)
        names = {row[0].casefold() for member in members for row in db.execute(
            "SELECT last_name FROM customer_versions WHERE customer_id = ?", (member,))}
        # Ein zweiter Klick am selben Tag soll den Code im Brief nicht entwerten und keine der drei Anfragen verbrauchen.
        if name in names and portal_access.may_request(db, holder, today) and not access_codes.created_since(policy["id"], clock.day_start(today)):
            order_id = portal_access.order(db, policy["id"], holder, "request", recorded)
    if order_id is None:
        one_time_codes.digest(name, b"0" * 16)  # gleicht die Antwortzeit an
    else:
        try:
            send(order_id, path)
        except Exception as error:  # Der Auftrag bleibt offen. Die Antwort darf den Treffer nicht verraten.
            print(f"Portalzugang {order_id}: {type(error).__name__}, Versand wird wiederholt.")
    return {"status": "received", "message": REQUESTED}


def _code(value):
    if not isinstance(value, str) or not 0 < len(value) <= 40:
        raise CodeRejected(UNPROVEN)
    return value


def _holder_of(contract_number, path):
    recorded = clock.utc_now()
    today = clock.business_day(recorded)
    with closing(open_store(path)) as db:
        policy = _contract(db, contract_number)
        holder, members = _members(db, policy, today)
    return policy["id"] if policy else "", holder, members, {"today": today, "recorded": recorded, "attempts": RULES.attempts}


def _finished(order_id):
    if order_id:
        outbox.discard(order_id)


def activate(contract_number, code, username=None, password=None, path=None):
    """Richtet ein Konto ein oder setzt sein Passwort neu. Ohne Passwort folgt erst die Auswahl."""
    if password is None and username is not None:
        raise ValueError("Benutzername und Passwort werden gemeinsam benötigt.")
    policy_id, holder, members, options = _holder_of(contract_number, path)
    result, ended = access_codes.activate(policy_id, holder, members, _code(code), username, password, **options)
    _finished(ended)
    if result is None:  # Erst nach der Transaktion, damit der Fehlversuch gespeichert ist.
        raise CodeRejected(UNPROVEN)
    if result["status"] == "active" and result["account"] == "existing":
        confirmation_store.notify(confirmation_store.addressee(holder, path), "password", path)  # Wer nur die Post liest, bleibt so nicht unbemerkt.
    return result


def _same_person(db, first, second):
    """Der Code belegt die Anschrift, Vorname und Geburtsdatum müssen zusätzlich übereinstimmen."""
    names = [identity.version_at(db, customer_id)["first_name"].casefold() for customer_id in (first, second)]
    born = [identity.known_birth_dates(db, customer_id) for customer_id in (first, second)]
    return names[0] == names[1] and len(born[0]) == 1 and born[0] == born[1]


def link_contract(customer_id, contract_number, code, path=None):
    """Führt einen zweiten Datensatz derselben Person mit dem angemeldeten Kunden zusammen."""
    policy_id, holder, members, options = _holder_of(contract_number, path)
    with closing(open_store(path)) as db:
        own = identity.canonical(db, customer_id)
    if holder == own:
        raise ValueError("Dieser Vertrag gehört bereits zu Ihrem Zugang.")
    order_id, locked = access_codes.redeem(policy_id, members, _code(code), **options)
    _finished(locked)
    if order_id is None:
        raise CodeRejected(UNPROVEN)
    try:
        with closing(open_store(path)) as db:
            same = _same_person(db, holder, own)
        if not same:
            raise ValueError("Vorname oder Geburtsdatum weichen von Ihrem Zugang ab.")
        merge_customers(holder, own, identity.SELF_LINKED, path)
    except Exception as error:
        access_codes.reopen(order_id)  # Der Code bleibt nutzbar, etwa für ein eigenes Konto zu diesem Vertrag.
        if isinstance(error, ValueError):
            raise ValueError(f"Der Vertrag lässt sich nicht zuordnen und bleibt getrennt. {error}") from None
        raise
    _finished(order_id)
    return {"status": "linked", "contract_number": policy_id}


def access_overview(customer_id, path=None):
    """Einladungen und Schreiben eines Kunden für Mitarbeitende, ohne Code."""
    with closing(open_store(path)) as db:
        if not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
            raise ValueError("Kunde nicht gefunden.")
        members = identity.members(db, customer_id)
        orders, letters = portal_access.of_customer(db, members)
        locked = measures.portal_locked(db, customer_id)
    codes = access_codes.states([order["id"] for order in orders])
    return {"account": access_codes.account_state(members), "locked": locked,
            "orders": [dict(order, code=codes.get(order["id"])) for order in orders], "letters": letters}
