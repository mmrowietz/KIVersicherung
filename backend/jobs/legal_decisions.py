"""Abruf von Entscheidungen der Bundesgerichte und des Gerichtshofs der EU: python3 -m backend.jobs.legal_decisions [ris] [eu]

Jeder Lauf sucht neue Entscheidungen. Änderungen und Rückrufe des Bundes holt er seit dem letzten vollständigen Lauf nach,
bei der EU zeigt der Bearbeitungsstand je Entscheidung eine Änderung an.
"""
import argparse
import json
import re
import urllib.error
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from ..database import clock, legal_store
from ..modules.law_compliance_reporting.legal import decisions, formats
from ..modules.law_compliance_reporting.legal.register import ACTS, DECISION_SEARCHES
from .legal_web import ERRORS, Pace, fetch, patient

RIS = "https://testphase.rechtsinformationen.bund.de"
CELLAR = "https://publications.europa.eu"
PAGE, MAX_RESULTS = 100, 10_000  # Mehr Treffer liefert die Suche des Bundes nicht.
WORKERS = 4
# Der Bund nennt etwa 600 Abrufe je Minute als Grenze, die EU keine.
PACES = {"ris": 400, "eu": 400}


class Run:
    """Zählt Ergebnisse eines Laufs. Ein Fehler betrifft nur seine Entscheidung."""

    def __init__(self, source):
        self.source, self.pace, self.started = source, Pace(PACES[source]), clock.utc_now()
        self.found, self.errors, self.counts = 0, [], {"new": 0, "changed": 0, "unchanged": 0, "withdrawn": 0}

    def get(self, url, accept="*/*"):
        return patient(fetch, self.pace, url, accept=accept).content

    def json(self, url, accept="application/json"):
        try:
            return json.loads(self.get(url, accept))
        except ValueError:
            raise formats.FormatError("Die Antwort des Anbieters ist nicht lesbar.") from None

    def each(self, items, work):
        """Abruf und Zerlegung laufen nebeneinander, gespeichert wird nacheinander."""
        def safe(item):
            try:
                return item, work(item), None
            except ERRORS as error:
                return item, None, error
        pool = ThreadPoolExecutor(WORKERS)
        try:
            for index, (item, result, error) in enumerate(pool.map(safe, items), 1):
                if error:
                    self.errors.append(f"{item[0] if isinstance(item, tuple) else item}: {type(error).__name__}: {error}")
                else:
                    self.counts[legal_store.record_decision(self.source, **result, now=clock.utc_now(), format_version=decisions.VERSION)] += 1
                if index % 200 == 0:
                    print(f"  {index} von {len(items)}", flush=True)
        finally:
            pool.shutdown(cancel_futures=True)  # Bei einem Abbruch keine weiteren Abrufe

    def finish(self, error=None):
        result = "failed" if error else "partial" if self.errors else "complete"
        detail = f"{type(error).__name__}: {error}" if error else "; ".join(self.errors[:5])
        legal_store.record_decision_run(self.source, started=self.started, now=clock.utc_now(), result=result, detail=detail[:1000], found=self.found,
                                        added=self.counts["new"], changed=self.counts["changed"], withdrawn=self.counts["withdrawn"], failed=len(self.errors))
        return result


def _search(run, term, court):
    """Dokumentnummern zu einem Suchbegriff."""
    result, page, total = set(), 0, 1
    while page * PAGE < total:
        query = {"searchTerm": f'"{term}"', "size": PAGE, "pageIndex": page, "sort": "-date"} | ({"court": court} if court else {})
        answer = run.json(f"{RIS}/v1/rechtsprechung?" + urllib.parse.urlencode(query))
        try:
            total, numbers = int(answer["totalItems"]), [item["item"]["documentNumber"] for item in answer["member"]]
        except (KeyError, TypeError, ValueError):
            raise formats.FormatError("Die Trefferliste ist nicht lesbar.") from None
        if total > MAX_RESULTS:
            raise formats.FormatError(f"Zu viele Treffer für {term}, die Suche ist enger zu fassen.")
        if not numbers and page * PAGE < total:
            raise formats.FormatError("Die Trefferliste endet zu früh.")
        result.update(_number(number) for number in numbers)
        page += 1
    return result


