"""Prüft Herkunft, Anmeldung und Freigabe einer Anfrage und ruft die Behandlung auf."""
import json
import os
import sqlite3
from http.cookies import CookieError, SimpleCookie
from urllib.parse import parse_qs, unquote, urlsplit

from ..auth import service as auth
from ..database.confirmation_store import ConfirmationRequired
from ..database.confirmation_store import require as require_confirmation
from ..modules.documents.attachments import MAX_BYTES
from .channels import CONFIRMED, UPLOADS, match
from .handlers import HANDLERS, Download, Forbidden, NotFound, Request, Unavailable, Upload

COOKIE = "kiv_session"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
MAX_BODY = 16384
OPEN_AREAS = {"public"}


def _send(handler, status, body, media_type, header=None):
    handler.send_response(status)
    handler.send_header("Content-Type", media_type)
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    if header:
        handler.send_header(*header)
    handler.end_headers()
    handler.wfile.write(body)


def _send_json(handler, status, payload, cookie=None):
    _send(handler, status, json.dumps(payload, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8",
          ("Set-Cookie", cookie) if cookie else None)


def _cookie(value, max_age):
    secure = "; Secure" if os.environ.get("KIV_SECURE_COOKIE") else ""
    return f"{COOKIE}={value}; Path=/api; HttpOnly; SameSite=Strict; Max-Age={max_age}{secure}"


def _token(handler):
    try:
        cookie = SimpleCookie(handler.headers.get("Cookie", ""))
    except CookieError:
        return None
    return cookie[COOKIE].value if COOKIE in cookie else None


def _origin_allowed(handler, method, upload):
    """Schützt vor fremden Webseiten: bekannter Hostname, passende Herkunft und ein Inhaltstyp, den kein Formular senden kann."""
    host = handler.headers.get("Host", "")
    extra = {h.strip() for h in os.environ.get("KIV_ALLOWED_HOSTS", "").split(",") if h.strip()}
    if urlsplit("//" + host).hostname not in LOCAL_HOSTS | extra:
        return False
    if method == "GET":
        return True
    origin = handler.headers.get("Origin")
    if origin and urlsplit(origin).netloc != host:
        return False
    return handler.headers.get("Content-Type", "").split(";")[0].strip() == ("application/octet-stream" if upload else "application/json")


def _body(handler):
    length = int(handler.headers.get("Content-Length", "0"))
    if not 0 < length <= MAX_BODY:
        raise ValueError(f"Die Anfrage muss zwischen 1 und {MAX_BODY} Bytes groß sein.")
    return json.loads(handler.rfile.read(length).decode("utf-8"))


def _file(handler):
    """Inhalt einer Datei und ihr Name aus der Kopfzeile. Größe und Typ prüft die Fachlogik."""
    length = int(handler.headers.get("Content-Length", "0"))
    if not 0 < length <= MAX_BYTES:
        raise ValueError(f"Eine Datei darf höchstens {MAX_BYTES // 1_000_000} MB groß und nicht leer sein.")
    name = unquote(handler.headers.get("X-File-Name", ""), errors="strict")
    data = handler.rfile.read(length)
    if len(data) != length:
        raise ValueError("Die Datei wurde nicht vollständig übertragen.")
    return Upload(name, data)


def _user(token):
    """Angemeldetes Konto. Bei gesperrtem Portalzugang entfällt der Kundenbereich, weitere Rollen bleiben nutzbar."""
    from ..database import applications

    user = auth.session_user(token)
    if user and "customer" in user["roles"] and applications.portal_locked(user["customer_id"]):
        user = dict(user, roles=[role for role in user["roles"] if role != "customer"])
    return user if user and user["roles"] else None


def _factor_code(handler):
    payload = _body(handler)
    if not isinstance(payload, dict):
        raise ValueError("Der Code wird benötigt.")
    return payload.get("code")


def _session(handler, method, action):
    if method == "GET" and action == "session":
        user = _user(_token(handler))
        _send_json(handler, 200, {"user": user})
    elif method == "POST" and action == "login":
        payload = _body(handler)
        if not isinstance(payload, dict):
            raise ValueError("Benutzername und Passwort werden benötigt.")
        token = auth.login(payload.get("username"), payload.get("password"))
        user = _user(token)
        if user is None:
            auth.logout(token)
            raise PermissionError("Dieser Zugang ist gesperrt. Bitte wenden Sie sich an den Versicherer.")
        _send_json(handler, 200, {"user": user},
                   _cookie(token, int(auth.SESSION_LIFETIME.total_seconds())))
    elif method == "POST" and action == "logout":
        auth.logout(_token(handler))
        _send_json(handler, 200, {"user": None}, _cookie("", 0))
    elif method == "POST" and action == "password":
        user = _user(_token(handler))
        if user is None:
            _send_json(handler, 401, {"error": "Bitte anmelden."})
            return
        payload = _body(handler)
        if not isinstance(payload, dict):
            raise ValueError("Bisheriges und neues Passwort werden benötigt.")
        token = auth.change_password(user["username"], payload.get("current"), payload.get("new"), _token(handler))
        _send_json(handler, 200, {"user": _user(token)},
                   _cookie(token, int(auth.SESSION_LIFETIME.total_seconds())))
    elif method == "POST" and action == "second-factor-setup":
        _send_json(handler, 200, {"setup": auth.begin_second_factor(_token(handler), _factor_code(handler))})
    elif method == "POST" and action == "second-factor":
        token = auth.confirm_second_factor(_token(handler), _factor_code(handler))
        _send_json(handler, 200, {"user": _user(token)}, _cookie(token, int(auth.SESSION_LIFETIME.total_seconds())))
    else:
        _send_json(handler, 404, {"error": "API-Route nicht gefunden"})


def _handle_owned_policy(route_name, params, user):
    """Kundenkonten sehen ausschließlich eigene Verträge."""
    from ..database import applications

    changes = route_name in ("cancel", "withdraw_own_cancellation", "change_policy", "change_tariff", "change_payment_frequency",
                             "grant_mandate", "revoke_mandate", "request_payment_deferral", "cancel_after_increase", "cancel_after_claim", "cancel_after_disclosure",
                             "report_risk_end", "withdraw_contract",
                             "policy_transfer_invite")
    if params and (changes or route_name == "name_refund_account" or route_name.startswith("policy_")):
        if not applications.owns_policy(user["customer_id"], params[0]):
            raise NotFound("Police nicht gefunden.")
        if changes and not applications.manages_policy(user["customer_id"], params[0]):
            raise ValueError("Der Vertrag wurde übertragen und kann nur noch eingesehen werden.")


def _dispatch(handler, method):
    url = urlsplit(handler.path)
    route = match(method, url.path)
    upload = route is not None and route[1] in UPLOADS
    if not _origin_allowed(handler, method, upload):
        _send_json(handler, 403, {"error": "Die Anfrage wurde abgewiesen."})
        return
    parts = url.path.strip("/").split("/")
    try:
        if len(parts) == 3 and parts[:2] == ["api", "auth"]:
            _session(handler, method, parts[2])
            return
        if route is None:
            _send_json(handler, 404, {"error": "API-Route nicht gefunden"})
            return
        area, name, params = route
        user = session = None
        if area not in OPEN_AREAS:
            user = _user(_token(handler))
            if user is None:
                _send_json(handler, 401, {"error": "Bitte anmelden."})
                return
            if not auth.may_enter(user, area, method):
                _send_json(handler, 403, {"error": "Die Revision darf hier nur lesen." if auth.AUDIT in user["roles"] and area in auth.AUDIT_AREAS else "Für diesen Bereich fehlt die Berechtigung."})
                return
            if user.get("second_factor"):
                _send_json(handler, 403, {"error": "Bitte zuerst den zweiten Faktor einrichten." if user["second_factor"] == "setup" else "Bitte zuerst den Code aus der Authenticator-App eingeben."})
                return
            if user.get("must_change_password"):
                _send_json(handler, 403, {"error": "Bitte zuerst das Passwort ändern."})
                return
        if area == "customer":
            session = auth.session_reference(_token(handler))
            _handle_owned_policy(name, params, user)
            if name in CONFIRMED:
                require_confirmation(user["customer_id"], session)
        request = Request(params, parse_qs(url.query), _file(handler) if upload else _body(handler) if method == "POST" else None, user,
                          user["customer_id"] if area == "customer" else None, session)
        result = HANDLERS[name](request)
        if isinstance(result, Download):
            _send(handler, 200, result.content, result.media_type, ("Content-Disposition", f'attachment; filename="{result.name}"'))
        else:
            _send_json(handler, 200, result)
    except ConfirmationRequired as error:
        _send_json(handler, 403, {"error": str(error), "confirmation_required": True})
    except NotFound as error:
        _send_json(handler, 404, {"error": str(error)})
    except Forbidden as error:
        _send_json(handler, 403, {"error": str(error)})
    except PermissionError as error:
        _send_json(handler, 401, {"error": str(error)})
    except (ValueError, UnicodeDecodeError) as error:
        _send_json(handler, 400, {"error": str(error)})
    except Unavailable as error:
        _send_json(handler, 503, {"error": str(error)})
    except (sqlite3.Error, OSError):
        _send_json(handler, 503, {"error": "Die Daten konnten nicht verarbeitet werden."})


def handle_api_request(handler):
    _dispatch(handler, "GET")
    return True


def handle_api_post(handler):
    _dispatch(handler, "POST")
