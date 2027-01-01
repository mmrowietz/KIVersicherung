"""Konten, Passwortprüfung, zweiter Faktor und Sitzungen. Passwörter und Sitzungstoken werden nur als Hash gespeichert.

Mitarbeitende brauchen neben dem Passwort einen Code aus einer Authenticator-App, siehe docs/kunden/zugriff-und-konten.md. Bis dahin
öffnet ihre Sitzung keinen Bereich.
"""
import hashlib
import hmac
import secrets
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone

from . import totp
from ..database import clock
from ..database.paths import auth_path

# ``legal`` und ``management`` öffnen keinen eigenen Bereich, sondern erlauben in der internen Steuerung weitere Entscheidungen: die Freigabe
# rechtlicher Einordnungen und Beschlüsse der Geschäftsleitung. ``audit`` ist die Revision: Sie liest in diesen Bereichen alles und ändert nichts.
ROLES = ("admin", "audit", "customer", "internal", "legal", "management", "technical")
WITH_INTERNAL = ("legal", "management")
AUDIT = "audit"
AUDIT_AREAS = ("internal", "technical", "admin")
# Besondere Rechte gelten befristet und werden einzeln freigegeben, siehe docs/betrieb/besondere-rechte.md (Regel besondere-rechte-v1).
SPECIAL = ("admin", "audit", "legal", "management", "technical")
RIGHT_DAYS = 365
SESSION_LIFETIME = timedelta(hours=8)
PENDING_LIFETIME = timedelta(minutes=15)  # So lange bleibt Zeit für den zweiten Faktor
LOCK_WINDOW = timedelta(minutes=15)
MAX_FAILURES = 5
MIN_PASSWORD = 12
LETTER_ACTOR = "portal-code"  # Einträge, die ein Code aus einem Brief ausgelöst hat


def _now():
    return datetime.now(timezone.utc)


def _stamp(value):
    return value.isoformat(timespec="microseconds")


