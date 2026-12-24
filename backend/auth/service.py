"""Konten, Passwortprüfung und Sitzungen. Passwörter und Sitzungstoken werden nur als Hash gespeichert."""
import hashlib
import hmac
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from ..database.paths import auth_path

ROLES = ("customer", "internal", "technical")
SESSION_LIFETIME = timedelta(hours=8)
LOCK_WINDOW = timedelta(minutes=15)
MAX_FAILURES = 5
MIN_PASSWORD = 12


def _now():
    return datetime.now(timezone.utc)


def _stamp(value):
    return value.isoformat(timespec="microseconds")


def _open():
    path = auth_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY, salt BLOB NOT NULL, password_hash BLOB NOT NULL,
            roles TEXT NOT NULL, customer_id TEXT, created_at TEXT NOT NULL, disabled_at TEXT
        );
        CREATE TABLE IF NOT EXISTS sessions (
            token_hash TEXT PRIMARY KEY, username TEXT NOT NULL REFERENCES users(username),
            created_at TEXT NOT NULL, expires_at TEXT NOT NULL, revoked_at TEXT
        );
        CREATE TABLE IF NOT EXISTS login_attempts (
            username TEXT NOT NULL, attempted_at TEXT NOT NULL, succeeded INTEGER NOT NULL
        );
    """)
    return db


def _hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)


def create_user(username, password, roles, customer_id=None):
    if not isinstance(username, str) or not 3 <= len(username) <= 80 or username != username.strip():
        raise ValueError("Der Benutzername benötigt 3 bis 80 Zeichen ohne Randleerzeichen.")
    if not isinstance(password, str) or not MIN_PASSWORD <= len(password) <= 200:
        raise ValueError(f"Das Passwort benötigt mindestens {MIN_PASSWORD} Zeichen.")
    roles = sorted(set(roles))
    if not roles or set(roles) - set(ROLES):
        raise ValueError("Unbekannte Rolle.")
    if ("customer" in roles) != bool(customer_id):
        raise ValueError("Ein Kundenkonto benötigt genau dann eine Kunden-ID, wenn es die Rolle customer hat.")
    salt = secrets.token_bytes(16)
    with closing(_open()) as db, db:
        try:
            db.execute("INSERT INTO users (username, salt, password_hash, roles, customer_id, created_at) "
                       "VALUES (?, ?, ?, ?, ?, ?)",
                       (username, salt, _hash(password, salt), ",".join(roles), customer_id, _stamp(_now())))
        except sqlite3.IntegrityError:
            raise ValueError("Der Benutzername ist bereits vergeben.") from None


def disable_user(username):
    with closing(_open()) as db, db:
        if not db.execute("UPDATE users SET disabled_at = ? WHERE username = ?",
                          (_stamp(_now()), username)).rowcount:
            raise ValueError("Konto nicht gefunden.")
        db.execute("UPDATE sessions SET revoked_at = ? WHERE username = ? AND revoked_at IS NULL",
                   (_stamp(_now()), username))


def list_users():
    with closing(_open()) as db:
        return [dict(row) for row in db.execute(
            "SELECT username, roles, customer_id, created_at, disabled_at FROM users ORDER BY username")]


def login(username, password):
    """Liefert ein neues Sitzungstoken. Fehlversuche sperren den Namen vorübergehend."""
    if not isinstance(username, str) or not isinstance(password, str) or len(username) > 80 or len(password) > 200:
        raise ValueError("Benutzername und Passwort werden benötigt.")
    now = _now()
    with closing(_open()) as db, db:
        failures = db.execute("SELECT COUNT(*) FROM login_attempts WHERE username = ? AND succeeded = 0 "
                              "AND attempted_at > ?", (username, _stamp(now - LOCK_WINDOW))).fetchone()[0]
        if failures >= MAX_FAILURES:
            raise PermissionError("Zu viele Fehlversuche. Bitte später erneut versuchen.")
        user = db.execute("SELECT * FROM users WHERE username = ? AND disabled_at IS NULL", (username,)).fetchone()
        # Auch ohne Konto wird gehasht, damit die Antwortzeit keine Namen verrät.
        digest = _hash(password, user["salt"] if user else b"0" * 16)
        valid = bool(user) and hmac.compare_digest(digest, user["password_hash"])
        db.execute("INSERT INTO login_attempts VALUES (?, ?, ?)", (username, _stamp(now), int(valid)))
        if valid:
            token = secrets.token_urlsafe(32)
            db.execute("INSERT INTO sessions (token_hash, username, created_at, expires_at) VALUES (?, ?, ?, ?)",
                       (_token_hash(token), username, _stamp(now), _stamp(now + SESSION_LIFETIME)))
    if not valid:
        raise PermissionError("Benutzername oder Passwort ist falsch.")
    return token


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def session_user(token):
    if not token or not auth_path().is_file():
        return None
    with closing(_open()) as db:
        row = db.execute("""
            SELECT u.username, u.roles, u.customer_id FROM sessions s JOIN users u ON u.username = s.username
            WHERE s.token_hash = ? AND s.revoked_at IS NULL AND s.expires_at > ? AND u.disabled_at IS NULL
        """, (_token_hash(token), _stamp(_now()))).fetchone()
    if not row:
        return None
    return {"username": row["username"], "roles": row["roles"].split(","), "customer_id": row["customer_id"]}


def logout(token):
    if token and auth_path().is_file():
        with closing(_open()) as db, db:
            db.execute("UPDATE sessions SET revoked_at = ? WHERE token_hash = ?", (_stamp(_now()), _token_hash(token)))
