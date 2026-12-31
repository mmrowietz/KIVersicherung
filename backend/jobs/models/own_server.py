"""Zugang zu einem selbst betriebenen Sprachmodell mit OpenAI-kompatibler Schnittstelle, etwa llama.cpp oder vLLM.

``KIV_MODEL_URL`` nennt den Modellserver, ``KIV_MODEL_NAME`` das Modell, ``KIV_MODEL_VERSION`` die Fassung der Gewichte mit Komprimierung,
``KIV_MODEL_KEY`` einen optionalen Zugangsschlüssel. ``KIV_MODEL_LOCATION`` ist ``own`` für einen eigenen oder ``rented`` für einen
gemieteten Rechner. Ohne Angabe gelten die strengeren Regeln für gemietete Rechner, denn ein Tunnel sieht wie der eigene Rechner aus.
Ohne Verschlüsselung ist nur der eigene Rechner erlaubt, auch über einen SSH-Tunnel.
"""
import os
import time
import urllib.parse
from dataclasses import dataclass, field

from ...modules.ai.contract import ModelSettings, ModelUnavailable, Unusable, read
from . import transport

LOCAL = ("127.0.0.1", "localhost", "::1")
PLACES = ("own", "rented")
CHECK_TIMEOUT, MAX_TOKENS = 10, 3000


@dataclass(frozen=True)
class Model:
    url: str
    name: str
    version: str
    key: str = field(default="", repr=False)
    path: str = "rented"  # Standort, Kennung in ``register.PATHS``
    kind = "candidate"
    prices = None  # Eigener Betrieb hat keinen Preis je Token.

    @property
    def label(self):
        return f"{self.name} · {self.version}"


def configured():
    """Das eingestellte Modell, ohne Einstellung ``None``."""
    url, name, version, key, place = (os.environ.get(f"KIV_MODEL_{part}", "").strip() for part in ("URL", "NAME", "VERSION", "KEY", "LOCATION"))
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
    if place and place not in PLACES:
        raise ModelSettings("KIV_MODEL_LOCATION ist own für einen eigenen oder rented für einen gemieteten Rechner.")
    return Model(url.rstrip("/"), name, version, key, place or "rented")


def _call(model, path, body=None, timeout=transport.TIMEOUT):
    try:
        return transport.exchange(f"{model.url}/{path}", {"Authorization": f"Bearer {model.key}"} if model.key else {}, body, timeout)
    except transport.Refused as error:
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


def ask(model, request, permit=None):
    """Stellt eine Anfrage. ``ValueError``: Die Antwort ist unbrauchbar, ``ModelUnavailable``: Es gab keine. ``permit`` entfällt, denn es gibt keine Wiederholung."""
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
    return read(text, (*tokens, spent), found.get("model"))
