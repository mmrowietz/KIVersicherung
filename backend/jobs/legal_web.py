"""Netzabruf für Rechtsquellen, nur zu eingetragenen Anbietern und immer verschlüsselt.

Gesendet werden Adressen, Kennungen und Suchbegriffe aus dem Quellenregister, keine eigenen Daten.
"""
import http.client
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from ..modules.law_compliance_reporting.legal import formats

HOSTS = ("www.gesetze-im-internet.de", "publications.europa.eu", "testphase.rechtsinformationen.bund.de", "www.bafin.de", "www.eiopa.europa.eu")
AGENT = "legal-source-import/1.0"
TIMEOUT = 60
ERRORS = (OSError, http.client.HTTPException, formats.FormatError)


@dataclass(frozen=True)
class Response:
    content: bytes | None  # ``None``: seit dem letzten Abruf unverändert
    etag: str


def _checked(url):
    """Der EU-Dienst verweist auf Adressen ohne TLS. Sie werden verschlüsselt abgerufen."""
    parts = urllib.parse.urlsplit(url)
    if parts.hostname not in HOSTS or parts.scheme not in ("http", "https") or parts.port not in (None, 80, 443):
        raise urllib.error.URLError("Verweis auf einen nicht eingetragenen Anbieter.")
    return urllib.parse.urlunsplit(("https", parts.hostname, parts.path, parts.query, ""))


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        return super().redirect_request(request, response, code, message, headers, _checked(url))


def fetch(url, etag="", accept="*/*", language="deu"):
    headers = {"User-Agent": AGENT, "Accept": accept, "Accept-Language": language}
    if etag:
        headers["If-None-Match"] = etag
    opener = urllib.request.build_opener(_Redirects)
    try:
        with opener.open(urllib.request.Request(_checked(url), headers=headers), timeout=TIMEOUT) as response:
            content = response.read(formats.MAX_XML + 1)
            if len(content) > formats.MAX_XML:
                raise formats.FormatError("Die Datei ist zu groß.")
            return Response(content, response.headers.get("ETag") or "")
    except urllib.error.HTTPError as error:
        if error.code == 304 and etag:
            return Response(None, etag)
        raise


class Pace:
    """Verteilt Abrufe mehrerer Threads, damit die Grenze des Anbieters eingehalten wird."""

    def __init__(self, per_minute):
        self._gap, self._next, self._lock = 60 / per_minute, 0.0, threading.Lock()

    def wait(self):
        with self._lock:
            start = max(self._next, time.monotonic())
            self._next = start + self._gap
        time.sleep(max(0.0, start - time.monotonic()))

    def pause(self, seconds):
        with self._lock:
            self._next = max(self._next, time.monotonic() + seconds)


def patient(fetch_, pace, url, *args, attempts=3, pause=30, **options):
    """Hält die Abrufgrenze ein und wartet bei Status 429 so lange, wie der Anbieter verlangt, ohne brauchbare Angabe ``pause`` Sekunden."""
    for attempt in range(1, attempts + 1):
        pace.wait()
        try:
            return fetch_(url, *args, **options)
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == attempts:
                raise
            wait = error.headers.get("Retry-After", "")
            pace.pause(min(int(wait), 120) if wait.isdigit() and int(wait) else pause)
