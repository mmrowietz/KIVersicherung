"""Ein Lauf eines Abrufs mit vielen Dokumenten: Abrufgrenze, Zählung und Protokoll."""
import json
import threading
import urllib.error
from concurrent.futures import ThreadPoolExecutor

from ..database import clock, legal_store
from ..modules.law_compliance_reporting.legal import formats
from .legal_web import ERRORS, Pace, patient, unreachable


MAX_REJECTIONS = 3  # So viele Ablehnungen in Folge beenden einen Lauf.
MAX_UNREACHABLE = 10  # Ebenso so viele Störungen in Folge


class Stopped(formats.FormatError):
    """Nicht mehr abgerufen, weil der Anbieter ablehnt oder nicht erreichbar ist."""


def rejected(error):
    return isinstance(error, urllib.error.HTTPError) and error.code == 429


class Run:
    """Zählt Ergebnisse eines Laufs. Ein Fehler betrifft nur sein Dokument.

    ``save`` speichert ein Ergebnis und liefert ``new``, ``changed`` oder ``unchanged``.
    """

    def __init__(self, source, per_minute, fetch, save, workers=1, pause=30, attempts=3):
        self.source, self.pace, self.started = source, Pace(per_minute), clock.utc_now()
        self.fetch, self.save, self.workers = fetch, save, workers
        self.pause, self.attempts, self.rejections, self.failures = pause, attempts, 0, 0
        self.open, self._lock = 0, threading.Lock()  # Dokumente, die der nächste Lauf nachholen muss
        self.found, self.errors, self.counts = 0, [], {"new": 0, "changed": 0, "unchanged": 0, "withdrawn": 0}

    def get(self, url, accept="*/*", **options):
        try:
            content = patient(self.fetch, self.pace, url, accept=accept, pause=self.pause, attempts=self.attempts, **options).content
        except urllib.error.HTTPError as error:
            if rejected(error):
                self.rejections += 1
                self.pace.pause(self.pause)
            self.failures = self.failures + 1 if unreachable(error) else 0
            raise
        except ERRORS as error:
            self.failures += unreachable(error)
            raise
        self.rejections = self.failures = 0
        return content

    def leave_open(self, message, documents=1):
        with self._lock:
            self.errors.append(message)
            self.open += documents

    def json(self, url, accept="application/json"):
        try:
            return json.loads(self.get(url, accept))
        except ValueError:
            raise formats.FormatError("Die Antwort des Anbieters ist nicht lesbar.") from None

    def gather(self, items, work):
        """Ergebnisse nebeneinander laufender Abrufe. Ein Fehler beendet den Lauf, weil sonst Dokumente fehlen könnten."""
        with ThreadPoolExecutor(self.workers) as pool:
            return list(pool.map(work, items))

    def each(self, items, work):
        """Abruf und Zerlegung laufen nebeneinander, gespeichert wird nacheinander.

        Ein abgelehntes Dokument bleibt offen. Lehnt der Anbieter mehrere in Folge ab oder ist er nicht erreichbar, endet der Lauf. Der nächste holt sie nach.
        """
        def safe(item):
            if self.rejections >= MAX_REJECTIONS:
                return item, None, Stopped("Der Anbieter lehnt weitere Abrufe ab")
            if self.failures >= MAX_UNREACHABLE:
                return item, None, Stopped("Der Anbieter ist nicht erreichbar")
            try:
                return item, work(item), None
            except ERRORS as error:
                return item, None, error
        pool = ThreadPoolExecutor(self.workers)
        try:
            for index, (item, result, error) in enumerate(pool.map(safe, items), 1):
                if isinstance(error, Stopped):
                    left = len(items) - index + 1
                    self.leave_open(f"{error}, {left} Dokumente bleiben offen.", left)
                    break
                if error:
                    self.leave_open(f"{item[0] if isinstance(item, tuple) else item}: {type(error).__name__}: {error}")
                else:
                    self.counts[self.save(result, clock.utc_now())] += 1
                if index % 200 == 0:
                    print(f"  {index} von {len(items)}", flush=True)
        finally:
            pool.shutdown(cancel_futures=True)  # Bei einem Abbruch keine weiteren Abrufe

    def finish(self, error=None):
        result = "failed" if error else "partial" if self.errors else "complete"
        detail = f"{type(error).__name__}: {error}" if error else "; ".join(self.errors[-1:] + self.errors[:4] if len(self.errors) > 1 else self.errors)
        legal_store.record_run(self.source, started=self.started, now=clock.utc_now(), result=result, detail=detail[:1000], found=self.found,
                               added=self.counts["new"], changed=self.counts["changed"], withdrawn=self.counts["withdrawn"], failed=len(self.errors),
                               open_documents=None if error else self.open)
        return result
