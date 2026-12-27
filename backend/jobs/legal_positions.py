"""Abruf von Aufsichtspositionen: python3 -m backend.jobs.legal_positions [bafin] [eiopa] [dsk] [edsa]

BaFin: Themenseiten zur Versicherungsaufsicht nennen die geltenden Dokumente, die Seitenübersicht die Konsultationen.
EIOPA: Die Seitenübersicht nennt alle Dokumente mit Änderungsdatum, abgerufen werden nur neue und geänderte.
Datenschutzkonferenz: Listen je Dokumentart. EDSA: Seitenübersicht mit Änderungsdatum wie bei der EIOPA.
"""
import argparse
import re
import urllib.error
from html import unescape
from urllib.parse import quote, urljoin

from ..database import clock, legal_store
from ..modules.law_compliance_reporting.legal import formats, positions
from ..modules.law_compliance_reporting.legal.register import SOURCES
from ..modules.law_compliance_reporting.legal.updates import FEEDS
from . import legal_pdf, locks
from .legal_run import Run, rejected
from .legal_web import ERRORS, fetch

BAFIN, EIOPA = "https://www.bafin.de", "https://www.eiopa.europa.eu"
DSK, EDSA = "https://www.datenschutzkonferenz-online.de", "https://www.edpb.europa.eu"
ADOPTIONS = f"{BAFIN}/SharedDocs/Downloads/DE/Aufsichtsrecht/LeitlinienESA/dl_uebernahme-verwaltungspraxis-esa.html"
# Abrufe je Minute (in der Webapp einstellbar), gleichzeitige Abrufe, Wartezeit nach einer Ablehnung und Versuche. Die EIOPA lehnt manche Abrufe ab, ein neuer Versuch
# folgt dort erst im nächsten Lauf.
LIMITS = {source: (FEEDS[source].rate, *rest) for source, rest in
          (("bafin", (4, 30, 3)), ("eiopa", (1, 60, 1)), ("dsk", (2, 30, 3)), ("edsa", (2, 60, 8)))}  # Der EDSA bricht Übertragungen oft ab.
SHORT_PAGE = 1500  # Eine Seite mit weniger Zeichen kündigt die Datei nur an.

_TOPICS = re.compile(r"/DE/.*(?:recht-regelungen|versicher|alle-unternehmen)", re.I)
_BAFIN_KINDS = {"rundschreiben": "circular", "auslegungsentscheidung": "interpretation", "merkblatt": "notice", "aufsichtsmitteilung": "supervisory_notice"}
_BAFIN_LINK = re.compile(r'href="((?:https://www\.bafin\.de)?/?SharedDocs/(?:Veroeffentlichungen|Downloads)/DE/(' + "|".join(_BAFIN_KINDS) + r')/[^"?;#]+\.html)', re.I)
_INSURANCE = re.compile(r"/VA/|_va(?:[_.]|$)", re.I)
_CONSULTATION = re.compile(r"/SharedDocs/(?:Veroeffentlichungen|Downloads)/DE/Konsultation/20(?:2[4-9]|[3-9]\d)/[^/]+_va(?:\.html)?$", re.I)
_ATTACHMENT = re.compile(r"stellungnahme|anlage|anh(?:ang|aenge)|vergleichsversion|entsprechungstabelle|begleitschreiben|muster|formular", re.I)

_EIOPA_KINDS = (("recommendation", "recommendation"), ("supervisory-statement", "supervisory_statement"), ("guideline", "guideline"), ("opinion", "opinion"))
_EIOPA_OTHER = re.compile(r"irsg|opsg|discharge|pension|iorp|pepp|advice|budget|annual-accounts|comments|feedback|stress-test|disclosed-documents|factsheet|overall-results|"
                          r"impact-assessment|technical-specifications|assessment-application|banka|komisiya|crypto|banking|securities|summary-|stress-testing")


# Für eine Haftpflichtversicherung mit KI-Einsatz zuerst: Rückstellungen, Vertragsgrenzen, Beschwerden, Vertrieb, Governance, IT und KI
_EIOPA_FIRST = re.compile(r"technical-provisions|contract-boundaries|complaint|product-oversight|product-governance|system-governance|distribution|"
                          r"differential-pricing|exclusions-|outsourcing|(?:^|-)(?:ai|ict|cloud|digital|artificial)(?:-|$)")


def _bafin_id(address):
    name = re.sub(r"^dl_?", "", address.rsplit("/", 1)[1].removesuffix(".html").lower())
    return "bafin-" + re.sub(r"[^a-z0-9]+", "-", re.sub(r"%[0-9a-f]{2}", "", name)).strip("-")


