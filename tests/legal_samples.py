"""Kleine, erfundene Rechtsquellen im Aufbau der Anbieter. Kein Test ruft das Internet ab."""
import io
import json
import urllib.error
import urllib.parse
import zipfile
from email.message import Message
from xml.sax.saxutils import escape

from backend.jobs.legal_web import Response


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


def judgment(number="KORE1", *, court="BGH", kind="Urteil", day="2020-05-06", file="IV ZR 1/20", ecli="ECLI:DE:BGH:2020:X", lead="Leitsatz zu § 28 Abs. 2 VVG.",
             norms=(("VVG", "§ 28 Abs 2", ""),), reasons=("Der Kläger verlangt Leistung.", "Nach § 28 Abs. 2 VVG ist er frei.")):
    """Erfundene Entscheidung im Aufbau der Rechtsinformationen des Bundes."""
    given = "".join(f"<ris:referenzNorm><ris:abkuerzung>{name}</ris:abkuerzung><ris:einzelnorm><ris:bezeichnung>{label}</ris:bezeichnung>"
                    + (f"<ris:fassungsdatum>{as_of}</ris:fassungsdatum>" if as_of else "") + "</ris:einzelnorm></ris:referenzNorm>" for name, label, as_of in norms)
    body = "".join(f'<akn:hcontainer name="Randnummer"><akn:num>{index}</akn:num><akn:content><akn:p>{text}</akn:p></akn:content></akn:hcontainer>'
                   for index, text in enumerate(reasons, 1))
    alias = f'<akn:FRBRalias name="ecli" value="{ecli}"/>' if ecli else ""
    return (f'''<?xml version="1.0" encoding="utf-8"?><akn:akomaNtoso xmlns:akn="urn:akn" xmlns:ris="urn:ris"><akn:judgment><akn:meta><akn:FRBRWork>
        <akn:FRBRalias name="dokumentnummer" value="{number}"/>{alias}<akn:FRBRdate date="{day}" name="entscheidungsdatum"/></akn:FRBRWork>
        <ris:vorgehendeEntscheidung><ris:dokumenttyp>Vorinstanz</ris:dokumenttyp><ris:gericht showAs="OLG Muster"><ris:gerichtstyp>OLG</ris:gerichtstyp></ris:gericht>
        </ris:vorgehendeEntscheidung><ris:titelzeile><akn:p>Obliegenheit im Muster</akn:p></ris:titelzeile>
        <ris:meta><ris:dokumenttyp>{kind}</ris:dokumenttyp><ris:gericht showAs="{court}"><ris:spruchkoerper>4. Zivilsenat</ris:spruchkoerper></ris:gericht>
        <ris:aktenzeichenListe><ris:aktenzeichen>{file}</ris:aktenzeichen></ris:aktenzeichenListe>{given}</ris:meta></akn:meta>
        <akn:judgmentBody><akn:introduction ris:domainTerm="Leitsatz"><akn:p>{lead}</akn:p></akn:introduction>
        <akn:decision ris:domainTerm="Tenor"><akn:p>Die Revision wird zurückgewiesen.</akn:p></akn:decision>
        <akn:motivation ris:domainTerm="Entscheidungsgründe">{body}</akn:motivation></akn:judgmentBody></akn:judgment></akn:akomaNtoso>''').encode()


def court_page(*reasons, operative="Art. 22 DSGVO ist weit auszulegen."):
    """Erfundene Entscheidung im Aufbau des Gerichtshofs der EU."""
    body = "".join(f"<table><tr><td><p>{index}</p></td><td><p>{text}</p></td></tr></table>" for index, text in enumerate(reasons, 1))
    return (f"<html><head><title>x</title></head><body><p>URTEIL DES GERICHTSHOFS</p><p>„Vorlage – Muster“</p>{body}"
            f"<p>Aus diesen Gründen hat der Gerichtshof für Recht erkannt:</p><p>{operative}</p><p>Unterschriften</p><p>(*1) Fußnote</p></body></html>").encode()


class Courts:
    """Ersetzt den Netzabruf der Rechtsprechung. ``failing`` nennt Dokumente, deren Abruf scheitert."""
    def __init__(self):
        self.federal, self.union, self.changed, self.deleted, self.failing, self.calls, self.windows = {}, {}, [], [], set(), [], []

    def __call__(self, url, etag="", accept="*/*"):
        address = urllib.parse.urlsplit(url)
        query, name = dict(urllib.parse.parse_qsl(address.query)), address.path.rsplit("/", 1)[1].removesuffix(".xml")
        self.calls.append(name)
        if name in self.failing:
            raise TimeoutError("keine Antwort")
        if name == "changelog":
            self.windows.append((query["from"], query["to"]))
            answer = {key: [{"@id": f"/v1/rechtsprechung/{item}/zip"} for item in items] for key, items in (("changed", self.changed), ("deleted", self.deleted))}
            return self.answer(answer | {"allChanged": False})
        if name == "rechtsprechung":
            found = sorted(self.federal) if query["searchTerm"] == '"VVG"' and query["court"] == "BGH" else []
            start = int(query["pageIndex"]) * int(query["size"])
            return self.answer({"totalItems": len(found), "member": [{"item": {"documentNumber": item}} for item in found[start:start + int(query["size"])]]})
        if name == "sparql":
            value = lambda text: {"value": text}
            return self.answer({"results": {"bindings": [
                {"act": value("http://publications.europa.eu/resource/celex/32016R0679"), "celex": value(celex), "ecli": value("ECLI:EU:X"), "day": value("2023-12-07"),
                 "modified": value(state), "place": value("A22P1")} for celex, (state, _) in self.union.items()]}})
        content = self.federal.get(name) or self.union.get(name, ("", None))[1]
        if content is None:
            raise urllib.error.HTTPError(url, 404, "", Message(), None)
        return Response(content, "")

    @staticmethod
    def answer(value):
        return Response(json.dumps(value).encode(), "")
