"""Dateianhänge annehmen, prüfen, ausgeben und aufräumen.

Eintrag und Inhalt entstehen gemeinsam. Die Prüfung folgt in einer eigenen Transaktion, damit ein langsamer Virenscanner den
Bestand nicht sperrt. Bis zum Ergebnis lässt sich die Datei nicht öffnen.
"""
import time
from contextlib import closing

from . import clock
from .conversation_store import assign_by_rule, own, require_kept, require_reachable
from .store import open_store
from ..modules.claims import repository as claims
from ..modules.customers import conversations, identity
from ..modules.customers.privacy import inventory, measures
from ..modules.documents import attachments, file_checks, files
from ..modules.policies import holders

ORPHAN_SECONDS = 24 * 3600


def _claim(db, claim_id, customer_id):
    claim = claims.get(db, claim_id)
    if customer_id is not None and not holders.same(db, claim["customer_id"], customer_id):
        raise claims.UnknownClaim("Schaden nicht gefunden.")
    return claim


def _store(find, column, target_id, name, data, actor, customer_id, path, after=lambda *_: None):
    """``after`` ergänzt in derselben Transaktion, was zum Ziel gehört."""
    details, file_id = attachments.read(name, data), None
    sender = "insurer" if customer_id is None else "customer"
    try:
        with closing(open_store(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            item = find(db, target_id, customer_id)
            owner = identity.canonical(db, item["customer_id"])
            measures.require_unrestricted(db, owner)
            require_kept(db, item, owner)
            recorded = clock.utc_now()
            if sender == "customer":
                conversations.require_quota(db, identity.members(db, owner), clock.business_day(recorded))
            file_id = attachments.add(db, (column, target_id), details, data, owner, sender, actor, recorded)
            after(db, file_id, sender, recorded)
    except BaseException:
        if file_id:
            files.discard(file_id)
        raise
    try:
        check(file_id, path)
    except Exception as error:  # Der Tageslauf wiederholt die Prüfung, die Datei bleibt bis dahin gesperrt.
        print(f"Anhang {file_id}: {type(error).__name__}, Prüfung wird wiederholt.")
    with closing(open_store(path)) as db:
        return attachments.view(attachments.find(db, file_id), customer_id is None)


def attach_to_claim(claim_id, name, data, actor, *, customer_id=None, path=None):
    """Dateien des Kunden gelten als neue Angabe zum Schaden. Dateien des Versicherers bleiben intern."""
    return _store(_claim, "claim_id", claim_id, name, data, actor, customer_id, path)


def attach_to_conversation(conversation_id, name, data, actor, *, customer_id=None, path=None):
    """Eine Datei des Kunden wartet wie eine Nachricht auf Antwort. Eine Datei des Versicherers ersetzt keine Antwort."""
    def after(db, file_id, sender, recorded):
        if sender == "insurer":
            require_reachable(db, conversations.find(db, conversation_id)["customer_id"])
        conversations.add(db, conversation_id, "file", sender, actor, recorded, attachment_id=file_id)
        if sender == "customer":
            assign_by_rule(db, conversation_id, recorded)
    return _store(own, "conversation_id", conversation_id, name, data, actor, customer_id, path, after)


def check(file_id, path=None):
    """Prüft eine offene Datei und hält das Ergebnis fest. Beanstandete Inhalte werden sofort entfernt."""
    with closing(open_store(path)) as db:
        item = attachments.find(db, file_id)
        if item["state"] != "pending":
            return None
        outcome, reason, scanner = file_checks.check(item["media_type"], attachments.content(item))
        with db:
            db.execute("BEGIN IMMEDIATE")
            attachments.finish(db, file_id, outcome, reason, scanner, clock.utc_now())
        outcome = attachments.find(db, file_id)["state"]
    if outcome == "blocked":
        files.discard(file_id)
    return outcome


def open_file(file_id, *, customer_id=None, path=None):
    """Inhalt einer geprüften Datei. Kunden erhalten nur, was sie selbst oder im Postfach sehen."""
    with closing(open_store(path)) as db:
        item = attachments.find(db, file_id)
        hidden = customer_id is not None and (not holders.same(db, item["customer_id"], customer_id)
                                              or item["claim_id"] and item["sender"] == "insurer")
        if hidden or item["sha256"] == inventory.ERASED_HASH:
            raise attachments.UnknownFile("Datei nicht gefunden.")
        if item["state"] != "released":
            raise ValueError("Die Datei wird noch geprüft." if item["state"] == "pending" else f"Die Datei wurde nicht angenommen. {item['reason']}")
        return attachments.content(item), item["media_type"], attachments.download_name(item)


def recheck(path=None):
    """Wiederholt offene Prüfungen und entfernt Inhalte ohne Eintrag. Liefert Zahl der offenen, erledigten und gescheiterten."""
    with closing(open_store(path)) as db:
        waiting = attachments.pending(db)
        for name in attachments.unknown(db, files.older_than(time.time() - ORPHAN_SECONDS)):
            files.discard(name)
        attachments.discard_unneeded(db, inventory.ERASED_HASH)
    done = failed = 0
    for file_id in waiting:
        try:
            done += check(file_id, path) is not None
        except Exception as error:
            failed += 1
            print(f"Anhang {file_id}: {type(error).__name__}, Prüfung wird wiederholt.")
    return len(waiting), done, failed


def discard_erased(path=None):
    """Nach einem Löschlauf: Inhalte zu überschriebenen Einträgen entfernen."""
    with closing(open_store(path)) as db:
        attachments.discard_unneeded(db, inventory.ERASED_HASH)
