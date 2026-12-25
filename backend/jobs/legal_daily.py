"""Tägliche Aktualisierung aller Rechtsquellen: python3 -m backend.jobs.legal_daily [Abruf …]

Jeder Anbieter läuft in einem eigenen Thread, damit eine gestörte oder langsame Quelle die anderen nicht aufhält. Der Vertragslauf in
``daily.py`` ist davon getrennt. ``KIV_LEGAL_UPDATES=0`` schaltet den automatischen Abruf im Server ab.
"""
import argparse
import os
import threading

from ..database import clock, legal_store
from ..modules.law_compliance_reporting.legal.updates import FEEDS
from . import legal_decisions, legal_import, legal_positions
from .legal_web import HALT, Halted

CHECK_SECONDS = 3600
IMPORTS = {"gii": legal_import.import_acts, "eu_acts": legal_import.import_acts, "ris": legal_decisions.import_decisions, "eu": legal_decisions.import_decisions,
           "nrw": legal_decisions.import_decisions, "dsk": legal_positions.import_positions, "edsa": legal_positions.import_positions,
           "bafin": legal_positions.import_positions, "eiopa": legal_positions.import_positions}
LABELS = {"complete": "vollständig", "partial": "unvollständig", "failed": "gescheitert"}


def enabled():
    return os.environ.get("KIV_LEGAL_UPDATES", "1") != "0"


def run_feed(feed):
    """Ein Abruf mit Protokoll. Auch ein unerwarteter Fehler wird festgehalten und erreicht die übrigen nicht."""
    started = clock.utc_now()
    try:
        run = IMPORTS[feed](feed)
        return {"feed": feed, "result": run.result, "found": run.found, "failed": len(run.errors), "open": run.open} | run.counts
    except Halted:
        return None  # Der Server endet. Der nächste Start holt den Lauf nach.
    except Exception as error:
        result = {"feed": feed, "result": "failed", "detail": f"{type(error).__name__}: {error}"[:1000]}
        try:
            legal_store.record_run(feed, started=started, now=clock.utc_now(), result="failed", detail=result["detail"], found=0, added=0, changed=0,
                                   withdrawn=0, failed=1)
        except Exception as second:
            result["detail"] += f" (nicht protokolliert: {type(second).__name__}: {second})"
        return result


def run_feeds(feeds, report=lambda result: None):
    """Führt die Abrufe aus, je Anbieter nacheinander, verschiedene Anbieter nebeneinander."""
    try:  # Nach einer Programmänderung gespeicherte Texte zuerst neu auswerten
        legal_store.analyse_pending(clock.utc_now())
        legal_store.analyse_pending_positions(clock.utc_now())
    except Exception as error:
        print(f"Rechtsquellen: Auswertung fehlgeschlagen: {type(error).__name__}: {error}", flush=True)
    providers, results = {}, []
    for feed in feeds:
        providers.setdefault(FEEDS[feed].source, []).append(feed)

    def work(chosen):
        for feed in chosen:
            if result := run_feed(feed):
                results.append(result)
                report(result)
    threads = [threading.Thread(target=work, args=(chosen,), name=f"legal-{provider}", daemon=True) for provider, chosen in providers.items()]
    for thread in threads:
        thread.start()
    try:
        for thread in threads:
            thread.join()
    except KeyboardInterrupt:
        HALT.set()
        raise
    return results


def run_due(report=lambda result: None):
    feeds = legal_store.due_feeds(clock.utc_now())
    return run_feeds(feeds, report) if feeds else []


def summary(result):
    text = f"Rechtsquellen, {FEEDS[result['feed']].label}: {LABELS[result['result']]}"
    if "found" not in result:
        return f"{text}. {result['detail']}"
    return (f"{text}, {result['found']} gefunden, {result['new']} neu, {result['changed']} geändert, {result['withdrawn']} zurückgezogen, "
            f"{result['failed']} Fehler" + (f", {result['open']} Dokumente offen" if result["open"] else "") + ".")


def _report(result):
    print(summary(result), flush=True)


def _loop():
    while not HALT.is_set():
        try:
            run_due(_report)
        except Exception as error:  # Der Server bleibt erreichbar, der nächste Versuch folgt nach der Pause.
            print(f"Rechtsquellen: Aktualisierung fehlgeschlagen: {type(error).__name__}: {error}", flush=True)
        HALT.wait(CHECK_SECONDS)


def start_background():
    """Prüft beim Serverstart und danach stündlich, welche Abrufe heute noch fehlen. Liefert die Funktion zum Beenden."""
    HALT.clear()
    if enabled():
        print("Rechtsquellen werden täglich im Hintergrund abgeglichen, abschaltbar mit KIV_LEGAL_UPDATES=0.")
        threading.Thread(target=_loop, name="legal-updates", daemon=True).start()
    return HALT.set


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.jobs.legal_daily", description="Gleicht alle Rechtsquellen ab, auch wenn der Lauf heute schon stattfand.")
    parser.add_argument("feeds", nargs="*", metavar="ABRUF", help="Nur diese Abrufe: " + ", ".join(FEEDS))
    chosen = parser.parse_args(argv).feeds or list(FEEDS)
    if unknown := set(chosen) - set(FEEDS):
        parser.error("Unbekannter Abruf: " + ", ".join(sorted(unknown)))
    results = run_feeds(chosen, _report)
    return 0 if len(results) == len(set(chosen)) and all(result["result"] == "complete" for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
