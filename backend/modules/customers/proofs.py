"""Nachweise zu einem Antrag: Wer ist die Person, und gilt ein neuer Beginn? Regeln, Codes und Einträge."""
import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import date, timedelta

from . import identity
from .privacy import measures
from .service import FIELDS, birth_dates_conflict, identity_parts
from ...database.clock import business_day


@dataclass(frozen=True)
class ConclusionRules:
    version: str
    proof_days: int  # So lange wartet ein Antrag auf den Kunden
    attempts: int  # Fehlversuche, nach denen ein Code nicht mehr gilt
    open_codes: int  # So viele offene Codes erhält ein Bestandskunde höchstens, damit Anträge Dritter keine Post auslösen

    def __post_init__(self):
        if min(self.proof_days, self.attempts, self.open_codes) < 1:
            raise ValueError("Frist, Fehlversuche und offene Codes müssen mindestens 1 sein.")

    def deadline(self, today):
        return str(date.fromisoformat(today) + timedelta(days=self.proof_days))


RULES = ConclusionRules("application-conclusion-demo-v1", proof_days=14, attempts=5, open_codes=3)
_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # ohne leicht verwechselbare Zeichen
_LENGTH = 12


def new_code():
    code = "".join(secrets.choice(_ALPHABET) for _ in range(_LENGTH))
    return "-".join(code[start:start + 4] for start in range(0, _LENGTH, 4))


def _hash(code, salt):
    code = "".join(sign for sign in code.upper() if sign.isalnum())
    return hashlib.scrypt(code.encode(), salt=salt, n=2 ** 14, r=8, p=1).hex()


def _insert(db, table, values, recorded):
    values = {**values, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
                      tuple(values.values())).lastrowid


def record_intake(db, application_id, channel, existing_customer, recorded):
    _insert(db, "application_intakes", {"application_id": application_id, "channel": channel,
                                        "existing_customer": int(existing_customer), "ruleset": RULES.version}, recorded)


def intake(db, application_id):
    return db.execute("SELECT * FROM application_intakes WHERE application_id = ?", (application_id,)).fetchone()


def open_inquiry(db, application_id):
    return db.execute("""
        SELECT * FROM application_inquiries i WHERE application_id = ?
          AND NOT EXISTS (SELECT 1 FROM application_inquiry_results r WHERE r.inquiry_id = i.id)
    """, (application_id,)).fetchone()


def was_confirmed(db, application_id):
    return bool(db.execute("""
        SELECT 1 FROM application_inquiries i JOIN application_inquiry_results r ON r.inquiry_id = i.id
        WHERE i.application_id = ? AND r.outcome = 'proven'
    """, (application_id,)).fetchone())


def ask(db, application_id, kind, customer_id, code, today, recorded):
    """Ohne ``code`` ist nur der Nachweis im Portal möglich."""
    salt = secrets.token_bytes(16)
    return _insert(db, "application_inquiries", {
        "application_id": application_id, "kind": kind, "customer_id": customer_id, "salt": salt.hex() if code else None,
        "code_hash": _hash(code, salt) if code else None, "deadline": RULES.deadline(today), "ruleset": RULES.version}, recorded)


def may_send(db, customer_id):
    return db.execute("""
        SELECT COUNT(*) FROM application_inquiries i WHERE customer_id = ? AND kind = 'identity'
          AND NOT EXISTS (SELECT 1 FROM application_inquiry_results r WHERE r.inquiry_id = i.id)
    """, (customer_id,)).fetchone()[0] < RULES.open_codes


def close(db, inquiry, outcome, method, recorded):
    _insert(db, "application_inquiry_results", {"inquiry_id": inquiry["id"], "outcome": outcome, "method": method}, recorded)


def check_code(db, inquiry, code, recorded):
    """Prüft den Code und hält einen Fehlversuch fest."""
    failed = db.execute("SELECT COUNT(*) FROM application_inquiry_attempts WHERE inquiry_id = ?", (inquiry["id"],)).fetchone()[0]
    if inquiry["code_hash"] is None or failed >= RULES.attempts:
        return False
    if hmac.compare_digest(_hash(code, bytes.fromhex(inquiry["salt"])), inquiry["code_hash"]):
        return True
    _insert(db, "application_inquiry_attempts", {"inquiry_id": inquiry["id"]}, recorded)
    return False


def fits(db, submitted, customer_id):
    """Kann der Bestandskunde die Person aus dem Antrag sein? Gemeinsame Anschrift oder gleicher Name allein genügen nicht."""
    current = identity.version_at(db, customer_id)
    if current is None or measures.portal_locked(db, customer_id):
        return False
    known = identity.known_birth_dates(db, customer_id)
    if any(birth_dates_conflict(day, submitted["birth_date"]) for day in known):
        return False
    if identity.candidates(db, submitted).get(customer_id) in ("exact", "historical"):
        return True
    wanted, stored = (dict(zip(FIELDS, identity_parts(values))) for values in (submitted, current))
    same = lambda *names: all(wanted[name] == stored[name] for name in names)
    born = bool(submitted["birth_date"]) and submitted["birth_date"] in known
    return (same("first_name") and (same("last_name") or born)
            and (born or same("email") or same("street", "house_number", "postal_code", "city")))


def fitting_candidates(db, application_id, submitted):
    rows = db.execute("SELECT customer_id FROM identity_candidates WHERE application_id = ?", (application_id,)).fetchall()
    return sorted({root for row in rows if fits(db, submitted, root := identity.canonical(db, row["customer_id"]))})