def _locations(run, address):
    """Adressen einer Seitenübersicht mit Änderungsdatum."""
    found = re.findall(r"<loc>([^<]+)</loc>(?:\s*<lastmod>([^<]+)</lastmod>)?", run.get(address).decode("utf-8", "replace"))
    if not found:
        raise formats.FormatError("Die Seitenübersicht ist leer.")
    return [(unescape(url).strip(), changed.strip()) for url, changed in found]


def _bafin_documents(run):
    """Kennung zu Art und Adresse. Eine Seite mit Wortlaut geht der reinen Datei vor."""
    topics = [url for url, _ in _locations(run, f"{BAFIN}/Sitemap_NavNode.xml") if _TOPICS.search(url)]
    result = {}
    for page in run.gather(topics, lambda url: run.get(url if url.endswith(".html") else url + ".html").decode("utf-8", "replace")):
        for address, kind in _BAFIN_LINK.findall(page):
            address = urljoin(BAFIN + "/", unescape(address))
            if _INSURANCE.search(address) and not _ATTACHMENT.search(address):
                key = _bafin_id(address)
                if key not in result or "/Veroeffentlichungen/" in address:
                    result[key] = (_BAFIN_KINDS[kind.lower()], address)
    for address, _ in _locations(run, f"{BAFIN}/Sitemap_Download.xml"):
        if _CONSULTATION.search(address) and not _ATTACHMENT.search(address):
            result.setdefault(_bafin_id(address), ("consultation", address if address.endswith(".html") else address + ".html"))
    if not any(kind != "consultation" for kind, _ in result.values()):
        raise formats.FormatError("Die Themenseiten nennen keine Dokumente.")
    return result


def _text(run, address, columns=False):
    """Text einer Datei. ``None``: Das Programm zum Lesen fehlt oder der Anbieter hat abgelehnt, der nächste Lauf holt ihn nach."""
    if not legal_pdf.available():
        return None
    try:
        return legal_pdf.text(run.get(address, "application/pdf"), columns)
    except urllib.error.HTTPError as error:
        if not rejected(error):
            raise
        run.leave_open(f"Wortlaut offen, Datei abgelehnt: {address.split('?')[0]}")
        return None


def _passages(run, address):
    text = _text(run, address)
    return None if text is None else positions.pdf_passages(text)


def _import_adoptions(run):
    page = run.get(ADOPTIONS).decode("utf-8", "replace")
    table = re.search(r'href="([^"]+uebernahme[^"]+__blob=publicationFile[^"]*)"', page)
    if not table:
        raise formats.FormatError("Die Übernahmetabelle ist nicht verlinkt.")
    stand, rows = positions.adoption_table(run.get(urljoin(ADOPTIONS, unescape(table[1]))))
    run.adoptions = legal_store.record_adoptions(stand, rows, url=ADOPTIONS, now=clock.utc_now())


def import_bafin(run):
    try:
        _import_adoptions(run)
    except ERRORS as error:  # Die Tabelle steht auf einer eigenen Seite. Fehlt sie, laufen die Dokumente trotzdem.
        run.errors.append(f"Übernahmetabelle: {type(error).__name__}: {error}")
    documents = _bafin_documents(run)
    run.found = len(documents)

    def work(item):
        key, (kind, address) = item
        page = positions.bafin_page(run.get(address))
        document, passages, state = "", None, "text"
        if page.documents and sum(len(passage.text) for passage in page.passages) < SHORT_PAGE:
            document = urljoin(BAFIN, page.documents[0][2])
            passages = _passages(run, document)
            passages, state = ((), "") if passages is None else (passages, "text")
        return {"position_id": key, "position": positions.position(kind, page, document_url=document, language="de", passages=passages), "url": address, "state": state}
    run.each(sorted(documents.items()), work)


def _eiopa_documents(run):
    result = {}
    for address, changed in _locations(run, f"{EIOPA}/sitemap.xml"):
        found = re.fullmatch(re.escape(EIOPA) + r"/(publications|consultations)/([a-z0-9-]+)_en", address)
        if not found or _EIOPA_OTHER.search(found[2]):
            continue
        kind = next((kind for word, kind in _EIOPA_KINDS if word in found[2]), None)
        if kind and (found[1] == "publications" or changed[:4] >= "2025"):
            result["eiopa-" + found[2]] = ("consultation" if found[1] == "consultations" else kind, address, changed)
    if not result:
        raise formats.FormatError("Die Seitenübersicht nennt keine Dokumente.")
    return result


