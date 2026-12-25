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

    def __call__(self, url, etag="", accept="*/*", language="deu"):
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
        if isinstance(content, dict):  # Fassungen je Sprache
            content = content.get(language)
        elif language != "deu":
            content = None
        if content is None:
            raise urllib.error.HTTPError(url, 404, "", Message(), None)
        return Response(content, "")

    @staticmethod
    def answer(value):
        return Response(json.dumps(value).encode(), "")


def french_court_page(reason):
    return (f"<html><body><p>ORDONNANCE DE LA COUR</p><p>«Renvoi – Modèle»</p><table><tr><td><p>1</p></td><td><p>{reason}</p></td></tr></table>"
            "<p>Par ces motifs, la Cour dit pour droit:</p><p>L’article 6, paragraphe 1, de la directive 93/13/CEE s’oppose au modèle.</p><p>Signatures</p></body></html>").encode()


def bafin(title, *paragraphs, day="20.12.2016", intro="", document=""):
    """Erfundene Seite im Aufbau der BaFin."""
    link = f'<a class="is-download" href="{document}?__blob=publicationFile&amp;v=2">Datei</a>' if document else ""
    return (f'<html><body><nav><a href="/x">Menü</a></nav><h1 class="l-article__headline">{title}</h1><div class="l-article__text">{intro}</div>'
            f'<p class="c-topline"><span class="c-topline__element">{day}</span></p><div class="l-article__content"><h2>1. Ziel</h2>'
            f'{"".join(f"<p>{text}</p>" for text in paragraphs)}{link}<div class="c-related"><p>Mehr zum Thema</p></div></div><footer><p>Fuß</p></footer></body></html>').encode()


def eiopa(title, *files, description="", day="24 November 2026", term="Publication date"):
    """Erfundene Seite im Aufbau der EIOPA. ``files`` sind Titel, Sprache und Adresse."""
    listed = "".join(f'<div class="ecl-file"><div class="ecl-file__title">{name}</div><a hreflang="{language}" href="{address}">Download</a></div>' for name, language, address in files)
    return (f"<html><body><main><h1>{title}</h1><h2>Details</h2><dl><dt>{term}</dt><dd class='ecl-description-list__definition'><div>{day}</div></dd></dl>"
            f"<h2>Description</h2><div><p>{description}</p></div><h2>Files</h2>{listed}</main></body></html>").encode()


