"""Hinweise per E-Mail: entscheiden, senden, nachholen und Einstellung ändern."""
from contextlib import closing

from . import clock
from .store import open_store
from ..auth import service as auth
from ..modules.billing.payments import text_input
from ..modules.customers import identity, mail_hints
from ..modules.customers.privacy import measures
from ..modules.documents import deliveries, mail

RULES = mail_hints.RULES
NOTES = {True: "Wir schreiben Ihnen eine E-Mail, wenn neue Post für Sie im Portal liegt.",
         False: "Sie erhalten keine Hinweise per E-Mail. Wichtige Schreiben kommen per Post und stehen zusätzlich im Portal."}


def notify(db, customer_id, news_at, occasion, today):
    """Kennung eines Hinweises, der diese Neuigkeit abdeckt, oder ``None``. Sendet höchstens eine E-Mail.

    Der Aufrufer hält die Schreibsperre und hat geprüft, dass der Kunde das Portal nutzen kann. Ein Fehler des Versandwegs ist ein gespeicherter Fehlversuch.
    """
    members = identity.members(db, customer_id)
    if not mail_hints.enabled(db, members):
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
        for customer_id, found in mail_hints.news(db, today, deliveries.RULESET).items():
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
        for notice_id in mail_hints.outdated(db, mail.stored(), today):
            mail.discard(notice_id)


def discard_of(customer_ids, path=None):
    """Entfernt die abgelegten E-Mails gelöschter Kunden. Wiederholbar."""
    with closing(open_store(path)) as db:
        for notice_id in mail_hints.notice_ids(db, customer_ids):
            mail.discard(notice_id)


def _known(db, customer_id):
    if not isinstance(customer_id, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
        raise ValueError("Kunde nicht gefunden.")
    return identity.canonical(db, customer_id)


def _view(db, customer_id, internal):
    members = identity.members(db, customer_id)
    enabled = mail_hints.enabled(db, members)
    if not internal:
        return {"enabled": enabled, "email": identity.version_at(db, customer_id, clock.today())["email"], "note": NOTES[enabled]}
    return {"enabled": enabled, "default_on": RULES.default_on, "changes": mail_hints.preferences(db, members), "notices": mail_hints.notices(db, members)}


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
