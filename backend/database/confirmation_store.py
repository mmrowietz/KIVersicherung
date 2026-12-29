"""Zweiter Faktor im Kundenportal: Code senden, eingeben, prüfen und auf Änderungen hinweisen.

``require`` ist die einzige Prüfung. Die HTTP-Schicht ruft sie vor jeder Behandlung aus ``channels.CONFIRMED`` auf.
"""
from contextlib import closing

from . import clock, settlement
from .store import open_store
from ..auth import one_time_codes
from ..auth import service as auth
from ..modules.customers import confirmations, identity, mail_addresses
from ..modules.customers.privacy import measures
from ..modules.documents import customer_letters, mail, outbox

RULES = confirmations.RULES
HELP = ("Erreichen Sie beide Wege nicht, schreiben Sie uns über das Postfach oder einen Brief an die Adresse auf Ihren Unterlagen. "
        "Eine Person erledigt Ihr Anliegen dann ohne Portal.")


class ConfirmationRequired(Exception):
    """Angemeldet, aber der zweite Faktor fehlt. Es wurde nichts gelesen oder geändert."""


def require(customer_id, session, path=None):
    with closing(open_store(path)) as db:
        if confirmations.confirmed_until(db, identity.members(db, customer_id), session, clock.utc_now()) is None:
            raise ConfirmationRequired("Bitte bestätigen Sie zuerst mit einem Code, dass Sie es sind.")


def _letter_from(username, today):
    """Erster Tag für einen Brief, falls er heute noch nicht zählt."""
    stamp = auth.password_letter_at(username)
    day = RULES.letter_from(clock.business_day(stamp) if stamp else None)
    return day if day and day > today else None


def _view(db, root, session, username, now):
    members, today = identity.members(db, root), clock.business_day(now)
    version = identity.version_row(db, root, today)
    codes = confirmations.open_codes(db, members, session, now)
    blocked = _letter_from(username, today)
    return {
        "confirmed_until": confirmations.confirmed_until(db, members, session, now),
        "mail": {"available": version is not None and mail_addresses.state(db, root, today) != "undeliverable",
                 "address": version and confirmations.masked(version["email"]), "code_open": "mail" in codes, "minutes": RULES.mail_minutes},
        "letter": {"available": blocked is None, "available_from": blocked, "code_open": "letter" in codes, "days": RULES.letter_days},
        "help": HELP}


def status(customer_id, session, username, path=None):
    with closing(open_store(path)) as db:
        return _view(db, identity.canonical(db, customer_id), session, username, clock.utc_now())


def request(customer_id, channel, session, username, path=None):
    """Sendet einen neuen Code. Er ersetzt den vorigen auf demselben Weg."""
    if channel not in ("mail", "letter"):
        raise ValueError("Bitte E-Mail oder Brief wählen.")
    if not session:
        raise ValueError("Bitte melden Sie sich neu an.")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        root, now = identity.canonical(db, customer_id), clock.utc_now()
        measures.require_open(db, root)
        view = _view(db, root, session, username, now)
        if not view[channel]["available"]:
            raise ValueError("An Ihre E-Mail-Adresse kommt zurzeit nichts an. Bitte wählen Sie den Brief." if channel == "mail" else
                             f"Ihr Passwort stammt aus einem Brief. Ein zweiter Brief wäre kein zusätzlicher Schutz und ist erst ab {view['letter']['available_from']} möglich.")
        if not confirmations.may_send(db, identity.members(db, root), channel, clock.business_day(now)):
            raise ValueError("Heute sind keine weiteren Codes möglich." if channel == "mail" else f"Mehr als {RULES.letters} Briefe in {RULES.letter_period} Tagen sind nicht möglich.")
        code, code_id = one_time_codes.new_code(), confirmations.new_id()
        version = identity.version_row(db, root, clock.business_day(now))
        outcome = "sent"
        if channel == "mail":
            try:
                mail.send_confirmation(code_id, version["email"], code, RULES.mail_minutes)
            except Exception:  # Der Fehlversuch bleibt gespeichert und zählt für die Tagesgrenze.
                outcome = "failed"
        confirmations.record_code(db, code_id, root, version["id"], channel, session, code, outcome, username, now)
        if channel == "letter":
            customer_letters.confirmation_code(db, code_id, code, RULES.letter_days, settlement.recipient(db, root), now)
        return _view(db, root, session, username, now) | {"sent": outcome == "sent"}


def confirm(customer_id, code, session, username, path=None):
    """Prüft die Eingabe. Ein falscher Code ist gespeichert und deshalb kein Fehler der Anfrage."""
    if not isinstance(code, str) or not 1 <= len(code.strip()) <= 40:
        raise ValueError("Bitte den Code eingeben.")
    if not session:
        raise ValueError("Bitte melden Sie sich neu an.")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        root, now = identity.canonical(db, customer_id), clock.utc_now()
        measures.require_open(db, root)
        codes = confirmations.open_codes(db, identity.members(db, root), session, now)
        if not codes:
            raise ValueError("Es gibt keinen gültigen Code. Bitte einen neuen anfordern.")
        right = confirmations.enter(db, list(codes.values()), code, session, username, now)
        view = _view(db, root, session, username, now) | {"confirmed": right is not None}
    if right is not None and right["channel"] == "letter":
        outbox.discard(right["id"])
    return view


def addressee(customer_id, path=None):
    """Kunde und Fassung mit der heutigen E-Mail-Adresse. Vor einer Änderung gelesen, damit der Hinweis an die bisherige Adresse geht."""
    with closing(open_store(path)) as db:
        root = identity.canonical(db, customer_id)
        version = identity.version_row(db, root)
        return version and {"customer_id": root, "version_id": version["id"], "email": version["email"]}


def notify(addressee, occasion, path=None):
    """Weist auf eine Änderung hin. Der Hinweis lässt sich nicht abschalten, sein Scheitern hält die Änderung nicht auf."""
    if addressee is None:
        return False
    notice_id, outcome = confirmations.new_id(), "sent"
    try:
        with closing(open_store(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            try:
                mail.send_security_notice(notice_id, addressee["email"], occasion)
            except Exception:
                outcome = "failed"
            confirmations.record_notice(db, notice_id, addressee["customer_id"], addressee["version_id"], occasion, outcome, mail.SECURITY_TEMPLATE, clock.utc_now())
    except Exception as error:
        print(f"Sicherheitshinweis {notice_id}: {type(error).__name__}")
        return False
    return outcome == "sent"


def discard_finished(path=None):
    """Entfernt Briefe mit verbrauchten, ersetzten oder abgelaufenen Codes aus der Postablage. Wiederholbar."""
    with closing(open_store(path)) as db:
        finished = confirmations.finished_letters(db, clock.utc_now())
    for code_id in finished:
        outbox.discard(code_id)


def discard_of(customer_ids, path=None):
    """Entfernt abgelegte E-Mails und Briefe gelöschter Kunden. Wiederholbar."""
    with closing(open_store(path)) as db:
        ids = confirmations.file_ids(db, customer_ids)
    for file_id in ids:
        mail.discard(file_id)
        outbox.discard(file_id)
