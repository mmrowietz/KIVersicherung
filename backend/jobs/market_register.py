"""Verzeichnis der Versicherer: python3 -m backend.jobs.market_register [DATEI]

Ohne Datei holt der Befehl den CSV-Export des EIOPA-Registers, sofern die Quelle freigegeben ist. Mit Datei übernimmt er einen von Hand geladenen Export.
"""
import argparse
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from pathlib import Path

from ..database import market_store
from ..modules.market import register_file
from . import market_fetch

MAX_BYTES = 60_000_000
_EXPORT = "$lkbtnExport"


class _Form(HTMLParser):
    """Felder des Suchformulars und der Verweis zum CSV-Export."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.fields, self.target, self._select = {}, None, None

    def handle_starttag(self, tag, attrs):
        found = dict(attrs)
        name = found.get("name")
        if tag == "input" and name and found.get("type", "text") in ("hidden", "text"):
            self.fields[name] = found.get("value") or ""
        elif tag == "select":
            self._select = name
        elif tag == "option" and self._select and ("selected" in found or self._select not in self.fields):
            self.fields[self._select] = found.get("value") or ""
        elif tag == "a" and _EXPORT in (found.get("href") or ""):
            self.target = found["href"].split(_EXPORT)[0].rsplit('"', 1)[-1] + _EXPORT

    def handle_endtag(self, tag):
        if tag == "select":
            self._select = None


def export_request(page, url):
    """Anfrage, die der Verweis „CSV“ der Seite auslöst."""
    form = _Form()
    form.feed(page.decode("utf-8", "replace"))
    if not form.target:
        raise ValueError("Die Seite bietet keinen Export an.")
    body = urllib.parse.urlencode({**form.fields, "__EVENTTARGET": form.target, "__EVENTARGUMENT": ""}).encode()
    return urllib.request.Request(url, body, {"User-Agent": market_fetch.AGENT, "Content-Type": "application/x-www-form-urlencoded"})


def load(url, host):
    opener = urllib.request.build_opener(market_fetch.SameHost(host), urllib.request.HTTPCookieProcessor(CookieJar()))
    page, _ = market_fetch.read(opener, urllib.request.Request(url, headers={"User-Agent": market_fetch.AGENT}), market_fetch.MAX_BYTES)
    if market_fetch.challenged(page):
        return page, "text/html"
    content, _ = market_fetch.read(opener, export_request(page, url), MAX_BYTES)
    if not market_fetch.challenged(content):
        register_file.table(content)  # Eine Fehlerseite ist kein Verzeichnis und wird nicht gespeichert.
    return content, "text/csv"


def fetch(actor, load_=load):
    """Holt das Verzeichnis und übernimmt es. Liefert das Ergebnis des Abrufs und die Zahl der Änderungen."""
    source = market_store.register_source()
    outcome = market_fetch.fetch(source["id"], source["url"], actor, load_)
    return {"outcome": outcome, "counts": market_store.import_register_snapshot(source["id"], actor) if outcome in ("new", "unchanged") else None}


def main():
    parser = argparse.ArgumentParser(description="Verzeichnis der Versicherer übernehmen")
    parser.add_argument("file", nargs="?", type=Path, help="Von Hand geladener CSV-Export")
    options = parser.parse_args()
    try:
        print(market_store.import_register_file(options.file.read_bytes(), "Kommandozeile") if options.file else fetch("Kommandozeile"))
    except (ValueError, LookupError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
