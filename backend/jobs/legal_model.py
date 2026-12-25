"""Zugang zu einem selbst betriebenen Sprachmodell mit OpenAI-kompatibler Schnittstelle, etwa llama.cpp oder vLLM.

``KIV_MODEL_URL`` nennt den Modellserver, ``KIV_MODEL_NAME`` das Modell, ``KIV_MODEL_VERSION`` die Fassung der Gewichte mit Komprimierung,
``KIV_MODEL_KEY`` einen optionalen Zugangsschlüssel. Ohne Verschlüsselung ist nur der eigene Rechner erlaubt, auch über einen SSH-Tunnel.
"""
import http.client
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

LOCAL = ("127.0.0.1", "localhost", "::1")
TIMEOUT, CHECK_TIMEOUT = 900, 10  # Ohne Grafikkarte dauert eine Antwort Minuten.
MAX_TOKENS, MAX_ANSWER = 3000, 5_000_000


class ModelUnavailable(Exception):
    """Der Modellserver antwortet nicht oder lehnt ab. Ein späterer Versuch kann gelingen."""


class Refused(ModelUnavailable):
    """Der Server antwortet mit einem Fehlerstatus. ``wait``: gewünschte Pause in Sekunden, ``code``: Kennung des Fehlers."""

    def __init__(self, status, wait=0, code=""):
        super().__init__(f"Der Modellserver antwortet mit Status {status}.")
        self.status, self.wait, self.code = status, wait, code


class Unusable(ValueError):
    """Das Modell hat geantwortet, aber nicht verwertbar. Der Aufwand zählt trotzdem."""

    def __init__(self, text, usage=(0, 0, 0)):
        super().__init__(text)
        self.usage = usage


class ModelSettings(ValueError):
    """Die Einstellungen sind unvollständig oder unsicher."""


@dataclass(frozen=True)
class Model:
    url: str
    name: str
    version: str
    key: str = field(default="", repr=False)
    kind = "candidate"
    prices = None  # Eigener Betrieb hat keinen Preis je Token.

    @property
    def label(self):
        return f"{self.name} · {self.version}"


@dataclass(frozen=True)
class Answer:
    content: object  # Gelesenes JSON
    usage: tuple[int, int, int]  # Tokens der Anfrage und der Antwort, Dauer in Millisekunden


def configured():
    """Das eingestellte Modell, ohne Einstellung ``None``."""
    url, name, version, key = (os.environ.get(f"KIV_MODEL_{part}", "").strip() for part in ("URL", "NAME", "VERSION", "KEY"))
    if not url:
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        host, _ = parts.hostname, parts.port
    except ValueError:
        raise ModelSettings("KIV_MODEL_URL ist keine gültige Adresse.") from None
    if parts.scheme not in ("http", "https") or not host or parts.username or parts.query or parts.fragment:
        raise ModelSettings("KIV_MODEL_URL ist keine gültige Adresse.")
    if parts.scheme == "http" and host not in LOCAL:
        raise ModelSettings("Ein Modellserver auf einem anderen Rechner braucht https oder einen SSH-Tunnel.")
    if not name or not version or len(name) + len(version) > 300:
        raise ModelSettings("KIV_MODEL_NAME und KIV_MODEL_VERSION fehlen. Die Fassung nennt Gewichte und Komprimierung.")
    return Model(url.rstrip("/"), name, version, key)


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


def _call(model, path, body=None, timeout=TIMEOUT):
    try:
        return exchange(f"{model.url}/{path}", {"Authorization": f"Bearer {model.key}"} if model.key else {}, body, timeout)
    except Refused as error:
        if error.status in (400, 413, 422):  # Etwa eine Anfrage, die nicht in den Kontext passt
            raise ValueError(f"Der Modellserver lehnt die Anfrage ab (Status {error.status}). Womöglich ist sie zu lang.") from None
        raise


def check(model):
    """Prüft, ob der Server erreichbar ist und genau dieses Modell anbietet."""
    try:
        names = [item["id"] for item in _call(model, "models", timeout=CHECK_TIMEOUT)["data"]]
    except (KeyError, TypeError, ValueError):
        raise ModelUnavailable("Der Modellserver nennt seine Modelle nicht.") from None
    if model.name not in names:
        raise ModelUnavailable(f"Der Modellserver bietet {model.name} nicht an.")


def ask(model, request):
    """Stellt eine Anfrage. ``ValueError``: Die Antwort ist unbrauchbar, ``ModelUnavailable``: Es gab keine."""
    started = time.monotonic()
    found = _call(model, "chat/completions", {
        "model": model.name, "messages": list(request.messages), "temperature": 0, "seed": 1, "max_tokens": MAX_TOKENS, "stream": False,
        "response_format": {"type": "json_schema", "json_schema": {"name": "antwort", "strict": True, "schema": request.schema}}})
    spent = round((time.monotonic() - started) * 1000)
    try:
        choice, usage = found["choices"][0], found.get("usage") or {}
        text, finished = choice["message"]["content"], choice.get("finish_reason")
        tokens = [value if isinstance(value := usage.get(name), int) else 0 for name in ("prompt_tokens", "completion_tokens")]
    except (KeyError, IndexError, TypeError, AttributeError):
        raise ModelUnavailable("Die Antwort des Modellservers hat einen unbekannten Aufbau.") from None
    if finished == "length":
        raise Unusable("Die Antwort des Modells ist abgeschnitten.", (*tokens, spent))
    return read(text, (*tokens, spent))


def read(text, usage):
    try:
        return Answer(json.loads(text), usage)
    except (TypeError, ValueError):
        raise Unusable("Die Antwort des Modells ist kein gültiges JSON.", usage) from None
