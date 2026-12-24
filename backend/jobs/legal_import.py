"""Abruf der Rechtsakte aus dem Quellenregister: python3 -m backend.jobs.legal_import [Kürzel …]

Urteile holt ``legal_decisions``.
"""
import argparse
import json
import re
import urllib.parse
from datetime import date

from ..database import clock, legal_store
from ..modules.law_compliance_reporting.legal import formats
from ..modules.law_compliance_reporting.legal.register import ACTS, act
from .legal_web import ERRORS, fetch

CURRENT = "geltend"  # Der Anbieter führt nur die geltende Fassung, ohne eigene Kennung.


def _eu_versions(reference, today):
    """Heute geltende konsolidierte Fassung und alle bereits veröffentlichten künftigen."""
    query = ("PREFIX cdm: <http://publications.europa.eu/ontology/cdm#> SELECT DISTINCT ?celex WHERE { "
             f'?w cdm:resource_legal_id_celex ?celex . FILTER(STRSTARTS(STR(?celex), "{reference}-")) }}')
    url = "https://publications.europa.eu/webapi/rdf/sparql?" + urllib.parse.urlencode({"query": query, "format": "application/sparql-results+json"})
    try:
        rows = json.loads(fetch(url, accept="application/sparql-results+json").content)["results"]["bindings"]
        found = [re.fullmatch(re.escape(reference) + r"-(\d{4})(\d{2})(\d{2})", row["celex"]["value"]) for row in rows]
        days = {date(*map(int, item.groups())).isoformat(): item[0] for item in found if item}
    except (ValueError, KeyError, TypeError):
        raise formats.FormatError("Das Verzeichnis der Fassungen ist nicht lesbar.") from None
    past = [day for day in days if day <= today]
    if not past:
        raise formats.FormatError("Zu diesem Rechtsakt gibt es keine geltende konsolidierte Fassung.")
    return [(days[day], day) for day in sorted(days) if day >= max(past)]


def _import_version(item, source_version, valid_from, basis, url, parse, accept="*/*"):
    started = clock.utc_now()
    try:
        response = fetch(url, legal_store.known_etag(item.id, source_version, formats.VERSION), accept)
        details = {"started": started, "etag": response.etag, "format_version": formats.VERSION}
        if response.content is None:
            legal_store.record_unchanged(item, source_version, now=clock.utc_now(), **details)
            return "unchanged"
        return legal_store.record_success(item, source_version, parse(response.content), valid_from=valid_from, basis=basis, url=url,
                                          now=clock.utc_now(), **details)
    except ERRORS as error:
        return _failed(item, source_version, started, error)


def _failed(item, source_version, started, error):
    legal_store.record_failure(item, source_version, f"{type(error).__name__}: {error}"[:500], started=started, now=clock.utc_now(),
                               format_version=formats.VERSION)
    return "failed"


def import_act(item, today=None):
    """Liefert je Fassung ``new``, ``unchanged`` oder ``failed``."""
    today = today or clock.utc_now()[:10]
    if item.source == "gii":
        url = f"https://www.gesetze-im-internet.de/{item.reference}/xml.zip"
        return [_import_version(item, CURRENT, today, "observed", url, lambda content: formats.german_law(content, item.sections))]
    started = clock.utc_now()
    try:
        versions = _eu_versions(item.reference, today)
    except ERRORS as error:
        return [_failed(item, "", started, error)]
    return [_import_version(item, key, day, "source", "https://publications.europa.eu/resource/celex/" + key, formats.eu_act,
                            "application/xhtml+xml") for key, day in versions]


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.jobs.legal_import", description="Ruft Rechtsakte ab und speichert neue Fassungen.")
    parser.add_argument("acts", nargs="*", metavar="KÜRZEL", help="Nur diese Rechtsakte: " + ", ".join(ACTS))
    try:
        chosen = [act(name) for name in parser.parse_args(argv).acts] or list(ACTS.values())
    except ValueError as error:
        parser.error(str(error))
    labels, failed = {"new": "neue Fassung", "unchanged": "unverändert", "failed": "gescheitert"}, False
    for item in chosen:
        results = import_act(item)
        failed |= "failed" in results
        print(f"{item.abbreviation}: " + ", ".join(labels[result] for result in results), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
