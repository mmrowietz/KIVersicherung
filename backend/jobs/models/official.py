"""Anfragen über die offiziellen Pakete der Anbieter.

Alle vier Pakete nutzen ``httpx2``. Der gemeinsame Client folgt keiner Weiterleitung und keinem Proxy. Wiederholungen der Pakete sind aus,
denn darüber entscheidet ``external`` mit Schalter und Budget. Maßgeblich ist die Antwort des Servers, nicht ihre Deutung durch das Paket.
"""
import importlib
import json

from ...modules.ai.contract import ModelUnavailable, NotSent
from .transport import MAX_ANSWER, TIMEOUT, Refused, error_code


def exchange(provider, body):
    """Eine Anfrage. ``Refused``: Fehlerstatus, ``ModelUnavailable``: keine lesbare Antwort, ``NotSent``: Das Paket lässt sich nicht laden."""
    try:
        importlib.import_module(provider.package)
        import httpx2
    except ImportError:
        raise NotSent(f"Das Paket {provider.package} lässt sich nicht laden.") from None
    answers, failure = [], ""
    with httpx2.Client(timeout=TIMEOUT, follow_redirects=False, trust_env=False, event_hooks={"response": [answers.append]}) as http:
        try:
            provider.send(http, provider.url, provider.key(), body)
        except Exception as error:  # Der Text kann Teile der Anfrage oder des Schlüssels enthalten, deshalb zählt nur die Art.
            failure = type(error).__name__
    if not answers:
        raise ModelUnavailable(f"Der Anbieter ist nicht erreichbar ({failure or 'keine Antwort'}).")
    status, wait = answers[-1].status_code, answers[-1].headers.get("retry-after", "")
    try:
        content = answers[-1].content
    except httpx2.StreamError:  # Die Verbindung brach mitten in der Antwort ab.
        content = b""
    if status != 200:
        raise Refused(status, int(wait) if wait.isdecimal() else 0, error_code(content))
    if len(content) > MAX_ANSWER:
        raise ValueError("Die Antwort des Modells ist zu lang.")
    try:
        return json.loads(content)
    except ValueError:
        raise ModelUnavailable("Die Antwort des Anbieters ist nicht lesbar.") from None
