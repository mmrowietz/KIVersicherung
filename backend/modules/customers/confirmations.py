"""Zweiter Faktor im Kundenportal: Regeln, Codes und Bestätigungen.

Eine Bestätigung gilt für die Sitzung, in der der Code eingegeben wurde. Der Code geht per E-Mail oder per Brief hinaus. Ein Brief ist kein
zweiter Faktor, solange auch das Passwort aus einem Brief stammt, siehe ``letter_from``.
"""
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import uuid4

from ...auth import one_time_codes
from ...database.clock import business_day


@dataclass(frozen=True)
class ConfirmationRules:
    version: str
    mail_minutes: int       # So lange gilt ein Code aus der E-Mail
    letter_days: int        # So lange gilt ein Code aus dem Brief
    wrong_entries: int      # Danach ist der Code verbraucht
    mails_per_day: int
    letters: int            # Briefe je Kunde im Zeitraum
    letter_period: int      # Tage
    confirmed_minutes: int  # So lange gilt die Bestätigung
    independent_days: int   # So lange nach einem Passwort aus einem Brief bestätigt kein Brief

    def __post_init__(self):
        numbers = (self.mail_minutes, self.letter_days, self.wrong_entries, self.mails_per_day, self.letters, self.letter_period,
                   self.confirmed_minutes, self.independent_days)
        if not self.version or min(numbers) < 1:
            raise ValueError("Regelversion und positive Grenzen werden benötigt.")

    def letter_from(self, password_letter_day):
        """Erster Tag, an dem ein Brief wieder ein eigener Faktor ist. ``None``, wenn das Passwort nicht aus einem Brief stammt."""
        return password_letter_day and str(date.fromisoformat(password_letter_day) + timedelta(days=self.independent_days))


RULES = ConfirmationRules("portal-confirmation-demo-v1", mail_minutes=10, letter_days=14, wrong_entries=5, mails_per_day=5, letters=3,
                          letter_period=30, confirmed_minutes=15, independent_days=30)
_MEMBERS = "customer_id IN (SELECT value FROM json_each(?))"


def new_id():
    return str(uuid4())


def masked(email):
    """Erkennbar für den Kunden, nutzlos für jeden, der sie noch nicht kennt."""
    name, _, domain = email.partition("@")
    return f"{name[:1]}…@{domain}"


def _later(recorded, **span):
    return (datetime.fromisoformat(recorded) + timedelta(**span)).isoformat(timespec="microseconds")


def _insert(db, table, recorded, values):
    values = {**values, "ruleset": RULES.version, "recorded_at": recorded, "effective_at": business_day(recorded)}
    db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))


def may_send(db, members, channel, today):
    """Grenze je Kunde. Auch gescheiterte Versuche zählen."""
    since = today if channel == "mail" else str(date.fromisoformat(today) - timedelta(days=RULES.letter_period - 1))
    sent = db.execute(f"SELECT COUNT(*) FROM portal_confirmation_codes WHERE {_MEMBERS} AND channel = ? AND effective_at >= ?",
                      (json.dumps(list(members)), channel, since)).fetchone()[0]
    return sent < (RULES.mails_per_day if channel == "mail" else RULES.letters)


def expires_at(channel, recorded):
    return _later(recorded, **({"minutes": RULES.mail_minutes} if channel == "mail" else {"days": RULES.letter_days}))


def record_code(db, code_id, customer_id, version_id, channel, session_ref, code, outcome, actor, recorded):
    """``session_ref`` bindet einen Code aus der E-Mail an die Sitzung, die ihn angefordert hat. Ein Brief überdauert sie."""
    salt = one_time_codes.new_salt()
    _insert(db, "portal_confirmation_codes", recorded, {
        "id": code_id, "customer_id": customer_id, "version_id": version_id, "channel": channel, "session_ref": session_ref if channel == "mail" else None,
        "salt": salt.hex(), "code_hash": one_time_codes.digest(code, salt), "outcome": outcome, "expires_at": expires_at(channel, recorded), "recorded_by": actor})


