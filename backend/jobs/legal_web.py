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

HOSTS = ("www.gesetze-im-internet.de", "publications.europa.eu", "testphase.rechtsinformationen.bund.de", "www.bafin.de", "www.eiopa.europa.eu",
         "nrwesuche.justiz.nrw.de", "nrwe.justiz.nrw.de", "www.datenschutzkonferenz-online.de", "www.edpb.europa.eu", "ec.europa.eu")
AGENT = "legal-source-import/1.0"
TIMEOUT = 60
ERRORS = (OSError, http.client.HTTPException, formats.FormatError)
RETRY_SECONDS = 5  # Wartezeit nach einer Störung des Anbieters
HALT = threading.Event()  # Beendet laufende Abrufe, wenn der Server stoppt


class Halted(Exception):
    """Der Lauf endet mit dem Server. Kein Fehler des Anbieters, daher nicht in ``ERRORS``."""


class ForeignHost(urllib.error.URLError):
    """Verweis auf einen nicht eingetragenen Anbieter. Ein neuer Versuch hilft nicht."""


def unreachable(error):
    """Störung des Anbieters oder der Verbindung, die ein neuer Versuch beheben kann."""
    if isinstance(error, urllib.error.HTTPError):
        return error.code in (500, 502, 503, 504)
    return isinstance(error, (OSError, http.client.HTTPException)) and not isinstance(error, ForeignHost)


@dataclass(frozen=True)
class Response:
    content: bytes | None  # ``None``: seit dem letzten Abruf unverändert
    etag: str


def _checked(url):
    """Der EU-Dienst verweist auf Adressen ohne TLS. Sie werden verschlüsselt abgerufen."""
    parts = urllib.parse.urlsplit(url)
    if parts.hostname not in HOSTS or parts.scheme not in ("http", "https") or parts.port not in (None, 80, 443):
        raise ForeignHost("Verweis auf einen nicht eingetragenen Anbieter.")
    return urllib.parse.urlunsplit(("https", parts.hostname, parts.path, parts.query, ""))


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, url):
        return super().redirect_request(request, response, code, message, headers, _checked(url))


def fetch(url, etag="", accept="*/*", language="deu", data=None):
    """``data`` sind Felder eines Suchformulars, das nur POST annimmt."""
    headers = {"User-Agent": AGENT, "Accept": accept, "Accept-Language": language}
    if etag:
        headers["If-None-Match"] = etag
    opener = urllib.request.build_opener(_Redirects)
    try:
        with opener.open(urllib.request.Request(_checked(url), urllib.parse.urlencode(data).encode() if data else None, headers), timeout=TIMEOUT) as response:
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

    def limit(self, per_minute):
        """Neue Grenze ab dem nächsten Abruf."""
        with self._lock:
            self._gap = 60 / per_minute

    def wait(self):
        with self._lock:
            start = max(self._next, time.monotonic())
            self._next = start + self._gap
        if HALT.is_set() or HALT.wait(max(0.0, start - time.monotonic())):
            raise Halted

    def pause(self, seconds):
        with self._lock:
            self._next = max(self._next, time.monotonic() + seconds)


def patient(fetch_, pace, url, *args, attempts=3, pause=30, **options):
    """Hält die Abrufgrenze ein und wartet bei Status 429 so lange, wie der Anbieter verlangt, ohne brauchbare Angabe ``pause`` Sekunden.

    Eine Störung führt nach kurzer Wartezeit zu einem neuen Versuch.
    """
    for attempt in range(1, attempts + 1):
        pace.wait()
        try:
            return fetch_(url, *args, **options)
        except ERRORS as error:
            if attempt == attempts:
                raise
            if unreachable(error):
                pace.pause(RETRY_SECONDS)
                continue
            if not isinstance(error, urllib.error.HTTPError) or error.code != 429:
                raise
            wait = error.headers.get("Retry-After", "")
            pace.pause(min(int(wait), 120) if wait.isdigit() and int(wait) else pause)
