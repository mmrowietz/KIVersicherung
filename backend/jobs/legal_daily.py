"""Tägliche Aktualisierung aller Rechtsquellen: python3 -m backend.jobs.legal_daily [Abruf …]

Jeder Anbieter läuft in einem eigenen Thread, damit eine gestörte oder langsame Quelle die anderen nicht aufhält. Der Vertragslauf in
``daily.py`` ist davon getrennt. ``KIV_LEGAL_UPDATES=0`` schaltet den automatischen Abruf im Server ab.
"""
import argparse
import os
import threading

from ..database import clock, legal_store, oversight_store
from ..modules.law_compliance_reporting.legal import updates
from ..modules.law_compliance_reporting.legal.updates import FEEDS
from ..modules.oversight.register import LEGAL
from . import legal_decisions, legal_import, legal_opinions, legal_positions, locks
from .legal_web import HALT, Halted

CHECK_SECONDS = 3600
IMPORTS = {"gii": legal_import.import_acts, "eu_acts": legal_import.import_acts, "ris": legal_decisions.import_decisions, "eu": legal_decisions.import_decisions,
           "nrw": legal_decisions.import_decisions, "dsk": legal_positions.import_positions, "edsa": legal_positions.import_positions,
           "bafin": legal_positions.import_positions, "eiopa": legal_positions.import_positions}
LABELS = {"complete": "vollständig", "partial": "unvollständig", "failed": "gescheitert", "busy": "nicht gestartet"}
ORDER_LABELS = {"waiting": "Wartet", "running": "Läuft", "complete": "Vollständig", "partial": "Unvollständig", "failed": "Gescheitert",
                "busy": "Nicht gestartet, beim Anbieter lief schon ein Abruf", "interrupted": "Abgebrochen"}


_GUARD = threading.Lock()
_ACTIVE = {}  # Abrufe dieses Prozesses: ``waiting`` oder ``running`` und die Nummer des Auftrags


class AlreadyRunning(ValueError):
    pass


def active():
    """Zustand und Auftrag je Abruf, den dieser Prozess gerade bearbeitet."""
    with _GUARD:
        return dict(_ACTIVE)


def orders():
    """Aufträge mit dem Stand je Abruf. Ohne Ergebnis und ohne laufende Arbeit endete der Prozess vorher."""
    before = active()
    found = legal_store.run_orders()
    working = [*before.items(), *active().items()]  # Zweimal gelesen, weil ein Abruf dazwischen beginnen oder enden kann
    for order in found:
        states = {feed: state for feed, (state, number) in working if number == order["id"]}
        for feed in order["feeds"]:
            code = feed["result"] or feed["outcome"] or states.get(feed["id"], "interrupted")
            feed["state"] = {"code": code, "label": ORDER_LABELS[code]}
    return found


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


def _analyse():
    """Nach einer Programmänderung gespeicherte Texte neu auswerten."""
    try:
        legal_store.analyse_pending(clock.utc_now())
        legal_store.analyse_pending_positions(clock.utc_now())
    except Exception as error:
        print(f"Rechtsquellen: Auswertung fehlgeschlagen: {type(error).__name__}: {error}", flush=True)


def _reserve(feeds):
    """Merkt die Abrufe vor. Liefert die Abrufe, deren Anbieter in diesem Prozess schon beschäftigt ist. ``_GUARD`` ist gesperrt."""
    working = {FEEDS[feed].source for feed in _ACTIVE}
    busy = [feed for feed in feeds if FEEDS[feed].source in working]
    _ACTIVE.update({feed: ("waiting", None) for feed in feeds if feed not in busy})
    return busy


def _release(feed):
    with _GUARD:
        _ACTIVE.pop(feed, None)


def run_feeds(feeds, report=lambda result: None):
    """Führt die Abrufe aus, je Anbieter nacheinander, verschiedene Anbieter nebeneinander. Beschäftigte Anbieter fallen aus."""
    with _GUARD:
        busy = _reserve(feeds)
    for feed in busy:
        report(_busy(feed))
    return [_busy(feed) for feed in busy] + _run([feed for feed in feeds if feed not in busy], report)


def _busy(feed):
    return {"feed": feed, "result": "busy", "detail": "Bei diesem Anbieter läuft schon ein Abruf."}


def start_order(feeds, actor):
    """Startet Abrufe im Hintergrund und liefert die Nummer des Auftrags. Läuft einer der Anbieter schon, startet keiner."""
    with _GUARD:
        busy = _reserve(feeds)
        try:
            if busy:
                raise AlreadyRunning(f"{', '.join(FEEDS[feed].label for feed in busy)}: Beim selben Anbieter läuft schon ein Abruf.")
            order = legal_store.order_runs(feeds, actor, clock.utc_now())
            _ACTIVE.update({feed: ("waiting", order) for feed in feeds})
        except BaseException:
            for feed in set(feeds) - set(busy):
                _ACTIVE.pop(feed, None)
            raise
    threading.Thread(target=_work, args=(feeds, order), name=f"legal-order-{order}", daemon=True).start()
    return order


def _work(feeds, order):
    _run(feeds, _report, order)
    legal_opinions.run()  # Ein neuer Rechtsakt kann ein wartendes Gutachten belegen


def _run(feeds, report, order=None):
    try:
        _analyse()
        return _fetch(feeds, report, order)
    finally:
        for feed in feeds:
            _release(feed)


def _fetch(feeds, report, order):
    providers, results = {}, []
    for feed in feeds:
        providers.setdefault(FEEDS[feed].source, []).append(feed)

    def one(feed):
        with _GUARD:
            _ACTIVE[feed] = ("running", order)
        try:
            with locks.provider(FEEDS[feed].source):
                result = run_feed(feed)
                if result and order:
                    legal_store.finish_run_order(order, feed, clock.utc_now())
        except locks.Busy:
            result = _busy(feed)
            if order:
                legal_store.finish_run_order(order, feed, clock.utc_now(), busy=True)
        finally:
            _release(feed)
        if result:
            results.append(result)
            report(result)

    def work(chosen):
        for feed in chosen:
            one(feed)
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
    """Abrufe, die heute noch fehlen. Beschäftigte Anbieter prüft der nächste Durchgang wieder."""
    if not oversight_store.may_run(LEGAL, updates.RULESET):
        return []
    if feeds := legal_store.due_feeds(clock.utc_now()):
        return run_feeds(feeds, report)
    _analyse()
    return []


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
            legal_opinions.run()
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