def open_codes(db, members, session_ref, now):
    """Je Weg gilt nur der neueste Code, der aus der E-Mail nur in seiner Sitzung."""
    found = {}
    for channel in ("mail", "letter"):
        row = db.execute(f"""
            SELECT c.*, (SELECT COUNT(*) FROM portal_confirmation_entries WHERE code_id = c.id AND outcome = 'wrong') AS wrong,
                   EXISTS (SELECT 1 FROM portal_confirmation_entries WHERE code_id = c.id AND outcome = 'confirmed') AS used
            FROM portal_confirmation_codes c WHERE c.{_MEMBERS} AND c.channel = ? ORDER BY c.recorded_at DESC LIMIT 1
        """, (json.dumps(list(members)), channel)).fetchone()
        if row and row["outcome"] == "sent" and not row["used"] and row["wrong"] < RULES.wrong_entries and row["expires_at"] > now \
                and (channel == "letter" or row["session_ref"] == session_ref):
            found[channel] = row
    return found


def enter(db, codes, code, session_ref, actor, recorded):
    """Hält die Eingabe fest. Liefert den passenden Code oder ``None``. Ein Fehlversuch zählt für jeden Code, der gemeint sein kann."""
    right = next((row for row in codes if one_time_codes.matches(code, bytes.fromhex(row["salt"]), row["code_hash"])), None)
    for row in [right] if right else codes:
        _insert(db, "portal_confirmation_entries", recorded, {
            "code_id": row["id"], "outcome": "confirmed" if right else "wrong", "session_ref": session_ref,
            "confirmed_until": _later(recorded, minutes=RULES.confirmed_minutes) if right else None, "recorded_by": actor})
    return right


def confirmed_until(db, members, session_ref, now):
    """Ende der Bestätigung dieser Sitzung oder ``None``. Ohne Sitzung gibt es keine Bestätigung."""
    if not session_ref:
        return None
    return db.execute(f"""
        SELECT MAX(e.confirmed_until) FROM portal_confirmation_entries e JOIN portal_confirmation_codes c ON c.id = e.code_id
        WHERE e.outcome = 'confirmed' AND e.session_ref = ? AND e.confirmed_until > ? AND c.{_MEMBERS}
    """, (session_ref, now, json.dumps(list(members)))).fetchone()[0]


def record_notice(db, notice_id, customer_id, version_id, occasion, outcome, template, recorded):
    _insert(db, "security_notices", recorded, {"id": notice_id, "customer_id": customer_id, "version_id": version_id, "occasion": occasion,
                                               "outcome": outcome, "template": template})


def file_ids(db, members):
    """Kennungen aller E-Mails und Briefe dieser Kunden in den lokalen Ablagen."""
    return [row[0] for table in ("portal_confirmation_codes", "security_notices")
            for row in db.execute(f"SELECT id FROM {table} WHERE {_MEMBERS}", (json.dumps(list(members)),))]


def kept_mails(db, ids, now, since):
    """E-Mails, die noch in der Ablage bleiben: gültige Codes und Sicherheitshinweise ab ``since``."""
    wanted = json.dumps(ids)
    return {row[0] for row in db.execute("""
        SELECT id FROM portal_confirmation_codes WHERE expires_at > ? AND id IN (SELECT value FROM json_each(?))
        UNION ALL SELECT id FROM security_notices WHERE effective_at >= ? AND id IN (SELECT value FROM json_each(?))
    """, (now, wanted, since, wanted))}


def finished_letters(db, now):
    """Briefe, deren Code nicht mehr gilt. Ihr Inhalt verlässt die Postablage."""
    return [row[0] for row in db.execute("""
        SELECT c.id FROM portal_confirmation_codes c WHERE c.channel = 'letter' AND (c.expires_at <= ?
            OR EXISTS (SELECT 1 FROM portal_confirmation_entries e WHERE e.code_id = c.id AND e.outcome = 'confirmed')
            OR EXISTS (SELECT 1 FROM portal_confirmation_codes n WHERE n.customer_id = c.customer_id AND n.channel = 'letter' AND n.recorded_at > c.recorded_at))
    """, (now,))]
