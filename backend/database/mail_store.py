"""Hinweise per E-Mail: entscheiden, senden, nachholen und Einstellung ändern."""
from contextlib import closing
from datetime import date, timedelta

from . import clock
from .store import open_store
from ..auth import one_time_codes
from ..auth import service as auth
from ..modules.billing.payments import text_input
from ..modules.customers import confirmations, identity, mail_addresses, mail_hints
from ..modules.customers.privacy import measures
from ..modules.documents import deliveries, mail

RULES, ADDRESS = mail_hints.RULES, mail_addresses.RULES
NOTES = {True: "Wir schreiben Ihnen eine E-Mail, wenn neue Post für Sie im Portal liegt.",
         False: "Sie erhalten keine Hinweise per E-Mail. Wichtige Schreiben kommen per Post und stehen zusätzlich im Portal."}


def notify(db, customer_id, news_at, occasion, today):
    """Kennung eines Hinweises, der diese Neuigkeit abdeckt, oder ``None``. Sendet höchstens eine E-Mail.

    Der Aufrufer hält die Schreibsperre und hat geprüft, dass der Kunde das Portal nutzen kann. Ein Fehler des Versandwegs ist ein gespeicherter Fehlversuch.
    """
    members = identity.members(db, customer_id)
    if not mail_hints.enabled(db, members) or mail_addresses.state(db, customer_id, today) == "undeliverable":
        return None
    last = mail_hints.last_sent(db, members)
    if last and last["recorded_at"] >= news_at:
        return last["id"]
    if not mail_hints.may_try(db, members, news_at, today):
        return None
    root = identity.canonical(db, customer_id)
    customer, notice_id = identity.version_row(db, root, today), mail_hints.new_id()
    if customer is None:  # Ohne heute gültige Angaben gibt es keine Adresse.
        return None
    try:
        mail.send(notice_id, customer["email"])
        outcome = "sent"
    except Exception:  # Jeder Fehler ist ein Fehlversuch und hält weder Schreiben noch andere Kunden auf.
        outcome = "failed"
    mail_hints.record(db, notice_id, root, customer["id"], occasion, outcome, mail.TEMPLATE, today, clock.utc_now())
    return notice_id if outcome == "sent" else None


def _reachable(db, customer_id):
    return not measures.portal_locked(db, customer_id) and auth.has_customer_access(identity.members(db, customer_id))


def send_due(today=None, path=None):
    """Weist auf ungelesene Nachrichten hin und holt gescheiterte Hinweise nach. Liefert geprüfte, gesendete und gescheiterte."""
    today = clock.effective_date(today or clock.today())
    sent = failed = 0
    with closing(open_store(path)) as db:
        due = {}
        for customer_id, found in mail_hints.news(db, today, deliveries.HINTED).items():
            root = identity.canonical(db, customer_id)
            due[root] = max(due.get(root, found), found)
        for customer_id, (news_at, occasion) in due.items():
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    before = mail_hints.last_sent(db, identity.members(db, customer_id))
                    if not _reachable(db, customer_id) or before and before["recorded_at"] >= news_at:
                        continue
                    sent += notify(db, customer_id, news_at, occasion, today) is not None
            except Exception as error:  # Ein fehlerhafter Datensatz darf die übrigen Kunden nicht aufhalten.
                failed += 1
                print(f"Hinweis für Kunde {customer_id}: {type(error).__name__}")
        _tidy(db, today)
    return len(due), sent, failed