def _number(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Z0-9]{5,30}", value):
        raise formats.FormatError("Unerwartete Dokumentnummer.")
    return value


def _day_changes(run, window):
    since, until = (moment.isoformat(timespec="seconds").replace("+00:00", "Z") for moment in window)
    answer = run.json(f"{RIS}/v1/rechtsprechung/changelog?" + urllib.parse.urlencode({"from": since, "to": until}))
    try:
        changed, deleted = ({re.match(r"/v1/rechtsprechung/([A-Z0-9]+)", item["@id"])[1] for item in answer[name] or ()} for name in ("changed", "deleted"))
        return changed, deleted, bool(answer["allChanged"])
    except (KeyError, TypeError):
        raise formats.FormatError("Das Änderungsprotokoll ist nicht lesbar.") from None


def _changes(run, since):
    """Geänderte und zurückgezogene Dokumente bis zum Beginn dieses Laufs. ``None`` als Änderung: alles neu abrufen.

    Längere Zeiträume beantwortet der Anbieter nicht zuverlässig, daher in Tagesschritten.
    """
    # Eine Stunde Überlappung gleicht abweichende Uhren aus. Doppelt gelesene Entscheidungen bleiben ohne neue Fassung.
    begin, end = datetime.fromisoformat(since).replace(microsecond=0) - timedelta(hours=1), datetime.fromisoformat(run.started).replace(microsecond=0)
    windows = []
    while begin < end:
        windows.append((begin, min(begin + timedelta(days=1), end)))
        begin = windows[-1][1]
    changed, deleted, everything = set(), set(), False
    with ThreadPoolExecutor(WORKERS) as pool:
        for new, gone, complete in pool.map(lambda window: _day_changes(run, window), windows):
            changed, deleted, everything = (changed - gone) | (new - gone), (deleted - new) | gone, everything or complete
    return None if everything else changed, deleted


def import_ris(run):
    stored, since = legal_store.stored_decisions("ris"), legal_store.last_complete_run("ris")
    found = set()
    for term, court in DECISION_SEARCHES:
        found |= _search(run, term, court)
    run.found = len(found)
    changed, deleted = None, set()
    if since:
        changed, deleted = _changes(run, since)
    for number in sorted(deleted & stored.keys()):
        run.counts["withdrawn"] += legal_store.withdraw_decision(number, clock.utc_now())
    current = {number for number, (_, version, _) in stored.items() if version == decisions.VERSION}
    again = set(stored) if changed is None else (changed & stored.keys()) | (stored.keys() - current)

    def work(number):
        url = f"{RIS}/v1/rechtsprechung/{number}"
        return {"decision_id": number, "decision": decisions.german_decision(run.get(f"{url}/{number}.xml")), "url": f"{url}.html", "state": ""}
    run.each(sorted(((found - stored.keys()) | again) - deleted), work)