def import_eiopa(run):
    documents, stored = _eiopa_documents(run), legal_store.stored_positions("eiopa")
    run.found = len(documents)
    legal_store.position_listed(sorted(documents.keys() & stored.keys()), clock.utc_now())
    order = {"guideline": 0, "recommendation": 1, "supervisory_statement": 2, "opinion": 3, "consultation": 4}

    def due(key, changed):
        state, version, _ = stored.get(key, ("", "", False))
        return state != changed or version != positions.VERSION

    def work(item):
        key, (kind, address, changed) = item
        page = positions.eiopa_page(run.get(address))
        chosen, passages = positions.main_document(page.documents), ()
        document = urljoin(EIOPA, chosen[2]) if chosen else ""
        if document:
            passages = _passages(run, document)
        # Ein leerer Zustand sorgt dafür, dass der nächste Lauf den Wortlaut nachholt.
        return {"position_id": key, "url": address, "state": "" if passages is None else changed,
                "position": positions.position(kind, page, document_url=document, language=chosen[1] if chosen else "en", passages=passages or ())}
    # Der Anbieter erlaubt nur wenige Abrufe am Tag. Zuerst kommen wichtige Themen, dann noch nie abgerufene Dokumente.
    run.each(sorted((item for item in documents.items() if due(item[0], item[1][2])), key=lambda item: (not _EIOPA_FIRST.search(item[0]), item[0] in stored, order[item[1][0]], item[0])), work)


_DSK_LISTS = {"beschluesse-dsk": "dsk_decision", "orientierungshilfen": "dsk_guide", "kurzpapiere": "dsk_paper", "anwendungshinweise": "dsk_notice"}
DSK_SINCE = "2017"  # Frühere Papiere betreffen das Recht vor der DSGVO.


def import_dsk(run):
    stored, documents = legal_store.stored_positions("dsk"), {}
    for name, kind in _DSK_LISTS.items():
        page = f"{DSK}/{name}.html"
        for item in positions.dsk_list(run.get(page)):
            if not item.published_on or item.published_on[:4] >= DSK_SINCE:
                file = item.address.rsplit("/", 1)[1].removesuffix(".pdf").lower()
                documents.setdefault("dsk-" + re.sub(r"[^a-z0-9]+", "-", file).strip("-"), (kind, page, item))
    run.found = len(documents)
    legal_store.position_listed(sorted(documents.keys() & stored.keys()), clock.utc_now())

    def work(entry):
        key, (kind, page, item) = entry
        document = urljoin(page, quote(item.address, safe="/%:"))
        text = _text(run, document, columns=True)  # Kurzpapiere sind zweispaltig.
        passages = None if text is None else positions.pdf_passages(text)
        published = item.published_on or positions.stated_day(text or "", item.address)
        if not published:
            raise formats.FormatError("Weder die Liste noch das Dokument nennt ein Datum.")
        details = positions.Page(item.title, item.note, "", published, "", item.repealed, (), ())
        return {"position_id": key, "url": page, "state": "" if passages is None else item.state,
                "position": positions.position(kind, details, document_url=document, language="de", passages=passages or ())}
    run.each([entry for entry in sorted(documents.items()) if stored.get(entry[0], ("", ""))[:2] != (entry[1][2].state, positions.VERSION)], work)


_EDSA_KINDS = {"guideline": "edpb_guideline", "guidelines": "edpb_guideline", "recommendation": "edpb_recommendation", "recommendations": "edpb_recommendation",
               "opinion-of-the-board-art-64": "edpb_opinion"}
# Die meisten Stellungnahmen prüfen Entwürfe einer nationalen Behörde für einzelne Unternehmen oder Verfahren.
_EDSA_OTHER = re.compile(r"draft|brand-compliance|supervisory-authority|supervisory$|certification|accreditation|corporate-rules|bcr|codes?-of-conduct|adequacy|-sa-|-dpa|privacy-seal|europrivacy|europrise")


def _edsa_documents(run):
    index = f"{EDSA}/sitemap.xml"
    pages = [unescape(address) for address in re.findall(r"<loc>([^<]+sitemap\.xml\?page=\d+)</loc>", run.get(index).decode("utf-8", "replace"))]
    result = {}
    for page in pages:
        for entry in re.findall(r"(?s)<url>(.*?)</url>", run.get(page).decode("utf-8", "replace")):
            found = re.search(re.escape(f"<loc>{EDSA}/documents/") + r"([a-z0-9-]+)/([a-z0-9-]+)_en</loc>", entry)
            changed = re.search(r"<lastmod>([^<]+)</lastmod>", entry)
            if found and changed and found[1] in _EDSA_KINDS and not (found[1].startswith("opinion") and _EDSA_OTHER.search(found[2])):
                language = "de" if 'hreflang="de"' in entry else "en"
                result["edsa-" + found[2]] = (_EDSA_KINDS[found[1]], f"{EDSA}/documents/{found[1]}/{found[2]}_{language}", changed[1])
    if not result:
        raise formats.FormatError("Die Seitenübersicht nennt keine Dokumente.")
    return result


