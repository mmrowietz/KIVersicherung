"""Abruf von Aufsichtspositionen: python3 -m backend.jobs.legal_positions [bafin] [eiopa]

BaFin: Themenseiten zur Versicherungsaufsicht nennen die geltenden Dokumente, die Seitenübersicht die Konsultationen.
EIOPA: Die Seitenübersicht nennt alle Dokumente mit Änderungsdatum, abgerufen werden nur neue und geänderte.
"""
import argparse
import re
import urllib.error
from html import unescape
from urllib.parse import urljoin

from ..database import clock, legal_store
from ..modules.law_compliance_reporting.legal import formats, positions
from . import legal_pdf
from .legal_run import Run, rejected
from .legal_web import ERRORS, fetch

BAFIN, EIOPA = "https://www.bafin.de", "https://www.eiopa.europa.eu"
ADOPTIONS = f"{BAFIN}/SharedDocs/Downloads/DE/Aufsichtsrecht/LeitlinienESA/dl_uebernahme-verwaltungspraxis-esa.html"
# Abrufe je Minute, gleichzeitige Abrufe, Wartezeit nach einer Ablehnung und Versuche. Die EIOPA lehnt manche Abrufe ab, ein neuer Versuch
# folgt dort erst im nächsten Lauf.
LIMITS = {"bafin": (240, 4, 30, 3), "eiopa": (6, 1, 60, 1)}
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


def _passages(run, address):
    """Wortlaut einer Datei. ``None``: Das Programm zum Lesen fehlt oder der Anbieter hat abgelehnt, der nächste Lauf holt ihn nach."""
    if not legal_pdf.available():
        return None
    try:
        return positions.pdf_passages(legal_pdf.text(run.get(address, "application/pdf")))
    except urllib.error.HTTPError as error:
        if not rejected(error):
            raise
        run.leave_open(f"Wortlaut offen, Datei abgelehnt: {address.split('?')[0]}")
        return None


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
    # Noch nie abgerufene Dokumente zuerst, damit der Bestand auch bei einem Abbruch wächst.
    run.each(sorted((item for item in documents.items() if due(item[0], item[1][2])), key=lambda item: (item[0] in stored, order[item[1][0]], item[0])), work)


IMPORTS = {"bafin": import_bafin, "eiopa": import_eiopa}


def import_positions(source):
    """Liefert den Lauf mit Ergebnis ``complete``, ``partial`` oder ``failed``."""
    def save(result, now):
        return legal_store.record_position(source, **result, now=now, format_version=positions.VERSION)
    per_minute, workers, pause, attempts = LIMITS[source]
    run, error = Run(source, per_minute, fetch, save, workers, pause, attempts), None
    run.adoptions = 0
    try:
        IMPORTS[source](run)
    except ERRORS as caught:
        error = caught
    run.result = run.finish(error)
    return run


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.jobs.legal_positions", description="Ruft Positionen der Aufsicht ab und ordnet sie Vorschriften zu.")
    parser.add_argument("sources", nargs="*", metavar="QUELLE", help="bafin, eiopa, ohne Angabe beide")
    chosen = parser.parse_args(argv).sources or list(IMPORTS)
    if unknown := set(chosen) - set(IMPORTS):
        parser.error("Unbekannte Quelle: " + ", ".join(sorted(unknown)))
    if not legal_pdf.available():
        print("pdftotext fehlt (Paket poppler-utils). Dokumente, die nur als PDF vorliegen, werden ohne Wortlaut gespeichert.")
    names, labels, ok = {"bafin": "BaFin", "eiopa": "EIOPA"}, {"complete": "vollständig", "partial": "mit Fehlern", "failed": "gescheitert"}, True
    if analysed := legal_store.analyse_pending_positions(clock.utc_now()):
        print(f"{analysed} gespeicherte Positionen neu ausgewertet")
    for source in chosen:
        print(f"{names[source]}:" + (" Der Anbieter begrenzt Abrufe, der erste Lauf dauert lange." if source == "eiopa" else ""), flush=True)
        run = import_positions(source)
        ok &= run.result == "complete"
        print(f"  {labels[run.result]}, {run.found} gefunden, {run.counts['new']} neu, {run.counts['changed']} geändert, {len(run.errors)} Fehler"
              + (f", {run.adoptions} Erklärungen zur Übernahme neu oder geändert" if source == "bafin" else ""), flush=True)
        for error in run.errors[-3:]:
            print(f"  {error}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