def _tidy(db, today):
    """Leert die Ablage. Unter der Schreibsperre, damit keine E-Mail eines laufenden Vorgangs als verwaist gilt."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        outdated = mail_hints.outdated(db, mail.stored(), today)
        now, since = clock.utc_now(), str(date.fromisoformat(today) - timedelta(days=RULES.keep_days))
        for mail_id in set(outdated) - mail_addresses.valid_codes(db, outdated, now) - confirmations.kept_mails(db, outdated, now, since):
            mail.discard(mail_id)


def discard_of(customer_ids, path=None):
    """Entfernt die abgelegten E-Mails gelöschter Kunden. Wiederholbar."""
    with closing(open_store(path)) as db:
        for notice_id in (*mail_hints.notice_ids(db, customer_ids), *mail_addresses.code_ids(db, customer_ids)):
            mail.discard(notice_id)


def _known(db, customer_id):
    if not isinstance(customer_id, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
        raise ValueError("Kunde nicht gefunden.")
    return identity.canonical(db, customer_id)


def _view(db, customer_id, internal):
    members = identity.members(db, customer_id)
    enabled = mail_hints.enabled(db, members)
    state = mail_addresses.state(db, customer_id)
    address = {"id": state, "label": mail_addresses.STATES[state]}
    if not internal:
        return {"enabled": enabled, "email": identity.version_at(db, customer_id, clock.today())["email"], "note": NOTES[enabled], "address": address,
                "code_open": mail_addresses.open_code(db, customer_id, clock.utc_now()) is not None, "code_hours": ADDRESS.valid_hours}
    return {"enabled": enabled, "address": address, "default_on": RULES.default_on, "changes": mail_hints.preferences(db, members), "notices": mail_hints.notices(db, members)}


def mail_settings(customer_id, internal=False, path=None):
    with closing(open_store(path)) as db:
        root = _known(db, customer_id)
        measures.require_unrestricted(db, root)
        return _view(db, root, internal)


def change_mail_settings(customer_id, enabled, actor, reason=None, internal=False, path=None):
    """Schaltet Hinweise an oder ab. Dieselbe Einstellung erneut zu speichern, ändert nichts."""
    if not isinstance(enabled, bool):
        raise ValueError("Bitte angeben, ob Hinweise per E-Mail gewünscht sind.")
    reason = text_input(reason, "Eine Begründung", required=True) if internal else None
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        root = _known(db, customer_id)
        measures.require_open(db, root)
        if mail_hints.enabled(db, identity.members(db, root)) != enabled:
            mail_hints.choose(db, root, enabled, "internal" if internal else "portal", reason, actor, clock.utc_now())
        return _view(db, root, internal)


def request_mail_code(customer_id, actor, path=None):
    """Sendet einen Code an die gespeicherte Adresse. Ein neuer Code ersetzt den vorigen."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        root = _known(db, customer_id)
        measures.require_open(db, root)
        now = clock.utc_now()
        if mail_addresses.state(db, root) == "confirmed":
            raise ValueError("Ihre E-Mail-Adresse ist schon bestätigt.")
        if not mail_addresses.may_request(db, identity.members(db, root), clock.business_day(now)):
            raise ValueError("Heute sind keine weiteren Codes möglich. Bitte versuchen Sie es morgen wieder.")
        customer = identity.version_row(db, root, clock.business_day(now))
        if customer is None:
            raise ValueError("Es ist keine E-Mail-Adresse gespeichert.")
        code, code_id = one_time_codes.new_code(), mail_hints.new_id()
        try:
            mail.send_code(code_id, customer["email"], code, ADDRESS.valid_hours)
            outcome = "sent"
        except Exception:  # Der Fehlversuch bleibt gespeichert und zählt für die Tagesgrenze.
            outcome = "failed"
        mail_addresses.record_code(db, code_id, root, customer["id"], code, outcome, mail.CODE_TEMPLATE, actor, now)
        return _view(db, root, False) | {"sent": outcome == "sent"}


def confirm_mail_address(customer_id, code, actor, path=None):
    """Bestätigt die Adresse. Ein falscher Code wird gezählt und deshalb gespeichert, nicht als Fehler gemeldet."""
    if not isinstance(code, str) or not 1 <= len(code.strip()) <= 40:
        raise ValueError("Bitte den Code aus der E-Mail eingeben.")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        root = _known(db, customer_id)
        measures.require_open(db, root)
        now = clock.utc_now()
        found = mail_addresses.open_code(db, root, now)
        if found is None:
            raise ValueError("Es gibt keinen gültigen Code. Bitte einen neuen anfordern.")
        right = mail_addresses.enter(db, found, code, actor, now)
        return _view(db, root, False) | {"confirmed": right}


def record_mail_return(mail_id, actor, customer_id=None, path=None):
    """Hält eine unzustellbare E-Mail fest. Wichtige Schreiben, auf die sie hinwies, gehen im nächsten Tageslauf per Post.

    Das Zielsystem ruft diese Funktion mit der Kennung auf, die der Versandweg erhalten hat. ``customer_id`` begrenzt sie auf einen Kunden.
    """
    if not isinstance(mail_id, str):
        raise ValueError("Bitte die Kennung der E-Mail angeben.")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if customer_id is not None:
            root = _known(db, customer_id)
            measures.require_unrestricted(db, root)
            members = identity.members(db, root)
            if mail_id not in (*mail_hints.notice_ids(db, members), *mail_addresses.code_ids(db, members)):
                raise ValueError("Diese E-Mail gehört nicht zu diesem Kunden.")
        mail_addresses.record_return(db, mail_id, actor, clock.utc_now())
        return _view(db, root, True) if customer_id is not None else None