def _open():
    path = auth_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=0o600)
    if path.stat().st_mode & 0o077:
        path.chmod(0o600)  # Die Datei enthält Hashwerte und Geheimnisse des zweiten Faktors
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
        CREATE TABLE IF NOT EXISTS account_events (
            id INTEGER PRIMARY KEY, username TEXT NOT NULL, action TEXT NOT NULL, roles TEXT NOT NULL,
            customer_id TEXT, actor TEXT NOT NULL, recorded_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS portal_codes (
            order_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL, policy_id TEXT NOT NULL, salt TEXT NOT NULL, code_hash TEXT NOT NULL,
            created_at TEXT NOT NULL, expires_on TEXT NOT NULL, ended_at TEXT,
            outcome TEXT CHECK (outcome IN ('redeemed', 'replaced', 'locked', 'expired')), CHECK ((ended_at IS NULL) = (outcome IS NULL))
        );
        CREATE INDEX IF NOT EXISTS portal_codes_policy ON portal_codes(policy_id);
        CREATE INDEX IF NOT EXISTS portal_codes_customer ON portal_codes(customer_id);
        CREATE TABLE IF NOT EXISTS portal_code_attempts (order_id TEXT NOT NULL, attempted_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS portal_code_attempts_order ON portal_code_attempts(order_id);
        CREATE TABLE IF NOT EXISTS personnel_records (
            id INTEGER PRIMARY KEY, staff_number TEXT NOT NULL, username TEXT NOT NULL, starts_on TEXT NOT NULL, left_on TEXT,
            imported_by TEXT NOT NULL, imported_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS personnel_records_person ON personnel_records(staff_number, id);
        CREATE TABLE IF NOT EXISTS second_factors (
            username TEXT PRIMARY KEY REFERENCES users(username), secret TEXT NOT NULL, last_step INTEGER NOT NULL,
            activated_at TEXT NOT NULL, reset_requested_by TEXT
        );
    """)
    columns = {row["name"] for row in db.execute("PRAGMA table_info(sessions)")}
    for column in ("confirmed_at", "setup_secret"):  # Zeitpunkt des zweiten Faktors und Geheimnis während der Einrichtung
        if column not in columns:
            db.execute(f"ALTER TABLE sessions ADD COLUMN {column} TEXT")
    if "must_change_password" not in {row["name"] for row in db.execute("PRAGMA table_info(users)")}:
        db.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")
    if not _has_grants(db):
        _create_grants(db)
    return db


def _has_grants(db):
    return db.execute("SELECT 1 FROM sqlite_master WHERE name = 'role_grants'").fetchone()


def _create_grants(db):
    """Legt den Verlauf der besonderen Rechte an. Bestehende Rechte gelten von da an für die volle Dauer."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        if _has_grants(db):
            return
        db.execute("CREATE TABLE role_grants (id INTEGER PRIMARY KEY, username TEXT NOT NULL, role TEXT NOT NULL, "
                   "action TEXT NOT NULL CHECK (action IN ('requested', 'granted', 'revoked')), actor TEXT NOT NULL, expires_on TEXT, recorded_at TEXT NOT NULL)")
        db.execute("CREATE INDEX role_grants_right ON role_grants(username, role, id)")
        for user in db.execute("SELECT username, roles FROM users").fetchall():
            for role in set(user["roles"].split(",")) & set(SPECIAL):
                _record(db, user["username"], role, "granted", "uebernahme")


def _record(db, username, role, action, actor):
    expires_on = str(date.fromisoformat(clock.today()) + timedelta(days=RIGHT_DAYS)) if action == "granted" else None
    db.execute("INSERT INTO role_grants (username, role, action, actor, expires_on, recorded_at) VALUES (?, ?, ?, ?, ?, ?)",
               (username, role, action, actor, expires_on, _stamp(_now())))


def _right(db, username, role):
    """Letzte Freigabe und offener Antrag. Ein Antrag auf Verlängerung lässt die laufende Freigabe gelten."""
    rows = db.execute("SELECT action, actor, expires_on FROM role_grants WHERE username = ? AND role = ? ORDER BY id DESC", (username, role)).fetchall()
    decided = next((row for row in rows if row["action"] != "requested"), None)
    return {"expires_on": decided["expires_on"] if decided else None,
            "requested_by": rows[0]["actor"] if rows and rows[0]["action"] == "requested" else None}


def _state(db, user, role):
    """``valid``, ``pending`` (nie freigegeben), ``expired`` oder ``overdue`` (abgelaufen, wirkt als letzter Admin weiter)."""
    expires_on = _right(db, user["username"], role)["expires_on"]
    if not expires_on:
        return "pending"
    if expires_on >= clock.today():
        return "valid"
    if role == "admin" and not any("admin" in row["roles"].split(",") and (_right(db, row["username"], "admin")["expires_on"] or "") >= clock.today()
                                   for row in db.execute("SELECT username, roles FROM users WHERE disabled_at IS NULL").fetchall()):
        return "overdue"
    return "expired"


def _effective(db, user):
    """Rollen, die heute wirken."""
    return [role for role in user["roles"].split(",") if role not in SPECIAL or _state(db, user, role) in ("valid", "overdue")]


def _has_second(db, actor, username):
    """Gibt es außer Antragsteller und Empfänger einen Admin, der freigeben kann?"""
    return any("admin" in _effective(db, row) for row in db.execute(
        "SELECT username, roles FROM users WHERE disabled_at IS NULL AND username NOT IN (?, ?)", (actor, username)).fetchall())


def _hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)


@contextmanager
def _write():
    """Eine Schreibtransaktion, damit Prüfung und Änderung eines Kontos zusammengehören."""
    with closing(_open()) as db, db:
        db.execute("PRAGMA secure_delete = ON")
        db.execute("BEGIN IMMEDIATE")
        yield db


def _check_password(password):
    if not isinstance(password, str) or not MIN_PASSWORD <= len(password) <= 200:
        raise ValueError(f"Das Passwort benötigt mindestens {MIN_PASSWORD} Zeichen.")


def _check_roles(roles, customer_id):
    if not isinstance(roles, (list, tuple, set)) or not all(isinstance(role, str) for role in roles):
        raise ValueError("Unbekannte Rolle.")
    roles = sorted(set(roles))
    if not roles or set(roles) - set(ROLES):
        raise ValueError("Unbekannte Rolle.")
    if ("customer" in roles) != bool(customer_id):
        raise ValueError("Ein Kundenkonto benötigt genau dann eine Kunden-ID, wenn es die Rolle customer hat.")
    if "internal" not in roles and (alone := [role for role in WITH_INTERNAL if role in roles]):
        raise ValueError(f"Die Rolle {alone[0]} setzt die Rolle internal voraus.")
    if AUDIT in roles and len(roles) > 1:
        raise ValueError("Die Rolle audit steht allein, weil die Revision unabhängig vom Tagesgeschäft ist (§ 30 Abs. 2 VAG).")
    return roles


def _find(db, username):
    user = db.execute("SELECT * FROM users WHERE username = ?",
                      (username if isinstance(username, str) else None,)).fetchone()
    if not user:
        raise ValueError("Konto nicht gefunden.")
    return user


def _keep_an_admin(db, user):
    """Wird vor dem Sperren oder Entziehen der Rolle aufgerufen. Ein nie freigegebenes Recht zählt nicht, ein abgelaufenes wirkt notfalls weiter."""
    if user["disabled_at"] or "admin" not in _effective(db, user):
        return
    others = db.execute("SELECT username, roles FROM users WHERE disabled_at IS NULL AND username <> ?", (user["username"],)).fetchall()
    if not any("admin" in row["roles"].split(",") and _right(db, row["username"], "admin")["expires_on"] for row in others):
        raise ValueError("Der letzte aktive Admin kann nicht gesperrt werden oder die Rolle verlieren.")


def _log(db, username, action, actor):
    user = _find(db, username)
    db.execute("INSERT INTO account_events (username, action, roles, customer_id, actor, recorded_at) "
               "VALUES (?, ?, ?, ?, ?, ?)",
               (username, action, user["roles"], user["customer_id"], actor, _stamp(_now())))


def _revoke_sessions(db, username):
    db.execute("UPDATE sessions SET revoked_at = ?, setup_secret = NULL WHERE username = ? AND revoked_at IS NULL",
               (_stamp(_now()), username))


def _store_password(db, username, password, must_change):
    salt = secrets.token_bytes(16)
    db.execute("UPDATE users SET salt = ?, password_hash = ?, must_change_password = ? WHERE username = ?",
               (salt, _hash(password, salt), int(must_change), username))
    _revoke_sessions(db, username)


def _insert_user(db, username, password, roles, customer_id, actor, must_change=False, second_person=False):
    """Prüft und speichert ein Konto in der Transaktion des Aufrufers."""
    if not isinstance(username, str) or not 3 <= len(username) <= 80 or username != username.strip():
        raise ValueError("Der Benutzername benötigt 3 bis 80 Zeichen ohne Randleerzeichen.")
    _check_password(password)
    roles = _check_roles(roles, customer_id)
    salt = secrets.token_bytes(16)
    try:
        db.execute("INSERT INTO users (username, salt, password_hash, roles, customer_id, created_at, "
                   "must_change_password) VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (username, salt, _hash(password, salt), ",".join(roles), customer_id, _stamp(_now()),
                    int(must_change)))
    except sqlite3.IntegrityError:
        raise ValueError("Der Benutzername ist bereits vergeben.") from None
    _add_rights(db, username, set(roles) & set(SPECIAL), actor, second_person)
    _log(db, username, "created", actor)


def _add_rights(db, username, roles, actor, second_person):
    """Neu vergebene besondere Rechte: sofort wirksam oder als Antrag, wenn eine zweite Person freigeben kann."""
    if roles:
        action = "requested" if second_person and _has_second(db, actor, username) else "granted"
        for role in sorted(roles):
            _record(db, username, role, action, actor)


def create_user(username, password, roles, customer_id=None, *, actor="cli", must_change=False, second_person=False):
    with _write() as db:
        _insert_user(db, username, password, roles, customer_id, actor, must_change, second_person)


def confirm_right(username, role, actor):
    """Beantragt die Vergabe oder Verlängerung eines besonderen Rechts oder gibt den Antrag einer anderen Person frei."""
    if role not in SPECIAL:
        raise ValueError("Unbekanntes besonderes Recht.")
    with _write() as db:
        user = _find(db, username)
        if role not in user["roles"].split(","):
            raise ValueError("Das Konto hat diese Rolle nicht.")
        requested_by = _right(db, username, role)["requested_by"]
        if not _has_second(db, actor, username):
            action = "granted"
        elif not requested_by:
            action = "requested"
        elif actor in (requested_by, username):
            raise ValueError("Der Antrag wartet auf die Freigabe durch eine andere Person.")
        else:
            action = "granted"
        _record(db, username, role, action, actor)
        _log(db, username, f"right_{action}:{role}", actor)
    return action


def set_roles(username, roles, customer_id=None, *, actor="cli", second_person=False):
    roles = _check_roles(roles, customer_id)
    with _write() as db:
        user = _find(db, username)
        if "admin" not in roles:
            _keep_an_admin(db, user)
        previous = set(user["roles"].split(","))
        for role in sorted((previous - set(roles)) & set(SPECIAL)):
            _record(db, username, role, "revoked", actor)
        _add_rights(db, username, (set(roles) - previous) & set(SPECIAL), actor, second_person)
        db.execute("UPDATE users SET roles = ?, customer_id = ? WHERE username = ?",
                   (",".join(roles), customer_id, username))
        _log(db, username, "roles_changed", actor)


def disable_user(username, *, actor="cli"):
    with _write() as db:
        user = _find(db, username)
        _keep_an_admin(db, user)
        db.execute("UPDATE users SET disabled_at = ? WHERE username = ?", (_stamp(_now()), username))
        _revoke_sessions(db, username)
        _log(db, username, "disabled", actor)


def enable_user(username, *, actor="cli"):
    with _write() as db:
        _find(db, username)
        db.execute("UPDATE users SET disabled_at = NULL WHERE username = ?", (username,))
        _log(db, username, "enabled", actor)


def reset_password(username, password, *, actor="cli", must_change=True):
    """Setzt ein Passwort neu, beendet alle Sitzungen und hebt eine Anmeldesperre auf."""
    _check_password(password)
    with _write() as db:
        _find(db, username)
        _store_password(db, username, password, must_change)
        _log(db, username, "password_reset", actor)


def change_password(username, current, new, token=None):
    """Eigenes Passwort ändern. Liefert das Token der neuen Sitzung, alle anderen enden.

    Ein eingerichteter zweiter Faktor muss in der Sitzung ``token`` bestätigt sein. Die neue Sitzung übernimmt die Bestätigung.
    """
    _check_password(new)
    with closing(_open()) as db:
        needed = _needed_factor(db, _find(db, username), _session(db, token))
    if needed == "code":
        raise PermissionError("Bitte zuerst den Code aus der Authenticator-App eingeben.")
    try:
        login(username, current)
    except PermissionError as error:
        raise ValueError(str(error)) from None
    if current == new:
        raise ValueError("Das neue Passwort muss sich vom bisherigen unterscheiden.")
    with _write() as db:
        _store_password(db, username, new, False)
        _log(db, username, "password_changed", username)
        return _new_session(db, username, confirmed=needed is None)


def list_users():
    """Konten mit vergebenen Rollen (``roles``), heute wirkenden (``effective``) und dem Stand der besonderen Rechte (``rights``)."""
    with closing(_open()) as db:
        users = [dict(row) for row in db.execute(
            "SELECT username, roles, customer_id, created_at, disabled_at, must_change_password "
            "FROM users ORDER BY username")]
        for user in users:
            user["effective"] = ",".join(_effective(db, user))
            user["rights"] = {role: {**_right(db, user["username"], role), "state": _state(db, user, role)}
                              for role in user["roles"].split(",") if role in SPECIAL}
            factor = _factor(db, user["username"])
            user["second_factor"] = {"needed": _is_staff(user), "activated_at": factor and factor["activated_at"],
                                     "reset_requested_by": factor and factor["reset_requested_by"]}
        return users


def account_history():
    with closing(_open()) as db:
        return [dict(row) for row in db.execute(
            "SELECT username, action, roles, customer_id, actor, recorded_at "
            "FROM account_events ORDER BY id DESC LIMIT 200")]


def _is_staff(user):
    """Jede Rolle außer ``customer``. Auch ein noch nicht freigegebenes Recht zählt."""
    return bool(set(user["roles"].split(",")) - {"customer"})


def _factor(db, username):
    return db.execute("SELECT * FROM second_factors WHERE username = ?", (username,)).fetchone()


def _session(db, token):
    return db.execute("SELECT * FROM sessions WHERE token_hash = ? AND revoked_at IS NULL AND expires_at > ?",
                      (_token_hash(token), _stamp(_now()))).fetchone() if token else None


def _needed_factor(db, user, session):
    """Was der Sitzung fehlt: ``setup`` (kein zweiter Faktor eingerichtet), ``code`` oder ``None``."""
    if not _is_staff(user) or session and session["confirmed_at"]:
        return None
    return "code" if _factor(db, user["username"]) else "setup"


def _new_session(db, username, confirmed=False):
    """Ohne bestätigten zweiten Faktor bleibt Mitarbeitenden nur kurze Zeit, um ihn nachzureichen."""
    now, token = _now(), secrets.token_urlsafe(32)
    waiting = not confirmed and _is_staff(_find(db, username))
    db.execute("INSERT INTO sessions (token_hash, username, created_at, expires_at, confirmed_at) VALUES (?, ?, ?, ?, ?)",
               (_token_hash(token), username, _stamp(now), _stamp(now + (PENDING_LIFETIME if waiting else SESSION_LIFETIME)),
                _stamp(now) if confirmed else None))
    return token


def _require_unlocked(db, username, now):
    """Falsche Passwörter und falsche Codes zählen zusammen."""
    failures = db.execute("SELECT COUNT(*) FROM login_attempts WHERE username = ? AND succeeded = 0 "
                          "AND attempted_at > ? AND attempted_at > COALESCE((SELECT MAX(recorded_at) "
                          "FROM account_events WHERE username = ? AND action = 'password_reset'), '')",
                          (username, _stamp(now - LOCK_WINDOW), username)).fetchone()[0]
    if failures >= MAX_FAILURES:
        raise PermissionError("Zu viele Fehlversuche. Bitte später erneut versuchen.")


def _attempt(db, username, now, succeeded):
    db.execute("INSERT INTO login_attempts VALUES (?, ?, ?)", (username, _stamp(now), int(succeeded)))


def _own_session(db, token):
    session = _session(db, token)
    if session is None:
        raise PermissionError("Bitte anmelden.")
    user = _find(db, session["username"])
    if not _is_staff(user):
        raise ValueError("Der zweite Faktor ist für Konten der Mitarbeitenden vorgesehen.")
    return session, user["username"]


def begin_second_factor(token, code=None):
    """Erzeugt das Geheimnis für die Authenticator-App. Es gilt erst, wenn ein Code daraus bestätigt ist.

    Wer die App wechselt, weist sich mit einem Code aus der bisherigen aus.
    """
    now, valid = _now(), True
    with _write() as db:
        session, username = _own_session(db, token)
        if factor := _factor(db, username):
            _require_unlocked(db, username, now)
            step = totp.matching_step(factor["secret"], code, now, factor["last_step"])
            valid = bool(session["confirmed_at"]) and step is not None
            _attempt(db, username, now, valid)
            if valid:
                db.execute("UPDATE second_factors SET last_step = ? WHERE username = ?", (step, username))
        if valid:
            secret = totp.new_secret()
            db.execute("UPDATE sessions SET setup_secret = ? WHERE token_hash = ?", (secret, session["token_hash"]))
    if not valid:  # Erst nach dem Speichern, damit der Fehlversuch zählt
        raise PermissionError("Der Code aus der bisherigen Authenticator-App ist falsch oder abgelaufen.")
    return {"secret": secret, "uri": totp.uri(secret, username)}


def confirm_second_factor(token, code):
    """Prüft den Code und liefert das Token einer neuen Sitzung, die alle Bereiche des Kontos öffnet."""
    now, fresh = _now(), None
    with _write() as db:
        session, username = _own_session(db, token)
        _require_unlocked(db, username, now)
        factor = _factor(db, username)
        setup = session["setup_secret"] if session["confirmed_at"] or not factor else None
        if not setup and not factor:
            raise ValueError("Bitte zuerst die Authenticator-App einrichten.")
        if not setup and session["confirmed_at"]:
            raise ValueError("Der zweite Faktor ist in dieser Sitzung schon bestätigt.")
        step = totp.matching_step(setup, code, now) if setup else totp.matching_step(factor["secret"], code, now, factor["last_step"])
        _attempt(db, username, now, step is not None)
        if step is not None:
            if setup:
                db.execute("INSERT INTO second_factors (username, secret, last_step, activated_at) VALUES (?, ?, ?, ?) ON CONFLICT (username) "
                           "DO UPDATE SET secret = excluded.secret, last_step = excluded.last_step, activated_at = excluded.activated_at, reset_requested_by = NULL",
                           (username, setup, step, _stamp(now)))
                _revoke_sessions(db, username)
                _log(db, username, "factor_replaced" if factor else "factor_activated", username)
            else:
                db.execute("UPDATE second_factors SET last_step = ? WHERE username = ?", (step, username))
                db.execute("UPDATE sessions SET revoked_at = ? WHERE token_hash = ?", (_stamp(now), session["token_hash"]))
            fresh = _new_session(db, username, confirmed=True)
    if fresh is None:
        raise PermissionError("Der Code ist falsch oder abgelaufen.")
    return fresh


def reset_second_factor(username, actor="cli"):
    """Entfernt den zweiten Faktor, etwa nach dem Verlust des Geräts. Danach ist er bei der nächsten Anmeldung neu einzurichten.

    Bei Konten mit besonderen Rechten gibt ein zweiter Admin frei, solange es einen gibt. Sonst könnte eine Person allein ein
    Konto der Geschäftsleitung übernehmen und mit zwei Stimmen beschließen. Liefert ``requested`` oder ``reset``.
    """
    with _write() as db:
        user = _find(db, username)
        if username == actor:
            raise ValueError("Den eigenen zweiten Faktor setzt ein anderer Admin zurück.")
        if (factor := _factor(db, username)) is None:
            raise ValueError("Für dieses Konto ist kein zweiter Faktor eingerichtet.")
        if actor != "cli" and set(user["roles"].split(",")) & set(SPECIAL) and _has_second(db, actor, username):
            if not factor["reset_requested_by"]:
                db.execute("UPDATE second_factors SET reset_requested_by = ? WHERE username = ?", (actor, username))
                _log(db, username, "factor_reset_requested", actor)
                return "requested"
            if factor["reset_requested_by"] == actor:
                raise ValueError("Der Antrag wartet auf die Freigabe durch eine andere Person.")
        db.execute("DELETE FROM second_factors WHERE username = ?", (username,))
        _revoke_sessions(db, username)
        _log(db, username, "factor_reset", actor)
    return "reset"


def login(username, password):
    """Liefert ein neues Sitzungstoken. Fehlversuche sperren den Namen vorübergehend."""
    if not isinstance(username, str) or not isinstance(password, str) or len(username) > 80 or len(password) > 200:
        raise ValueError("Benutzername und Passwort werden benötigt.")
    now = _now()
    with closing(_open()) as db, db:
        _require_unlocked(db, username, now)
        user = db.execute("SELECT * FROM users WHERE username = ? AND disabled_at IS NULL", (username,)).fetchone()
        # Auch ohne Konto wird gehasht, damit die Antwortzeit keine Namen verrät.
        digest = _hash(password, user["salt"] if user else b"0" * 16)
        valid = bool(user) and hmac.compare_digest(digest, user["password_hash"])
        _attempt(db, username, now, valid)
        if valid:
            token = _new_session(db, username)
    if not valid:
        raise PermissionError("Benutzername oder Passwort ist falsch.")
    return token


def _token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def session_reference(token):
    """Kennung einer Sitzung für andere Bestände. Aus ihr lassen sich weder Token noch der hier gespeicherte Hashwert ableiten."""
    return hashlib.sha256(f"portal-confirmation:{token}".encode()).hexdigest() if token else None


def password_letter_at(username):
    """Zeitpunkt, zu dem das Passwort zuletzt mit einem Code aus einem Brief gesetzt wurde, sonst ``None``."""
    if not auth_path().is_file():
        return None
    with closing(_open()) as db:
        return db.execute("SELECT MAX(recorded_at) FROM account_events WHERE username = ? AND actor = ? AND action IN ('created', 'password_reset')",
                          (username, LETTER_ACTOR)).fetchone()[0]


def session_user(token):
    if not token or not auth_path().is_file():
        return None
    with closing(_open()) as db:
        row = db.execute("""
            SELECT u.username, u.roles, u.customer_id, u.must_change_password, s.confirmed_at FROM sessions s JOIN users u ON u.username = s.username
            WHERE s.token_hash = ? AND s.revoked_at IS NULL AND s.expires_at > ? AND u.disabled_at IS NULL
        """, (_token_hash(token), _stamp(_now()))).fetchone()
        roles = _effective(db, row) if row else None
        needed = _needed_factor(db, row, row) if row else None
    if not row:
        return None
    return {"username": row["username"], "roles": roles, "customer_id": row["customer_id"],
            "must_change_password": bool(row["must_change_password"]), "second_factor": needed}


def may_enter(user, area, method):
    """Ob das Konto diesen Bereich nutzen darf. Die Revision darf in den internen Bereichen nur lesen."""
    return area in user["roles"] or method == "GET" and area in AUDIT_AREAS and AUDIT in user["roles"]


def logout(token):
    if token and auth_path().is_file():
        with closing(_open()) as db, db:
            db.execute("UPDATE sessions SET revoked_at = ?, setup_secret = NULL WHERE token_hash = ?", (_stamp(_now()), _token_hash(token)))


def customer_usernames(customer_ids):
    """Konten, die ausschließlich dem Kunden dienen."""
    if not auth_path().is_file():
        return []
    return [user["username"] for user in list_users() if user["customer_id"] in set(customer_ids) and user["roles"] == "customer"]


def has_customer_access(customer_ids):
    """Gibt es ein aktives Konto, mit dem dieser Kunde das Portal nutzen kann?"""
    if not auth_path().is_file():
        return False
    with closing(_open()) as db:
        return any("customer" in user["roles"].split(",") and user["customer_id"] in set(customer_ids)
                   for user in db.execute("SELECT roles, customer_id FROM users WHERE disabled_at IS NULL AND customer_id IS NOT NULL"))


def staff_names(*also):
    """Aktive Konten der internen Steuerung, denen Arbeit zugewiesen werden kann. ``also`` sind weitere nötige Rollen."""
    return [] if not auth_path().is_file() else [
        user["username"] for user in list_users() if {"internal", *also} <= set(user["effective"].split(",")) and not user["disabled_at"]]


def customer_accounts(customer_ids):
    """Gespeicherte Angaben zu den Konten eines Kunden, ohne Passwort- und Sitzungsdaten."""
    if not auth_path().is_file():
        return []
    with closing(_open()) as db:
        result = []
        for user in db.execute("SELECT * FROM users ORDER BY username").fetchall():
            if user["customer_id"] not in set(customer_ids):
                continue
            name = (user["username"],)
            result.append({
                **{key: user[key] for key in ("username", "roles", "created_at", "disabled_at")},
                "events": [dict(row) for row in db.execute(
                    "SELECT action, recorded_at FROM account_events WHERE username = ? ORDER BY id", name)],
                "sessions": [dict(row) for row in db.execute(
                    "SELECT created_at, expires_at, revoked_at FROM sessions WHERE username = ? ORDER BY created_at", name)],
                "login_attempts": [dict(row) for row in db.execute(
                    "SELECT attempted_at, succeeded FROM login_attempts WHERE username = ? ORDER BY attempted_at", name)]})
        return result


_SECURITY_DATA = (("sessions", "expires_at"), ("login_attempts", "attempted_at"), ("portal_code_attempts", "attempted_at"),
                  ("portal_codes", "expires_on"))


def failed_logins(since):
    """Zahl der gescheiterten Anmeldungen seit diesem Zeitpunkt und der dabei genannten Benutzernamen."""
    if not auth_path().is_file():
        return 0, 0
    with closing(_open()) as db:
        return tuple(db.execute("SELECT COUNT(*), COUNT(DISTINCT username) FROM login_attempts WHERE succeeded = 0 AND attempted_at > ?", (since,)).fetchone())


def expired_security_data(cutoff):
    if not auth_path().is_file():
        return 0
    with closing(_open()) as db:
        return sum(db.execute(f"SELECT COUNT(*) FROM {table} WHERE {column} < ?", (cutoff,)).fetchone()[0]
                   for table, column in _SECURITY_DATA)


def delete_security_data(cutoff):
    if not auth_path().is_file():
        return 0
    with _write() as db:
        return sum(db.execute(f"DELETE FROM {table} WHERE {column} < ?", (cutoff,)).rowcount
                   for table, column in _SECURITY_DATA)


def erase_customers(customer_ids):
    """Entfernt reine Kundenkonten und Codes. Bei weiteren Rollen entfällt nur der Kundenbereich. Wiederholbar."""
    if not customer_ids or not auth_path().is_file():
        return
    with _write() as db:
        for customer_id in customer_ids:
            db.execute("DELETE FROM portal_code_attempts WHERE order_id IN (SELECT order_id FROM portal_codes WHERE customer_id = ?)", (customer_id,))
            db.execute("DELETE FROM portal_codes WHERE customer_id = ?", (customer_id,))
        for user in db.execute("SELECT * FROM users").fetchall():
            if user["customer_id"] not in set(customer_ids):
                continue
            username, roles = user["username"], [role for role in user["roles"].split(",") if role != "customer"]
            if roles:
                db.execute("UPDATE users SET roles = ?, customer_id = NULL WHERE username = ?", (",".join(roles), username))
                _revoke_sessions(db, username)
                _log(db, username, "customer_erased", "erasure")
                continue
            _log(db, username, "customer_erased", "erasure")
            for table in ("sessions", "login_attempts", "second_factors", "users"):
                db.execute(f"DELETE FROM {table} WHERE username = ?", (username,))
            for table in ("account_events", "role_grants"):
                for column in ("username", "actor"):
                    db.execute(f"UPDATE {table} SET {column} = 'gelöschtes Konto' WHERE {column} = ?", (username,))
