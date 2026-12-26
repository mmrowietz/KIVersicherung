"""Stand der E-Mail-Adresse: unbestätigt, bestätigt oder unzustellbar.

Bestätigung und Rückmeldung gelten für die Adresse, an die die E-Mail ging. Eine geänderte Adresse beginnt deshalb wieder unbestätigt.
"""
import json
from dataclasses import dataclass
from datetime import datetime, timedelta

from . import identity
from ...auth import one_time_codes
from ...database.clock import business_day


@dataclass(frozen=True)
class AddressRules:
    version: str
    valid_hours: int
    wrong_entries: int   # Danach ist der Code verbraucht
    codes_per_day: int

    def __post_init__(self):
        if not self.version or min(self.valid_hours, self.wrong_entries, self.codes_per_day) < 1:
            raise ValueError("Regelversion und positive Grenzen werden benötigt.")


RULES = AddressRules("mail-address-demo-v1", valid_hours=24, wrong_entries=5, codes_per_day=5)
STATES = {"unconfirmed": "Nicht bestätigt", "confirmed": "Bestätigt", "undeliverable": "Unzustellbar"}
_MEMBERS = "customer_id IN (SELECT value FROM json_each(?))"


def _ids(members):
    return json.dumps(list(members))


def _insert(db, table, recorded, values):
    values = {**values, "ruleset": RULES.version} if table != "mail_code_entries" else values
    values |= {"recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


def state(db, customer_id, day=None):
    """Die letzte Bestätigung oder Rückmeldung zur Adresse, die an diesem Tag gilt."""
    root = identity.canonical(db, customer_id)
    current = identity.version_row(db, root, day)
    if current is None:
        return "unconfirmed"
    row = db.execute(f"""
        SELECT x.state FROM (
            SELECT c.customer_id, c.version_id, 'confirmed' AS state, e.recorded_at FROM mail_code_entries e JOIN mail_codes c ON c.id = e.code_id WHERE e.outcome = 'confirmed'
            UNION ALL SELECT c.customer_id, c.version_id, 'undeliverable', r.recorded_at FROM mail_returns r JOIN mail_codes c ON c.id = r.code_id
            UNION ALL SELECT n.customer_id, n.version_id, 'undeliverable', r.recorded_at FROM mail_returns r JOIN mail_notices n ON n.id = r.notice_id
        ) x JOIN customer_versions v ON v.id = x.version_id WHERE x.{_MEMBERS} AND v.email = ? ORDER BY x.recorded_at DESC LIMIT 1
    """, (_ids(identity.members(db, root)), current["email"])).fetchone()
    return row[0] if row else "unconfirmed"


def may_request(db, members, today):
    return db.execute(f"SELECT COUNT(*) FROM mail_codes WHERE {_MEMBERS} AND effective_at = ?", (_ids(members), today)).fetchone()[0] < RULES.codes_per_day


def record_code(db, code_id, customer_id, version_id, code, outcome, template, actor, recorded):
    salt = one_time_codes.new_salt()
    expires = (datetime.fromisoformat(recorded) + timedelta(hours=RULES.valid_hours)).isoformat(timespec="microseconds")
    _insert(db, "mail_codes", recorded, {
        "id": code_id, "customer_id": customer_id, "version_id": version_id, "salt": salt.hex(), "code_hash": one_time_codes.digest(code, salt),
        "outcome": outcome, "template": template, "expires_at": expires, "recorded_by": actor})


def open_code(db, customer_id, now):
    """Nur der neueste Code gilt, und nur für die heutige Adresse."""
    root = identity.canonical(db, customer_id)
    current = identity.version_row(db, root, business_day(now))
    row = db.execute(f"""
        SELECT c.*, v.email, (SELECT COUNT(*) FROM mail_code_entries WHERE code_id = c.id AND outcome = 'wrong') AS wrong,
               EXISTS (SELECT 1 FROM mail_code_entries WHERE code_id = c.id AND outcome = 'confirmed') OR EXISTS (SELECT 1 FROM mail_returns WHERE code_id = c.id) AS used
        FROM mail_codes c JOIN customer_versions v ON v.id = c.version_id WHERE c.{_MEMBERS} ORDER BY c.recorded_at DESC LIMIT 1
    """, (_ids(identity.members(db, root)),)).fetchone()
    if row is None or current is None or row["outcome"] != "sent" or row["used"] or row["wrong"] >= RULES.wrong_entries or row["expires_at"] <= now or row["email"] != current["email"]:
        return None
    return row


def enter(db, code_row, code, actor, recorded):
    """Hält den Versuch fest. Liefert, ob die Adresse jetzt bestätigt ist."""
    right = one_time_codes.matches(code, bytes.fromhex(code_row["salt"]), code_row["code_hash"])
    _insert(db, "mail_code_entries", recorded, {"code_id": code_row["id"], "outcome": "confirmed" if right else "wrong", "recorded_by": actor})
    return right


def record_return(db, mail_id, actor, recorded):
    """Hält eine zurückgekommene E-Mail einmal fest. Liefert ``False``, wenn das schon geschehen ist."""
    found = db.execute("SELECT 'notice_id' AS kind, outcome FROM mail_notices WHERE id = ? UNION ALL SELECT 'code_id', outcome FROM mail_codes WHERE id = ?", (mail_id, mail_id)).fetchone()
    if found is None or found["outcome"] != "sent":
        raise ValueError("Zu dieser Kennung ist keine übergebene E-Mail gespeichert.")
    if db.execute(f"SELECT 1 FROM mail_returns WHERE {found['kind']} = ?", (mail_id,)).fetchone():
        return False
    _insert(db, "mail_returns", recorded, {found["kind"]: mail_id, "recorded_by": actor})
    return True


def code_ids(db, members):
    return [row[0] for row in db.execute(f"SELECT id FROM mail_codes WHERE {_MEMBERS}", (_ids(members),))]


def valid_codes(db, ids, now):
    return {row[0] for row in db.execute("SELECT id FROM mail_codes WHERE expires_at > ? AND id IN (SELECT value FROM json_each(?))", (now, json.dumps(ids)))}
