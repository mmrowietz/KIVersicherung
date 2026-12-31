"""Eine Anfrage mit JSON an eine feste Adresse. Nur die Adapter in diesem Ordner nutzen das Modul."""
import http.client
import json
import re
import urllib.error
import urllib.request

from ...modules.ai.contract import ModelUnavailable

TIMEOUT, MAX_ANSWER = 900, 5_000_000  # Ohne Grafikkarte dauert eine Antwort Minuten.


class Refused(ModelUnavailable):
    """Der Server antwortet mit einem Fehlerstatus. ``wait``: gewünschte Pause in Sekunden, ``code``: Kennung des Fehlers."""

    def __init__(self, status, wait=0, code=""):
        super().__init__(f"Der Modellserver antwortet mit Status {status}.")
        self.status, self.wait, self.code = status, wait, code


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None  # Unterlagen und Schlüssel gehen nur an die eingestellte Adresse.


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirects)


def exchange(url, headers, body=None, timeout=TIMEOUT):
    """Eine Anfrage mit JSON in beide Richtungen, ohne Weiterleitung und Proxy."""
    headers = {"Accept": "application/json", "Content-Type": "application/json"} | headers
    request = urllib.request.Request(url, None if body is None else json.dumps(body, ensure_ascii=False).encode(), headers)
    try:
        with _OPENER.open(request, timeout=timeout) as response:
            content = response.read(MAX_ANSWER + 1)
    except urllib.error.HTTPError as error:
        wait = error.headers.get("Retry-After", "")
        raise Refused(error.code, int(wait) if wait.isdecimal() else 0, _code(error)) from None
    except (OSError, http.client.HTTPException) as error:
        raise ModelUnavailable(f"Der Modellserver ist nicht erreichbar ({type(error).__name__}).") from None
    if len(content) > MAX_ANSWER:
        raise ValueError("Die Antwort des Modells ist zu lang.")
    try:
        return json.loads(content)
    except ValueError:
        raise ModelUnavailable("Die Antwort des Modellservers ist nicht lesbar.") from None


def _code(error):
    """Nur die Kennung, denn der Text einer Fehlermeldung kann Teile des Schlüssels oder der Anfrage wiederholen."""
    try:
        with error:
            found = json.loads(error.read(100_000))["error"]
        return next((value for name in ("code", "type") if isinstance(value := found.get(name), str) and re.fullmatch(r"[a-z_]{1,60}", value)), "")
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return ""