def _eu_directory(run):
    """Entscheidungen, die einen beobachteten EU-Rechtsakt auslegen, mit den vom Amt erfassten Fundstellen."""
    values = " ".join(f"<http://publications.europa.eu/resource/celex/{item.base_celex}>" for item in ACTS.values() if item.source == "eu")
    query = ("PREFIX cdm: <http://publications.europa.eu/ontology/cdm#> PREFIX owl: <http://www.w3.org/2002/07/owl#> "
             "PREFIX ann: <http://publications.europa.eu/ontology/annotation#> PREFIX cmr: <http://publications.europa.eu/ontology/cdm/cmr#> "
             f"SELECT DISTINCT ?act ?celex ?ecli ?day ?modified ?place WHERE {{ VALUES ?act {{ {values} }} ?a owl:sameAs ?act . "
             "?c cdm:case-law_interpretes_resource_legal ?a ; cdm:resource_legal_id_celex ?celex ; cdm:case-law_ecli ?ecli ; cdm:work_date_document ?day . "
             "OPTIONAL { ?c cmr:lastModificationDate ?modified } OPTIONAL { ?x owl:annotatedSource ?c ; owl:annotatedTarget ?a ; "
             "owl:annotatedProperty cdm:case-law_interpretes_resource_legal ; ann:reference_to_modified_location ?place } }")
    answer = run.json(f"{CELLAR}/webapi/rdf/sparql?" + urllib.parse.urlencode({"query": query, "format": "application/sparql-results+json"}),
                      "application/sparql-results+json")
    result = {}
    try:
        for row in answer["results"]["bindings"]:
            celex = row["celex"]["value"]
            if not re.fullmatch(r"6\d{4}[CT][JO]\d{4}", celex):  # Berichtigungen und Gutachten
                continue
            entry = result.setdefault(celex, {"ecli": row["ecli"]["value"], "decided_on": row["day"]["value"][:10], "states": set(), "places": set()})
            entry["states"].add(row.get("modified", {}).get("value", ""))
            entry["places"].add((row["act"]["value"].rsplit("/", 1)[1], row.get("place", {}).get("value", "")))
    except (KeyError, TypeError):
        raise formats.FormatError("Das Verzeichnis der Entscheidungen ist nicht lesbar.") from None
    if not result:
        raise formats.FormatError("Das Verzeichnis der Entscheidungen ist leer.")
    return result


def import_eu(run):
    stored, directory = legal_store.stored_decisions("eu"), _eu_directory(run)
    run.found = len(directory)

    def due(celex, entry):
        state, version, readable = stored.get(celex, ("", "", False))
        return not readable or version != decisions.VERSION or state != max(entry["states"])

    def work(item):
        celex, entry = item
        url = f"{CELLAR}/resource/celex/{celex}"
        try:
            content = run.get(url, "application/xhtml+xml, text/html;q=0.9")
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            content = None  # Kein deutscher Text, wird bei jedem Lauf erneut versucht.
        return {"decision_id": celex, "decision": decisions.eu_decision(content, celex, entry["ecli"], entry["decided_on"], entry["places"]),
                "url": f"https://eur-lex.europa.eu/legal-content/DE/TXT/?uri=CELEX:{celex}", "state": max(entry["states"])}
    run.each([item for item in sorted(directory.items()) if due(*item)], work)


IMPORTS = {"ris": import_ris, "eu": import_eu}


def import_decisions(source):
    """Liefert den Lauf mit Ergebnis ``complete``, ``partial`` oder ``failed``."""
    run, error = Run(source), None
    try:
        IMPORTS[source](run)
    except ERRORS as caught:
        error = caught
    run.result = run.finish(error)
    return run


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.jobs.legal_decisions", description="Ruft Entscheidungen ab und ordnet sie Vorschriften zu.")
    parser.add_argument("sources", nargs="*", metavar="QUELLE", help="ris (Bundesgerichte), eu (Gerichtshof der EU), ohne Angabe beide")
    chosen = parser.parse_args(argv).sources or list(IMPORTS)
    if unknown := set(chosen) - set(IMPORTS):
        parser.error("Unbekannte Quelle: " + ", ".join(sorted(unknown)))
    names, labels, ok = {"ris": "Bundesgerichte", "eu": "Gerichtshof der EU"}, {"complete": "vollständig", "partial": "mit Fehlern", "failed": "gescheitert"}, True
    analysed = legal_store.analyse_pending(clock.utc_now())
    if analysed:
        print(f"{analysed} gespeicherte Entscheidungen neu ausgewertet")
    for source in chosen:
        print(f"{names[source]}:", flush=True)
        run = import_decisions(source)
        ok &= run.result == "complete"
        print(f"  {labels[run.result]}, {run.found} gefunden, {run.counts['new']} neu, {run.counts['changed']} geändert, {run.counts['withdrawn']} zurückgezogen, "
              f"{len(run.errors)} Fehler", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
