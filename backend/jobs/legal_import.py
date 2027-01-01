"""Abruf der Rechtsakte aus dem Quellenregister: python3 -m backend.jobs.legal_import [Kürzel …]

Urteile holt ``legal_decisions``.
"""
import argparse
import hashlib
import json
import re
import urllib.parse
from datetime import date

from ..database import clock, legal_store
from ..modules.law_compliance_reporting.legal import formats, updates
from ..modules.law_compliance_reporting.legal.register import ACTS, act
from . import locks
from .legal_run import Run
from .legal_web import ERRORS, Pace, fetch, patient

CURRENT = "geltend"  # Der Anbieter führt nur die geltende Fassung, ohne eigene Kennung.
FEEDS = {"gii": "gii", "eu_acts": "eu"}  # Abruf und Anbieter
PER_MINUTE = updates.FEEDS["gii"].rate  # Für beide Abrufe gleich
_PACE = Pace(PER_MINUTE)
_SET_PACES = {}  # Je Abruf mit eigener Einstellung


def _pace(feed):
    if not (rate := legal_store.fetch_rate(feed)):
        return _PACE
    pace = _SET_PACES.setdefault(feed, Pace(rate))
    pace.limit(rate)
    return pace


def _get(pace, url, *args, **options):
    return patient(fetch, pace, url, *args, **options)


def _eu_versions(pace, reference, today, stored=None, original_from=""):
    """Heute geltende konsolidierte Fassung, alle bereits veröffentlichten künftigen und seit dem ersten Abruf versäumte.

    ``stored`` nennt die gespeicherten Fassungen mit ihrem Datum. Ohne sie bleiben frühere Fassungen außen vor.
    ``original_from`` ist das Inkrafttreten der Fassung im Amtsblatt. Sie gilt, bis eine spätere Änderung konsolidiert ist. Eine Konsolidierung
    vom Tag der Veröffentlichung enthält keine Änderung und ist oft nur angekündigt.
    """
    query = ("PREFIX cdm: <http://publications.europa.eu/ontology/cdm#> SELECT DISTINCT ?celex WHERE { "
             f'?w cdm:resource_legal_id_celex ?celex . FILTER(STRSTARTS(STR(?celex), "{reference}-")) }}')
    url = "https://publications.europa.eu/webapi/rdf/sparql?" + urllib.parse.urlencode({"query": query, "format": "application/sparql-results+json"})
    try:
        rows = json.loads(_get(pace, url, accept="application/sparql-results+json").content)["results"]["bindings"]
        found = [re.fullmatch(re.escape(reference) + r"-(\d{4})(\d{2})(\d{2})", row["celex"]["value"]) for row in rows]
        days = {date(*map(int, item.groups())).isoformat(): item[0] for item in found if item}
    except (ValueError, KeyError, TypeError):
        raise formats.FormatError("Das Verzeichnis der Fassungen ist nicht lesbar.") from None
    if original_from:
        days = {original_from: "3" + reference[1:]} | {day: key for day, key in days.items() if day > original_from}
    past = [day for day in days if day <= today]
    if not past:
        raise formats.FormatError("Zu diesem Rechtsakt gibt es keine geltende konsolidierte Fassung.")
    first = min(stored.values()) if stored else max(past)
    return [(days[day], day) for day in sorted(days) if day >= max(past) or (day > first and days[day] not in stored)]


def _format(item):
    """Kennung der Zerlegung. Ein geänderter Auszug wird neu gelesen, auch wenn die Quelle unverändert ist."""
    if not item.sections and item.annexes:
        return formats.VERSION
    return f"{formats.VERSION}+{hashlib.sha256(repr((item.sections, item.annexes)).encode()).hexdigest()[:8]}"


def _import_version(pace, item, source_version, valid_from, basis, url, parse, accept="*/*"):
    started, version = clock.utc_now(), _format(item)
    try:
        response = _get(pace, url, legal_store.known_etag(item.id, source_version, version), accept)
        details = {"started": started, "etag": response.etag, "format_version": version}
        if response.content is None:
            legal_store.record_unchanged(item, source_version, now=clock.utc_now(), **details)
            return "unchanged"
        return legal_store.record_success(item, source_version, parse(response.content), valid_from=valid_from, basis=basis, url=url,
                                          now=clock.utc_now(), **details)
    except ERRORS as error:
        return _failed(item, source_version, started, error)


def _failed(item, source_version, started, error):
    legal_store.record_failure(item, source_version, f"{type(error).__name__}: {error}"[:500], started=started, now=clock.utc_now(),
                               format_version=_format(item))
    return "failed"


def import_act(item, today=None):
    """Liefert je Fassung ``new``, ``unchanged`` oder ``failed``."""
    today = today or clock.today()
    pace = _pace(next(feed for feed, source in FEEDS.items() if source == item.source))
    if item.source == "gii":
        url = f"https://www.gesetze-im-internet.de/{item.reference}/xml.zip"
        return [_import_version(pace, item, CURRENT, today, "observed", url, lambda content: formats.german_law(content, item.sections))]
    started = clock.utc_now()
    try:
        versions = _eu_versions(pace, item.reference, today, legal_store.stored_act_versions(item.id), item.original_from)
    except ERRORS as error:
        return [_failed(item, "", started, error)]
    return [_import_version(pace, item, key, day, "source", "https://publications.europa.eu/resource/celex/" + key, lambda content: formats.eu_act(content, item.annexes),
                            "application/xhtml+xml") for key, day in versions]


def import_acts(feed):
    """Alle Rechtsakte eines Anbieters mit Protokoll. Liefert den Lauf mit Ergebnis ``complete``, ``partial`` oder ``failed``."""
    run, chosen = Run(feed, legal_store.fetch_rate(feed) or PER_MINUTE, fetch, None), [item for item in ACTS.values() if item.source == FEEDS[feed]]
    run.found = len(chosen)
    for item in chosen:
        known = bool(legal_store.stored_act_versions(item.id))
        results = import_act(item)
        run.counts["changed" if known else "new"] += results.count("new")
        run.counts["unchanged"] += results.count("unchanged")
        if failed := results.count("failed"):
            run.leave_open(f"{item.abbreviation}: {failed} von {len(results)} Abrufen gescheitert, der Grund steht beim Rechtsakt.")
    run.result = run.finish(formats.FormatError("Kein Rechtsakt war vollständig abrufbar.") if run.open == run.found else None)
    return run


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.jobs.legal_import", description="Ruft Rechtsakte ab und speichert neue Fassungen.")
    parser.add_argument("acts", nargs="*", metavar="KÜRZEL", help="Nur diese Rechtsakte: " + ", ".join(ACTS))
    try:
        chosen = [act(name) for name in parser.parse_args(argv).acts] or list(ACTS.values())
    except ValueError as error:
        parser.error(str(error))
    labels, failed = {"new": "neue Fassung", "unchanged": "unverändert", "failed": "gescheitert"}, False
    for item in chosen:
        try:
            with locks.provider(item.source):
                results = import_act(item)
        except locks.Busy as error:
            failed = True
            print(f"{item.abbreviation}: {error}", flush=True)
            continue
        failed |= "failed" in results
        print(f"{item.abbreviation}: " + ", ".join(labels[result] for result in results), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
