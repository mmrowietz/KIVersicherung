"""Schadenauswertung im Hintergrund: befragt je Teilschaden die Modelle, die für beide Aufgaben gemessen, freigegeben und zugeordnet sind.

Der Lauf speichert nur Vorschläge. Eine Störung endet als gescheiterter Lauf und lässt den Schaden unberührt.
"""
import threading
import time

from ..database import claim_analysis_store, oversight_store
from ..modules.ai.contract import ModelSettings, ModelUnavailable
from ..modules.ai.measurement import ATTEMPTS
from ..modules.claims import analysis
from ..modules.oversight.register import CLAIM_ANALYSIS
from . import model_choices
from .locks import alone
from .models import gateway

PAUSE_SECONDS = 60
LOCK = "claim-analysis.lock"
APPLICATIONS = (analysis.EXTRACTION, analysis.COVERAGE)
_WAKE, _HALT = threading.Event(), threading.Event()


def _models():
    """Modelle beider Aufgaben und der erste Grund, aus dem eines nicht arbeiten darf."""
    found = [model_choices.working(application) for application in APPLICATIONS]
    return [model for model, _ in found], next((hint for _, hint in found if hint), "")


def status():
    """Ob eine Auswertung beginnen kann, und sonst der Grund."""
    models, hint = _models()
    if not hint and not oversight_store.may_run(CLAIM_ANALYSIS, analysis.RULESET):
        hint = "Der Ablauf Schadenauswertung ist unter Automatik angehalten oder noch nicht freigegeben."
    return {"ready": not hint, "hint": hint, "models": [model.label if model else "" for model in models]}


def start(claim_id, invented, actor):
    """Merkt eine Auswertung vor und weckt den Lauf."""
    found = status()
    if not found["ready"]:
        raise ValueError(found["hint"])
    claim_analysis_store.start(claim_id, invented, actor, found["models"])
    _WAKE.set()


def _ask(application, model, request, lenient=None):
    """Fragt höchstens zweimal. ``lenient`` wertet die letzte Antwort nachsichtig aus. ``None``: keine verwertbare Antwort."""
    channel = gateway.channel(application, model_choices.adapter(model))
    for attempt in range(1, ATTEMPTS + 1):
        try:
            answer = channel.ask(model, request)
        except ValueError:
            continue
        try:
            return request.read(answer.content)
        except ValueError as error:
            if lenient and attempt == ATTEMPTS:
                try:
                    return lenient(answer.content)
                except ValueError:
                    return None
            request = request.again(answer.content, (str(error),))
    return None


def _evaluate(data, models):
    """Vorschläge je Teilschaden und die Stellen, an denen etwas fehlt."""
    findings, gaps = {}, []
    for item in data["items"]:
        name, dropped = f"Teilschaden Nr. {item['position']}", []
        sources = {source["code"]: source for source in data["sources"] if source["code"] in item["sources"]}

        def lenient(answer):
            found, count = analysis.read_features(answer, sources, strict=False)
            dropped.append(count)
            return found
        features = _ask(analysis.EXTRACTION, models[0], analysis.extraction_request(data, item), lenient)
        if features is None:
            gaps.append(f"{name}: keine verwertbaren Merkmale")
        elif dropped:
            gaps.append(f"{name}: {dropped[0]} Merkmale ohne gültigen Beleg entfallen")
        opinion = _ask(analysis.COVERAGE, models[1], analysis.coverage_request(data, item, analysis.stated(features or [])))
        if opinion is None:
            gaps.append(f"{name}: keine verwertbare Einschätzung")
        findings[item["id"]] = [*(features or []), *([opinion] if opinion else [])]
    return findings, gaps


def _work(run, models):
    labels, started = [model.label for model in models], time.monotonic()
    findings, detail = None, run["problem"]
    if detail:
        outcome = "failed"
    else:
        try:
            findings, gaps = _evaluate(run["input"], models)
            outcome, detail = "completed" if not gaps else "partial" if any(findings.values()) else "rejected_output", "; ".join(gaps)
        except ModelUnavailable as error:
            outcome, detail = "failed", str(error)
        except Exception as error:  # Der Text der Ausnahme könnte Angaben des Kunden enthalten.
            outcome, detail = "failed", f"Unerwarteter Fehler: {type(error).__name__}"
    claim_analysis_store.finish(run["id"], outcome, labels, round((time.monotonic() - started) * 1000), detail, findings)
    return outcome


def run_pending():
    """Arbeitet wartende Läufe ab. Ohne arbeitsfähiges Modell oder bei angehaltenem Ablauf warten sie. Liefert die Ergebnisse."""
    results = []
    with alone(LOCK) as free:
        while free and not _HALT.is_set() and (run := claim_analysis_store.next_run()):
            models, hint = _models()
            if hint or not oversight_store.may_run(CLAIM_ANALYSIS, analysis.RULESET):
                break
            for application, model in zip(APPLICATIONS, models):
                gateway.channel(application, model_choices.adapter(model)).check(model)
            results.append(_work(run, models))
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
                print(f"Schadenauswertung: {text}", flush=True)
            told = text
        _WAKE.wait(PAUSE_SECONDS)


def start_background():
    """Startet den Lauf im Server. Liefert die Funktion zum Beenden."""
    _HALT.clear()
    threading.Thread(target=_loop, name="claim-analysis", daemon=True).start()

    def stop():
        _HALT.set()
        _WAKE.set()
    return stop
