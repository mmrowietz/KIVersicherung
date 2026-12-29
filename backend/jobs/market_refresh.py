"""Regelmäßiger Abruf freigegebener Marktquellen im Server: Verzeichnis wöchentlich, Produktseiten monatlich.

Je Durchgang holt er höchstens eine Adresse je Quelle. ``KIV_MARKET_UPDATES=0`` schaltet ihn ab. Ohne freigegebene Quelle geschieht nichts.
"""
import os
import threading

from ..database import market_store, oversight_store
from ..modules.oversight.register import MARKET
from . import market_fetch, market_register, rulesets

CHECK_SECONDS = 3600
ACTOR = "Regelmäßiger Abruf"


def enabled():
    return os.environ.get("KIV_MARKET_UPDATES", "1") != "0"


def released():
    return oversight_store.may_run(MARKET, rulesets.current()[MARKET])


def run_due(load=market_fetch.load, load_register=market_register.load):
    """Ein Fehler betrifft nur seine Quelle."""
    results = []
    for item in market_store.due() if released() else ():
        try:
            outcome = market_register.fetch(ACTOR, load_register)["outcome"] if item["register"] else market_fetch.fetch(item["source_id"], item["url"], ACTOR, load)
        except Exception as error:  # Die übrigen Quellen folgen trotzdem.
            outcome = f"{type(error).__name__}: {error}"
        results.append(item | {"outcome": outcome})
    return results


def _loop(stop):
    while not stop.is_set():
        try:
            if released():
                market_store.scan_tariffs()  # Nach einer Regeländerung auch gespeicherte Inhalte
            for result in run_due():
                print(f"Marktquelle {result['source_id']}: {result['outcome']}", flush=True)
        except Exception as error:  # Der Server bleibt erreichbar, der nächste Versuch folgt nach der Pause.
            print(f"Marktquellen: Abruf fehlgeschlagen: {type(error).__name__}: {error}", flush=True)
        stop.wait(CHECK_SECONDS)


def start_background():
    stop = threading.Event()
    if enabled():
        threading.Thread(target=_loop, args=(stop,), name="market-refresh", daemon=True).start()
    return stop.set
