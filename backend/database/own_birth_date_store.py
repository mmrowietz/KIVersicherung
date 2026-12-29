"""Berichtigung des Geburtsdatums durch den Kunden (Art. 16 DSGVO).

Was sich ändern würde, zeigt ein Probelauf derselben Folgen, die auch die echte Berichtigung ausführt. Er wird immer zurückgenommen.
"""
import hashlib
import json
from contextlib import closing
from datetime import date
from decimal import Decimal

from . import clock, conversation_store
from .attachment_store import attach_to_conversation
from .customer_store import apply_birth_date
from .store import open_store
from ..modules.billing import service as billing
from ..modules.customers import conversations, identity
from ..modules.customers.privacy import measures
from ..modules.customers.self_service import BIRTH_DATES as RULES
from ..modules.customers.self_service import same_identity
from ..modules.documents import attachments
from ..modules.followups import journal
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import BIRTH_DATES as PROCESS
from ..modules.policies import endorsements, holders
from ..modules.products.age import parse_birth_date

PROVISIONS = "Art. 16 DSGVO; § 19 VVG"
REASON = "Berichtigung durch den Kunden im Portal"
PROOF_SUBJECT = "Nachweis zum Geburtsdatum"
REASONS = {"held": "Die Regel ist angehalten oder nicht freigegeben.", "repeated": "Die Regel hat das Datum schon einmal berichtigt.",
           "other_person": "Das neue Datum spricht für eine andere Person."}


class _Undo(Exception):
    pass


