"""Kleine, erfundene Rechtsquellen im Aufbau der Anbieter. Kein Test ruft das Internet ab."""
import io
import json
import zipfile
from xml.sax.saxutils import escape

from backend.jobs.legal_import import Response


def german(*provisions, status="Zuletzt geändert durch Art. 1", build="1", extra=""):
    norms = "".join(f"<norm><metadaten><enbez>{label}</enbez><titel>{title}</titel></metadaten><textdaten><text><Content>{body}</Content></text>"
                    f"<fussnoten>{note}</fussnoten></textdaten></norm>" for label, title, body, note in (item + ("",) * (4 - len(item)) for item in provisions))
    xml = (f'<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE dokumente SYSTEM "x.dtd"><dokumente builddate="{build}"><norm><metadaten><jurabk>MG</jurabk>'
           f"<langue>Mustergesetz</langue><standangabe><standkommentar>{status}</standkommentar></standangabe></metadaten></norm>"
           "<norm><metadaten><gliederungseinheit><gliederungsbez>Teil 1</gliederungsbez></gliederungseinheit></metadaten></norm>"
           f"<norm><metadaten><enbez>Inhaltsübersicht</enbez></metadaten></norm>{norms}{extra}</dokumente>")
    return archive({"muster.xml": xml, "bild.jpg": "x"})


def archive(files):
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w") as result:
        for name, content in files.items():
            result.writestr(name, content)
    return target.getvalue()


def european(*articles, annex=""):
    body = "".join(f'<p class="modref">▼M1</p><div class="eli-subdivision" id="art_{number}"><p class="title-article-norm">Artikel {number}</p>'
                   f'<p class="stitle-article-norm">{escape(title)}</p>{text}</div>' for number, title, text in articles)
    return _page(body + (f'<div id="anx_I"><p class="title-annex-1">ANHANG I</p><p class="title-annex-2">Liste</p>{annex}</div>' if annex else ""))


def _page(body):
    return ('<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE html><html xmlns="http://www.w3.org/1999/xhtml"><head><title>x</title></head><body>'
            '<p class="title-doc-first">MUSTERRICHTLINIE</p><p class="title-doc-last">über Muster</p><p class="title-doc-first">ANDERER AKT</p>'
            f"{body}</body></html>").encode()


def european_flat():
    return _page('<p class="title-division-1">KAPITEL I</p><p class="title-article-norm">Artikel 1</p><div class="norm"><span class="no-parag">(1) </span>Erster.</div>'
                 '<p class="norm">Zweiter.</p><p class="modref">▼M1</p><p class="title-article-norm">Artikel 8a</p><p class="norm">Dritter.</p>'
                 '<hr class="separator-annex"/><p class="title-annex-1">ANHANG</p><p class="norm">Vierter.</p>'
                 '<hr class="separator-short"/><p class="footnote">Fußnote</p>')


class Web:
    """Ersetzt den Netzabruf. Adressen ohne Eintrag scheitern."""
    def __init__(self):
        self.pages, self.calls = {}, []

    def german(self, item, content, etag=""):
        self.pages[f"https://www.gesetze-im-internet.de/{item.reference}/xml.zip"] = (content, etag)

    def european(self, item, versions):
        rows = [{"celex": {"value": f"{item.reference}-{day.replace('-', '')}"}} for day in versions]
        self.pages["https://publications.europa.eu/webapi/rdf/sparql"] = (json.dumps({"results": {"bindings": rows}}).encode(), "")
        for day, content in versions.items():
            self.pages[f"https://publications.europa.eu/resource/celex/{item.reference}-{day.replace('-', '')}"] = (content, "")

    def __call__(self, url, etag="", accept="*/*"):
        self.calls.append((url.split("?")[0], etag))
        if url.split("?")[0] not in self.pages:
            raise TimeoutError("keine Antwort")
        content, current = self.pages[url.split("?")[0]]
        return Response(None, etag) if etag and etag == current else Response(content, current)