def adoptions(*rows, stand="18.11.2026"):
    """Übernahmetabelle. Zeilen: Nummer, Titel, Tag der Veröffentlichung und Anwendung als Excel-Zahl, Erklärung, Hinweis."""
    names = "BCEFGH"
    lines = [("Jahr", f"Leitlinien (Stand: {stand})")] + [("Nummer", "Titel", "Datum", "Anwendung", "Übernahme", "Hinweise"), *rows]
    strings = [value for line in lines for value in line]
    cells, index = [], 0
    for number, line in enumerate(lines, 1):
        cells.append(f'<row r="{number}">' + "".join(f'<c r="{names[place]}{number}" t="s"><v>{index + place}</v></c>' for place in range(len(line))) + "</row>")
        index += len(line)
    space = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    return archive({
        "xl/sharedStrings.xml": f"<sst {space}>" + "".join(f"<si><t>{escape(value)}</t></si>" for value in strings) + "</sst>",
        "xl/workbook.xml": f'<workbook {space} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name=" Leitlinien der EIOPA" r:id="r1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="r1" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": f"<worksheet {space}><sheetData>{''.join(cells)}</sheetData></worksheet>"})


class Supervisors:
    """Ersetzt den Netzabruf der Aufsicht. ``rejected`` nennt Adressen, die der Anbieter mit Status 429 ablehnt."""
    BAFIN, EIOPA = "https://www.bafin.de", "https://www.eiopa.europa.eu"
    CIRCULAR = "/SharedDocs/Veroeffentlichungen/DE/Rundschreiben/2025/rs_09_25_va.html"
    TABLE = "/SharedDocs/Downloads/DE/Aufsichtsrecht/LeitlinienESA/dl_uebernahme-verwaltungspraxis-esa"

    def __init__(self):
        self.pages, self.rejected, self.calls, self.changed = {}, set(), [], {}
        self.links, self.drafts = [self.CIRCULAR], []
        self.pages[self.BAFIN + self.TABLE + ".html"] = f'<a href="{self.TABLE}.xlsx?__blob=publicationFile&amp;v=1">Tabelle</a>'.encode()
        self.pages[self.BAFIN + self.TABLE + ".xlsx"] = adoptions(("EIOPA-BoS-14/253", "Guidelines on system of governance", "41640", "42370", "compliant", ""))
        self.pages[self.BAFIN + self.CIRCULAR] = bafin("Rundschreiben 09/2025 (VA) – Muster", "1 Nach § 23 VAG gilt das Muster.")

    def guideline(self, name, page, changed="2026-01-01"):
        self.pages[f"{self.EIOPA}/publications/{name}_en"], self.changed[f"publications/{name}"] = page, changed

    def __call__(self, url, etag="", accept="*/*", language="deu"):
        address = url.split("?")[0]
        self.calls.append(address)
        if address in self.rejected:
            raise urllib.error.HTTPError(url, 429, "", Message(), None)
        if address.endswith("Sitemap_NavNode.xml"):
            content = f"<loc>{self.BAFIN}/DE/versicherer/thema_node</loc><loc>{self.BAFIN}/DE/bank_node</loc>".encode()
        elif address.endswith("thema_node.html"):
            content = "".join(f'<a href="{link}?nn=1">x</a>' for link in self.links).encode()
        elif address.endswith("Sitemap_Download.xml"):
            content = "".join(f"<loc>{self.BAFIN}{link}</loc>" for link in [*self.drafts, "/sonstiges.html"]).encode()
        elif address.endswith("/sitemap.xml"):
            content = "".join(f"<url><loc>{self.EIOPA}/{name}_en</loc><lastmod>{changed}</lastmod></url>" for name, changed in self.changed.items()).encode()
        elif address in self.pages:
            content = self.pages[address]
        else:
            raise urllib.error.HTTPError(url, 404, "", Message(), None)
        return Response(content, "")


def state_page(*paragraphs, court="Oberlandesgericht Köln", file="9 U 1/20", day="06.05.2020", norms="VVG § 28 Abs. 2", lead="", operative="Die Berufung wird zurückgewiesen."):
    """Erfundene Entscheidung im Aufbau der Justiz in Nordrhein-Westfalen."""
    field = lambda name, value: f'<div class="feldbezeichnung">{name}:</div><div class="feldinhalt">{value}</div>' if value else ""
    body = "".join(f'<span class="absatzRechts">{number}</span><p class="absatzLinks">{text}</p>' for number, text in enumerate(paragraphs, 1))
    return (f'<html><head><title>x</title><style>p {{}}</style></head><body><p class="screenTop"><a href="x">Seite drucken</a></p><h3>{court}, {file}</h3><div id="enclosingDiv" class="maindiv">'
            f'{field("Datum", day)}{field("Gericht", court)}{field("Spruchkörper", "9. Zivilsenat")}{field("Entscheidungsart", "Urteil")}{field("Aktenzeichen", file)}'
            f'{field("ECLI", "ECLI:DE:OLGK:X")}</div><div class="borderBottom"> </div><div class="maindiv">{field("Leitsätze", lead)}{field("Normen", norms)}</div>'
            f'<div class="maindiv"><div class="feldbezeichnung">Tenor:</div><div class="feldinhalt tenor"><p>{operative}</p></div></div><div class="borderBottom"> </div>{body}'
            '<div class="borderBottom" id="footerAbschluss"> </div><p class="screenBottom">Seite drucken</p></body></html>').encode()


class StateCourts:
    """Ersetzt den Netzabruf der Justiz in Nordrhein-Westfalen. ``listed`` sind Pfade mit den Angaben der Trefferliste."""
    PATH = "olgs/koeln/j2020/9_U_1_20_Urteil_20200506"

    def __init__(self):
        self.pages, self.listed, self.calls, self.total = {self.PATH: state_page("<strong>Gründ</strong><strong>e</strong>", "Nach § 28 Abs. 2 VVG ist er frei.")}, {self.PATH: "Normen: VVG § 28"}, [], None

    def __call__(self, url, etag="", accept="*/*", language="deu", data=None):
        if data:
            found = list(self.listed.items()) if (data["q"], data["gerichtstyp"]) == ("VVG", "Oberlandesgericht") else []
            start = next((int(value) - 1 for name, value in data.items() if name.startswith("page")), 0) * data["qSize"]
            entries = "".join(f"<div class='einErgebnis'><a target='_blank'href='https://nrwe.justiz.nrw.de/{path}.html'>x</a><br />{text}</div>" for path, text in found[start:start + data["qSize"]])
            return Response(f"<div>Es wurden <strong>{self.total or len(found)}</strong> Dokumente zu Ihrer Suche gefunden.</div>{entries}".encode(), "")
        path = url.removeprefix("https://nrwe.justiz.nrw.de/").removesuffix(".html")
        self.calls.append(path)
        if path not in self.pages:
            raise urllib.error.HTTPError(url, 404, "", Message(), None)
        return Response(self.pages[path], "")


def dsk_item(title, *files, day="26.11.2026 - ", note="", size=100):
    """Erfundener Eintrag im Aufbau der Datenschutzkonferenz. ``files`` sind Adressen."""
    links = "".join(f'<a href="{file}"><div class="headline_table"><div class="date"><b>{day}</b>{title}</div></div></a><a href="{file}" download>Direkt-Download ({size} KB)</a>' for file in files)
    return f'<li id="eintrag" class="thumbnail">{links}{note}<a href="#eintrag">Link für Lesezeichen, Zitate usw.</a></li>'


def edpb(title, *files, day="04 Mai 2020", stage=""):
    """Erfundene Seite im Aufbau des EDSA. ``files`` sind Adressen, die erste ist die neueste."""
    listed = "".join(f'<div class="document-full__files-item{"" if index else " document-full__files-item--latest-version"}"><div class="file__title"><a href="{file}">Datei</a></div></div>'
                     for index, file in enumerate(files))
    version = f'<div class="document-full__version document-full__version__{stage}">Stand</div>' if stage else ""
    return (f'<html><body><main><h1 class="document-full__title"><div class="document-full__title">{title}</div></h1><ul><li><div class="document-full__date"><time>{day}</time></div></li>'
            f'<li>{version}</li></ul>{listed}</main></body></html>').encode()


class DataProtection:
    """Ersetzt den Netzabruf bei Datenschutzkonferenz und EDSA. ``guidelines`` sind Pfad zu Seite, Änderungsdatum und Sprache."""
    DSK, EDSA = "https://www.datenschutzkonferenz-online.de", "https://www.edpb.europa.eu"

    def __init__(self):
        self.lists = {name: [dsk_item(f"Muster {name}", f"../media/x/20260101_{name}.pdf")] for name in ("beschluesse-dsk", "orientierungshilfen", "kurzpapiere", "anwendungshinweise")}
        self.guidelines, self.files, self.calls = {}, {}, []

    def __call__(self, url, etag="", accept="*/*", language="deu"):
        self.calls.append(url)
        path = url.removeprefix(self.DSK).removeprefix(self.EDSA)
        if url.startswith(self.DSK) and path.endswith(".html"):
            return Response(f"<ul>{''.join(self.lists[path[1:-5]])}</ul>".encode(), "")
        if path == "/sitemap.xml":
            return Response(f"<loc>{self.EDSA}/sitemap.xml?page=1</loc>".encode(), "")
        if path == "/sitemap.xml?page=1":
            return Response("".join(f'<url><loc>{self.EDSA}/documents/{name}_en</loc><x hreflang="{language}"/><lastmod>{changed}</lastmod></url>'
                                    for name, (_, changed, language) in self.guidelines.items()).encode(), "")
        if isinstance(self.files.get(path), bytes):
            return Response(self.files[path], "")
        for name, (page, _, language) in self.guidelines.items():
            if path == f"/documents/{name}_{language}":
                return Response(page, "")
        return Response(self.files.get(path, "1. Nach Art. 6 DSGVO gilt das Muster.").encode(), "")
