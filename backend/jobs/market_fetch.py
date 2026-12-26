"""Ein Abruf einer freigegebenen Marktquelle: python3 -m backend.jobs.market_fetch NUMMER [ADRESSE]

Vor dem Netzzugriff prüft ``market_store.begin_fetch`` Freigabe, Anbieter, Tagesgrenze und Abstand und trägt den Abruf ein.
Weist die Quelle ihn ab, ist sie bis zu einer neuen Prüfung gesperrt. Bot-Schutz wird nicht umgangen. Gesendet werden keine eigenen Daten.
"""
import argparse
import http.client
import urllib.error
import urllib.parse
import urllib.request

from ..database import market_store
from ..modules.market import models, page_text
from . import legal_pdf

AGENT = "market-catalog/1.0"
TIMEOUT = 60
MAX_BYTES = 20_000_000
_REFUSED = (401, 403, 407, 429, 451, 503)
_CHALLENGES = (b"incapsula incident", b"captcha", b"cf-challenge", b"are you a robot", b"access denied")


class SameHost(urllib.request.HTTPRedirectHandler):
    def __init__(self, host):
        self.host = host

    def redirect_request(self, request, response, code, message, headers, url):
        models.address(url, self.host)
        return super().redirect_request(request, response, code, message, headers, url)


def read(opener, request, limit):
    with opener.open(request, timeout=TIMEOUT) as response:
        content = response.read(limit + 1)
        if len(content) > limit:
            raise ValueError("Die Datei ist zu groß.")
        return content, response.headers.get_content_type()


def load(url, host):
    return read(urllib.request.build_opener(SameHost(host)), urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept-Language": "de"}), MAX_BYTES)


def suggestions(content, media_type, url):
    """Textstellen und verlinkte Dokumente eines gespeicherten Inhalts. ``None``, wenn er sich nicht lesen lässt."""
    if page_text.is_html(media_type):
        return {"passages": page_text.passages(page_text.blocks(content)), "documents": page_text.documents(content, url)}
    if not content.startswith(b"%PDF") or not legal_pdf.available():
        return None
    try:
        text = legal_pdf.text(content, columns=True)
    except ValueError:
        return None
    return {"passages": page_text.passages([" ".join(part.split()) for part in text.replace("\f", "\n\n").split("\n\n") if part.strip()]), "documents": []}


def challenged(content):
    """Kurze Antwort einer Schutzseite statt des Inhalts."""
    return len(content) < 20_000 and any(sign in content.lower() for sign in _CHALLENGES)


def fetch(source_id, url, actor, load_=load):
    fetch_id = market_store.begin_fetch(source_id, url, actor)
    try:
        content, media_type = load_(url, urllib.parse.urlsplit(url).hostname)
    except urllib.error.HTTPError as error:
        return market_store.finish_fetch(fetch_id, "blocked" if error.code in _REFUSED else "failed", f"Status {error.code}")
    except (OSError, http.client.HTTPException, ValueError) as error:
        return market_store.finish_fetch(fetch_id, "failed", type(error).__name__)
    if challenged(content):
        return market_store.finish_fetch(fetch_id, "blocked", "Schutzseite statt Inhalt")
    outcome = market_store.finish_fetch(fetch_id, "new", "", content, media_type, page_text.digest(content, media_type))
    market_store.scan_tariffs()
    return outcome


def main():
    parser = argparse.ArgumentParser(description="Freigegebene Marktquelle abrufen")
    parser.add_argument("source", type=int, help="Nummer der Quelle im Marktvergleich")
    parser.add_argument("url", nargs="?", help="Seite beim selben Anbieter, sonst die eingetragene Adresse")
    options = parser.parse_args()
    known = {item["id"]: item for item in market_store.overview()["sources"]}
    if options.source not in known:
        parser.error("Diese Quelle ist nicht bekannt.")
    try:
        print(fetch(options.source, options.url or known[options.source]["url"], "Kommandozeile"))
    except ValueError as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