def _premiums(db, members, day):
    """Je Vertrag der Beitrag am Stichtag und alles, was diesem Kunden bisher berechnet wurde."""
    result = {}
    for policy_id in holders.ever_held(db, members):
        billed = sum((Decimal(item["amount"]) for item in billing.list_invoices(db, policy_id) if item["customer_id"] in members), Decimal(0))
        start = db.execute("SELECT business_valid_from FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]
        state, quote = endorsements.state_at(db, policy_id, max(day, start))
        row = db.execute("SELECT premium FROM policy_premium_calculations WHERE id = ?", (state.get("policy_calculation_id"),)).fetchone()
        result[policy_id] = {"premium": row["premium"] if row else quote["premium"], "billed": str(billed)}
    return result


def _try(db, root, birth_date, actor):
    """Führt die Berichtigung zur Probe aus. Liefert die Unterschiede je Vertrag oder ``None``, wenn ein Vertrag mit diesem Datum nicht möglich ist."""
    members, day = identity.members(db, root), clock.today()
    before, result = _premiums(db, members, day), None
    db.execute("SAVEPOINT birth_date_trial")
    try:
        version_id = identity.correct_birth_date(db, root, birth_date, REASON, actor)
        try:
            changed = apply_birth_date(db, root, birth_date, REASON, version_id)
        except ValueError:
            raise _Undo from None
        after = _premiums(db, members, day)
        result = [{"policy_id": policy_id, "premium_before": before[policy_id]["premium"], "premium_after": after[policy_id]["premium"],
                   "difference": str(Decimal(after[policy_id]["billed"]) - Decimal(before[policy_id]["billed"]))} for policy_id in changed]
    except _Undo:
        pass
    finally:
        db.execute("ROLLBACK TO birth_date_trial")
        db.execute("RELEASE birth_date_trial")
    return result


def _other_person(db, root, current, birth_date):
    known = {current["birth_date"]} if current["birth_date"] else identity.known_birth_dates(db, root)
    if not known or not any(RULES.same_person(item, birth_date) for item in known):
        return True
    # Etwa Vater und Sohn mit gleichem Namen an derselben Anschrift.
    rows = db.execute("""SELECT v.* FROM customer_time_intervals i JOIN customer_versions v ON v.id = i.version_id
                         WHERE v.birth_date = ? AND i.technical_valid_to IS NULL""", (birth_date,)).fetchall()
    return any(same_identity(row, current) and identity.canonical(db, row["customer_id"]) != root for row in rows)


def _assess(db, root, birth_date, actor):
    parse_birth_date(birth_date)
    current = identity.version_at(db, root)
    if current["birth_date"] == birth_date:
        raise ValueError("Dieses Geburtsdatum ist schon gespeichert.")
    reasons = [] if oversight.may_run(db, PROCESS, RULES.version) else ["held"]
    if sum(item["outcome"] != "referred" for item in journal.of_customer(db, PROCESS, identity.members(db, root))) >= RULES.corrections:
        reasons.append("repeated")
    if _other_person(db, root, current, birth_date):
        reasons.append("other_person")
    if reasons:
        return {"way": "person", "reasons": reasons, "contracts": []}
    contracts = _try(db, root, birth_date, actor)
    if contracts is None:
        return {"way": "data_only", "reasons": [], "contracts": []}
    moved = [item for item in contracts if item["premium_before"] != item["premium_after"] or Decimal(item["difference"])]
    return {"way": "proof" if moved else "immediate", "reasons": [], "contracts": moved}


def _agreement(birth_date, contracts):
    """Prüfwert der gezeigten Beträge. Weichen sie beim Speichern ab, sieht der Kunde sie zuerst neu."""
    return hashlib.sha256(json.dumps([birth_date, contracts], sort_keys=True).encode()).hexdigest()


def _owner(db, customer_id):
    root = identity.canonical(db, customer_id)
    measures.require_open(db, root)
    return root


def _shown(birth_date, found):
    return {"way": found["way"], "birth_date": birth_date, "contracts": found["contracts"], "agreement": _agreement(birth_date, found["contracts"])}


def preview_own_birth_date(customer_id, birth_date, actor, path=None):
    """Zeigt, was die Berichtigung auslöst. Gespeichert wird nichts."""
    with closing(open_store(path)) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            return _shown(birth_date, _assess(db, _owner(db, customer_id), birth_date, actor))
        finally:
            db.rollback()


def _proof_conversation(db, members):
    return next((item for item in conversations.of_customer(db, members) if item["subject"] == PROOF_SUBJECT and item["state"] != "closed"), None)


def attach_birth_date_proof(customer_id, name, data, actor, path=None):
    """Nimmt den Nachweis als Datei in einem Anliegen an. Bleibt es ohne Berichtigung, kümmert sich eine Person darum."""
    attachments.read(name, data)  # Eine unbrauchbare Datei soll kein leeres Anliegen hinterlassen.
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        root = _owner(db, customer_id)
        found = _proof_conversation(db, identity.members(db, root))
        conversation_id = found["id"] if found else conversation_store.open_in(
            db, root, "general", PROOF_SUBJECT, "Mein gespeichertes Geburtsdatum ist falsch. Einen Nachweis lade ich hier hoch.", actor, clock.utc_now())
    return attach_to_conversation(conversation_id, name, data, actor, customer_id=customer_id, path=path)


def _require_proof(db, members, evidence):
    try:
        item = attachments.find(db, evidence)
    except attachments.UnknownFile:
        item = None
    if item is None or item["customer_id"] not in members or item["sender"] != "customer" or not item["conversation_id"] \
            or conversations.find(db, item["conversation_id"])["subject"] != PROOF_SUBJECT:
        raise ValueError("Bitte laden Sie zuerst einen Nachweis hoch.")
    if item["state"] != "released":
        raise ValueError("Die Datei wird noch geprüft. Bitte versuchen Sie es später noch einmal." if item["state"] == "pending" else
                         f"Die Datei wurde nicht angenommen. {item['reason']}")
    return item


def _refer(db, root, content, actor, recorded):
    return conversation_store.open_in(db, root, "general", "Berichtigung des Geburtsdatums", content, actor, recorded)


def correct_own_birth_date(customer_id, birth_date, actor, evidence=None, agreement=None, path=None):
    """Berichtigt sofort, nach Nachweis und Zustimmung oder gibt an eine Person ab. Lehnt nie ab."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        root, recorded = _owner(db, customer_id), clock.utc_now()
        members, found = identity.members(db, root), _assess(db, root, birth_date, actor)
        inputs = {"previous": identity.version_at(db, root)["birth_date"], "birth_date": birth_date, "way": found["way"], "contracts": found["contracts"]}

        def decide(outcome, summary, **more):
            journal.record(db, PROCESS, RULES.version, "customer", root, outcome, summary, inputs | more, PROVISIONS, recorded, customer_id=root)

        day = date.fromisoformat(birth_date).strftime("%d.%m.%Y")
        if found["way"] == "person":
            conversation_id = _refer(db, root, f"Mein Geburtsdatum ist falsch gespeichert. Richtig ist der {day}. Bitte berichtigen Sie es.", actor, recorded)
            decide("referred", " ".join(REASONS[code] for code in found["reasons"]), reasons=found["reasons"], conversation_id=conversation_id)
            return {"outcome": "referred", "conversation_id": conversation_id, "contracts": []}
        proof = None
        if found["way"] == "proof":
            if agreement != _agreement(birth_date, found["contracts"]):
                raise ValueError("Die Beträge haben sich geändert oder Ihre Zustimmung fehlt. Bitte prüfen Sie sie noch einmal.")
            proof = _require_proof(db, members, evidence)
        version_id = identity.correct_birth_date(db, root, birth_date, REASON, actor)
        if found["way"] == "data_only":
            conversation_id = _refer(db, root, f"Mein Geburtsdatum ist auf den {day} berichtigt. Bitte prüfen Sie, was das für meine Verträge bedeutet.", actor, recorded)
            decide("data_only", "Kundendaten berichtigt. Über den Vertrag entscheidet eine Person, weil er mit diesem Datum nicht möglich gewesen wäre.", conversation_id=conversation_id)
            return {"outcome": "data_only", "conversation_id": conversation_id, "contracts": []}
        apply_birth_date(db, root, birth_date, REASON, version_id)
        if proof:
            _close(db, proof["conversation_id"], recorded)
        decide("corrected", "Geburtsdatum berichtigt" + (", Beitrag nach Nachweis und Zustimmung angepasst." if proof else ", ohne Folge für den Beitrag."),
               evidence=proof and proof["id"])
        return {"outcome": "corrected", "conversation_id": None, "contracts": found["contracts"]}


def _close(db, conversation_id, recorded):
    """Schließt das Anliegen zum Nachweis, sofern der Kunde darin nichts weiter geschrieben hat."""
    if sum(entry["sender"] == "customer" for entry in conversations.entries(db, conversation_id, ("message",))) == 1:
        conversations.add(db, conversation_id, "closure", "insurer", journal.ACTOR, recorded, content="Das Geburtsdatum ist nach Regel berichtigt.")