def _older_guideline(run, address):
    """Sprache und Wortlaut einer Leitlinie der Vorgängergruppe: englische PDF und meist ein Paket mit allen Sprachen."""
    if not legal_pdf.available():
        return "en", None
    english = None
    page = run.get(address).decode("utf-8", "replace")
    for link in dict.fromkeys(re.findall(r'href="(https?://ec\.europa\.eu/newsroom/(?:article29|just)/(?:redirection/document/\d+|document\.cfm\?doc_id=\d+))"', page)):
        content = run.get(link)
        if content.startswith(b"PK"):
            if german := positions.language_files(content):
                return "de", positions.pdf_passages(legal_pdf.text(german))
        elif english is None:
            english = content
    if english is None:  # Manche Seiten verweisen nur auf Pfade, die die ``robots.txt`` sperrt.
        return "en", ()
    return "en", positions.pdf_passages(legal_pdf.text(english))


def import_edsa(run):
    documents, stored = _edsa_documents(run), legal_store.stored_positions("edsa")
    run.found = len(documents)
    legal_store.position_listed(sorted(documents.keys() & stored.keys()), clock.utc_now())

    def work(item):
        key, (kind, address, changed) = item
        page, draft = positions.edpb_page(run.get(address))
        passages, document, language = (), "", "en"
        if page.documents:
            _, language, link = page.documents[0]
            document = urljoin(EDSA, link)
            if document.startswith(EDSA):
                passages = _passages(run, document)
            else:
                language, passages = _older_guideline(run, document)
        return {"position_id": key, "url": address, "state": "" if passages is None else changed,
                "position": positions.position(kind, page, document_url=document, language=language, passages=passages or (), draft=draft)}
    run.each([item for item in sorted(documents.items()) if stored.get(item[0], ("", ""))[:2] != (item[1][2], positions.VERSION)], work)


IMPORTS = {"bafin": import_bafin, "eiopa": import_eiopa, "dsk": import_dsk, "edsa": import_edsa}


def import_positions(source):
    """Liefert den Lauf mit Ergebnis ``complete``, ``partial`` oder ``failed``."""
    def save(result, now):
        return legal_store.record_position(source, **result, now=now, format_version=positions.VERSION)
    per_minute, workers, pause, attempts = LIMITS[source]
    run, error = Run(source, legal_store.fetch_rate(source) or per_minute, fetch, save, workers, pause, attempts), None
    run.adoptions = 0
    try:
        IMPORTS[source](run)
    except ERRORS as caught:
        error = caught
    run.result = run.finish(error)
    return run


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.jobs.legal_positions", description="Ruft Positionen der Aufsicht ab und ordnet sie Vorschriften zu.")
    parser.add_argument("sources", nargs="*", metavar="QUELLE", help="bafin, eiopa, dsk, edsa, ohne Angabe alle")
    chosen = parser.parse_args(argv).sources or list(IMPORTS)
    if unknown := set(chosen) - set(IMPORTS):
        parser.error("Unbekannte Quelle: " + ", ".join(sorted(unknown)))
    if not legal_pdf.available():
        print("pdftotext fehlt (Paket poppler-utils). Dokumente, die nur als PDF vorliegen, werden ohne Wortlaut gespeichert.")
    names, labels, ok = {source: SOURCES[source].name for source in IMPORTS}, {"complete": "vollständig", "partial": "mit Fehlern", "failed": "gescheitert"}, True
    if analysed := legal_store.analyse_pending_positions(clock.utc_now()):
        print(f"{analysed} gespeicherte Positionen neu ausgewertet")
    for source in chosen:
        print(f"{names[source]}:" + (" Der Anbieter begrenzt Abrufe, der erste Lauf dauert lange." if source == "eiopa" else ""), flush=True)
        try:
            with locks.provider(source):
                run = import_positions(source)
        except locks.Busy as error:
            ok = False
            print(f"  {error}", flush=True)
            continue
        ok &= run.result == "complete"
        print(f"  {labels[run.result]}, {run.found} gefunden, {run.counts['new']} neu, {run.counts['changed']} geändert, {len(run.errors)} Fehler"
              + (f", {run.adoptions} Erklärungen zur Übernahme neu oder geändert" if source == "bafin" else ""), flush=True)
        for error in run.errors[-3:]:
            print(f"  {error}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
