"""Codes, mit denen ein Kunde sein Konto einrichtet oder sein Passwort neu setzt.

Sie liegen bei den Konten, damit Einlösung und Konto in einer Transaktion entstehen. Wann ein Code versendet wird, entscheidet
``database/access_store.py``. Zeiten gibt der Aufrufer vor.
"""
from contextlib import closing

from . import one_time_codes
from . import service as accounts
from ..database.paths import auth_path

OPEN = "ended_at IS NULL"
ACTOR = accounts.LETTER_ACTOR


def _marks(values):
    return ", ".join("?" for _ in values)


def _users(db, customer_ids):
    return db.execute(f"SELECT * FROM users WHERE customer_id IN ({_marks(customer_ids)}) ORDER BY username", tuple(customer_ids)).fetchall()


def _usable(users):
    """Nur aktive reine Kundenkonten. Ein Brief an den Kunden darf keine weiteren Rechte öffnen und keine Sperre aufheben."""
    return [user["username"] for user in users if user["roles"] == "customer" and not user["disabled_at"]]


def account_state(customer_ids):
    """``none`` ohne Konto, ``own`` mit nutzbarem Kundenkonto, ``closed`` wenn es nur gesperrte Konten oder solche mit weiteren Rollen gibt."""
    if not auth_path().is_file():
        return "none"
    with closing(accounts._open()) as db:
        users = _users(db, customer_ids)
    return "none" if not users else "own" if _usable(users) else "closed"


def _end(db, order_id, outcome, recorded):
    db.execute(f"UPDATE portal_codes SET ended_at = ?, outcome = ? WHERE order_id = ? AND {OPEN}", (recorded, outcome, order_id))


def issue(order_id, customer_id, customer_ids, policy_id, code, expires_on, recorded):
    """Speichert den Hashwert. Frühere offene Codes des Kunden gelten nicht mehr, ihre Kennungen werden genannt."""
    salt = one_time_codes.new_salt()
    with accounts._write() as db:
        replaced = [row[0] for row in db.execute(
            f"SELECT order_id FROM portal_codes WHERE customer_id IN ({_marks(customer_ids)}) AND order_id <> ? AND {OPEN}",
            (*customer_ids, order_id))]
        for other in replaced:
            _end(db, other, "replaced", recorded)
        # Ein wiederholter Versand nach einem Abbruch ersetzt den nie zugestellten Code desselben Auftrags.
        db.execute("""
            INSERT OR REPLACE INTO portal_codes (order_id, customer_id, policy_id, salt, code_hash, created_at, expires_on) VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (order_id, customer_id, policy_id, salt.hex(), one_time_codes.digest(code, salt), recorded, expires_on))
    return replaced


def created_since(policy_id, since):
    """Gibt es zu diesem Vertrag schon einen offenen Code ab diesem Zeitpunkt?"""
    if not auth_path().is_file():
        return False
    with closing(accounts._open()) as db:
        return bool(db.execute(f"SELECT 1 FROM portal_codes WHERE policy_id = ? AND created_at >= ? AND {OPEN}", (policy_id, since)).fetchone())


def _verified(db, policy_id, customer_ids, code, today, recorded, attempts):
    """Der offene Code des Vertrags, sofern die Eingabe stimmt, und die Kennung eines dadurch gesperrten Codes."""
    row = db.execute(f"SELECT * FROM portal_codes WHERE policy_id = ? AND expires_on >= ? AND {OPEN} ORDER BY created_at DESC LIMIT 1",
                     (policy_id, today)).fetchone()
    if row is None:
        one_time_codes.digest(code, b"0" * 16)  # Die Antwortzeit soll nicht verraten, ob es einen Code gibt.
        return None, None
    if one_time_codes.matches(code, bytes.fromhex(row["salt"]), row["code_hash"]):
        return (row if row["customer_id"] in customer_ids else None), None
    db.execute("INSERT INTO portal_code_attempts (order_id, attempted_at) VALUES (?, ?)", (row["order_id"], recorded))
    if db.execute("SELECT COUNT(*) FROM portal_code_attempts WHERE order_id = ?", (row["order_id"],)).fetchone()[0] < attempts:
        return None, None
    _end(db, row["order_id"], "locked", recorded)
    return None, row["order_id"]


def activate(policy_id, customer_id, customer_ids, code, username, password, *, today, recorded, attempts):
    """Löst den Code ein: neues Konto oder neues Passwort. Ohne Passwort wird nur gezeigt, was zu wählen ist.

    Liefert Ergebnis und Kennung des dadurch beendeten Codes. Ein ungeeignetes Passwort verbraucht den Code nicht.
    """
    with accounts._write() as db:
        row, locked = _verified(db, policy_id, customer_ids, code, today, recorded, attempts)
        if row is None:
            return None, locked
        users = _users(db, customer_ids)
        names = _usable(users)
        if users and not names:
            return None, None
        kind = "existing" if names else "new"
        if password is None:
            return {"status": "choose", "account": kind, "usernames": names}, None
        if names:
            if username not in names:
                raise ValueError("Bitte wählen Sie Ihr vorhandenes Konto aus.")
            accounts._check_password(password)
            accounts._store_password(db, username, password, False)
            accounts._log(db, username, "password_reset", ACTOR)
        else:
            accounts._insert_user(db, username, password, ["customer"], customer_id, ACTOR)
        _end(db, row["order_id"], "redeemed", recorded)
        return {"status": "active", "account": kind, "username": username}, row["order_id"]


def redeem(policy_id, customer_ids, code, *, today, recorded, attempts):
    """Löst den Code ohne Konto ein. Liefert seine Kennung und die eines gesperrten Codes."""
    with accounts._write() as db:
        row, locked = _verified(db, policy_id, customer_ids, code, today, recorded, attempts)
        if row is None:
            return None, locked
        _end(db, row["order_id"], "redeemed", recorded)
        return row["order_id"], None


def reopen(order_id):
    """Nimmt eine Einlösung zurück, deren Folge nicht möglich war."""
    with accounts._write() as db:
        db.execute("UPDATE portal_codes SET ended_at = NULL, outcome = NULL WHERE order_id = ? AND outcome = 'redeemed'", (order_id,))


def expire(today, recorded):
    if not auth_path().is_file():
        return []
    with accounts._write() as db:
        over = [row[0] for row in db.execute(f"SELECT order_id FROM portal_codes WHERE expires_on < ? AND {OPEN}", (today,))]
        for order_id in over:
            _end(db, order_id, "expired", recorded)
    return over


def states(order_ids):
    """Stand je Auftrag, ohne Salz und Hashwert."""
    if not order_ids or not auth_path().is_file():
        return {}
    with closing(accounts._open()) as db:
        return {row["order_id"]: {"state": row["outcome"] or "open", "expires_on": row["expires_on"]} for row in db.execute(
            f"SELECT order_id, outcome, expires_on FROM portal_codes WHERE order_id IN ({_marks(order_ids)})", tuple(order_ids))}


def orders_of(customer_ids):
    if not customer_ids or not auth_path().is_file():
        return []
    with closing(accounts._open()) as db:
        return [row[0] for row in db.execute(f"SELECT order_id FROM portal_codes WHERE customer_id IN ({_marks(customer_ids)})", tuple(customer_ids))]
