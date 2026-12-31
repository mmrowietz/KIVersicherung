"""Post lesen im Hintergrund: Eine KI ordnet Nachrichten ein und benennt Fristen in Schreiben.

Das Ergebnis ergänzt nur Hinweise und Vorschläge. Eine Störung endet als gescheiterter Lauf, Postfach und Verfahren arbeiten ohne sie weiter.
"""
import threading
import time
from dataclasses import dataclass
from types import ModuleType

from ..database import letter_store, oversight_store, triage_store
from ..modules.ai.contract import ModelSettings, ModelUnavailable
from ..modules.ai.measurement import ATTEMPTS
from ..modules.customers import triage
from ..modules.disputes import letters
from ..modules.oversight.register import LETTER_READING, MESSAGE_TRIAGE
from . import model_choices
from .locks import alone
from .models import gateway

PAUSE_SECONDS = 60
LOCK = "readings.lock"
_WAKE, _HALT = threading.Event(), threading.Event()


@dataclass(frozen=True)
class Task:
    process: str
    name: str
    rules: ModuleType  # Fachmodul mit ``AI_RULESET`` und ``request``
    store: ModuleType  # Transaktionen mit ``start``, ``next_run`` und ``finish``


TASKS = {triage.APPLICATION: Task(MESSAGE_TRIAGE, "Nachrichten einordnen", triage, triage_store),
         letters.APPLICATION: Task(LETTER_READING, "Schreiben auslesen", letters, letter_store)}


def _ready(application):
    """Zugeordnetes Modell und der Grund, aus dem gerade keines liest."""
    task = TASKS[application]
    model, hint = model_choices.working(application)
    if not hint and not oversight_store.may_run(task.process, task.rules.AI_RULESET):
        hint = f"Der Ablauf {task.name} ist unter Automatik angehalten oder noch nicht freigegeben."
    return model, hint


def status():
    """Je Anwendung, ob ein Lauf beginnen kann, und sonst der Grund."""
    result = {}
    for application in TASKS:
        model, hint = _ready(application)
        result[application] = {"ready": not hint, "hint": hint, "model": model.label if model else ""}
    return result


def start(application, subject, invented, actor):
    """Merkt einen Lauf vor und weckt den Hintergrundlauf."""
    model, hint = _ready(application)
    if hint:
        raise ValueError(hint)
    result = TASKS[application].store.start(subject, invented, actor, model.label)
    _WAKE.set()
    return result


def _ask(application, model, request):
    """Fragt höchstens zweimal. Liefert das geprüfte Ergebnis oder ``None`` und den letzten Grund der Ablehnung."""
    channel, problem = gateway.channel(application, model_choices.adapter(model)), ""
    for _ in range(ATTEMPTS):
        try:
            answer = channel.ask(model, request)
        except ValueError:
            problem = "Die Antwort war kein lesbares JSON."
            continue
        try:
            return request.read(answer.content), ""
        except ValueError as error:
            problem = "Die Antwort entsprach nicht den Vorgaben."  # Der genaue Grund könnte Text aus der Post enthalten.
            request = request.again(answer.content, (str(error),))
    return None, problem


def _work(application, run, model):
    task, started = TASKS[application], time.monotonic()
    found, outcome, detail = None, "failed", run["problem"]
    if not detail:
        try:
            found, detail = _ask(application, model, task.rules.request(run["input"]))
            outcome = "rejected_output" if detail else "completed"
        except ModelUnavailable as error:
            detail = str(error)
        except Exception as error:  # Der Text der Ausnahme könnte Angaben aus der Post enthalten.
            detail = f"Unerwarteter Fehler: {type(error).__name__}"
    task.store.finish(run["id"], outcome, model.label, round((time.monotonic() - started) * 1000), detail, found)
    return outcome


def run_pending():
    """Arbeitet wartende Läufe ab. Ohne arbeitsfähiges Modell oder bei angehaltenem Ablauf warten sie. Liefert die Ergebnisse."""
    results = []
    with alone(LOCK) as free:
        for application, task in TASKS.items() if free else ():
            while not _HALT.is_set() and (run := task.store.next_run()):
                model, hint = _ready(application)
                if hint:
                    break
                gateway.channel(application, model_choices.adapter(model)).check(model)
                results.append(_work(application, run, model))
    return results


def _loop():
    told = ""
    while not _HALT.is_set():
        _WAKE.clear()
        try:
            run_pending()
            told = ""
        except Exception as error:  # Der Server bleibt erreichbar, der nächste Versuch folgt nach der Pause.
            text = str(error) if isinstance(error, (ModelSettings, ModelUnavailable)) else type(error).__name__
            if text != told:
                print(f"Post lesen: {text}", flush=True)
            told = text
        _WAKE.wait(PAUSE_SECONDS)


def start_background():
    """Startet den Lauf im Server. Liefert die Funktion zum Beenden."""
    _HALT.clear()
    threading.Thread(target=_loop, name="readings", daemon=True).start()

    def stop():
        _HALT.set()
        _WAKE.set()
    return stop
