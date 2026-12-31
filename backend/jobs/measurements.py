"""Messung eines Modells für eine Anwendung an ihrem Fallbestand (E56). Danach kann es die Rolle freigeben, die das Verzeichnis nennt.

Eine Messung startet aus der Webapp oder als Befehl, nie von selbst. Jede Antwort wird sofort gespeichert, eine unterbrochene Messung geht
beim nächsten Start weiter. Schalter und Monatsbudget gelten wie für jede Anfrage, dazu die Kostengrenze des Starts.
"""
import threading

from ..database import clock, measurement_store
from ..modules.ai import measurement
from ..modules.ai.contract import ModelSettings, ModelUnavailable, cost
from ..modules.ai.register import APPLICATIONS, PATHS
from ..modules.law_compliance_reporting.legal import benchmark
from . import case_sets
from .locks import alone
from .model_choices import adapter, candidates
from .models import external, gateway, own_server

LOCK = "model-measurement.lock"
HIGHEST_COST = 1000.0
BUSY = "Es läuft schon eine Messung."
CHANGED = "Regeln oder Fallbestand haben sich während der Messung geändert. Bitte neu messen."
_STARTING = set()  # Starts, deren Thread die Sperre noch nicht hält


def _check(model, access):
    gateway.channel("legal-model-check", access).check(model)


def create(application, path, name, max_cost, actor):
    """Legt den Start einer Messung an. Scheitert, bevor etwas gesendet wird."""
    if not all(isinstance(value, str) for value in (application, path, name)) or application not in case_sets.APPLICATIONS:
        raise ValueError("Bitte Anwendung und Modell aus der Liste wählen.")
    if isinstance(max_cost, bool) or not isinstance(max_cost, (int, float)) or not 0 <= max_cost <= HIGHEST_COST:
        raise ValueError(f"Bitte eine Kostengrenze von 0 bis {HIGHEST_COST:.0f} US-Dollar angeben.")
    model = next((item for item in candidates() if (item.path, item.label) == (path, name)), None)
    if model is None:
        raise ValueError("Dieses Modell ist nicht eingerichtet.")
    if model.prices and not max_cost:
        raise ValueError("Externe Modelle brauchen eine Kostengrenze über 0 US-Dollar.")
    with alone(LOCK) as free:
        if not free or _STARTING:
            raise ValueError(BUSY)
    try:
        _check(model, adapter(model, max_cost))
    except (ModelSettings, ModelUnavailable) as error:
        raise ValueError(str(error)) from None
    return _begin(application, model, max_cost, actor)


def _begin(application, model, max_cost, actor):
    return measurement_store.begin(application, model.path, model.label, case_sets.basis(application), len(case_sets.cases(application, model)), max_cost, actor, clock.utc_now())


def _answer(channel, model, case):
    """Fragt höchstens zweimal, wie der Agent bei seiner Arbeit."""
    request, result, invented, spent = case.request, None, 0, [0, 0, 0]
    for attempt in range(1, measurement.ATTEMPTS + 1):
        try:
            answer = channel.ask(model, request)
        except ValueError as error:
            spent = [total + value for total, value in zip(spent, getattr(error, "usage", (0, 0, 0)))]
            continue
        spent = [total + value for total, value in zip(spent, answer.usage)]
        try:
            result = case.read(answer.content)
            break
        except ValueError as error:
            invented += isinstance(error, measurement.Invented)
            request = request.again(answer.content, (str(error),))
    return {"case_id": case.id, "expected": case.expected, "careful": case.careful, "unchecked": case.unchecked, "result": result, "attempts": attempt, "invented": invented} | dict(
        zip(("prompt_tokens", "completion_tokens", "milliseconds"), spent))


def _told(answer):
    name = lambda value: "nichts Verwertbares" if value is None else value or "keine Aussage"
    right = "richtig" if answer["result"] == answer["expected"] else f"erwartet {name(answer['expected'])}, erhalten {name(answer['result'])}"
    return f"  {answer['case_id']}: {right}{', mit erfundener Angabe' if answer['invented'] else ''}"


def _work(start, model, access, report):
    """Beantwortet die offenen Fälle und speichert das Ergebnis. Liefert, ob die Messung bestanden ist, und die Kennzahlen."""
    found = measurement_store.details(start)
    application, basis = found["application"], measurement.Basis(found["ruleset"], found["cases"], found["rules"])
    cases, answers = case_sets.cases(application, model), {item["case_id"]: item for item in found["answers"]}
    if case_sets.basis(application) != basis:
        raise ValueError(CHANGED)
    channel = gateway.channel("legal-model-check", access)
    for case in cases:
        if case.id not in answers:
            answers[case.id] = _answer(channel, model, case)
            measurement_store.add_answer(found["id"], answers[case.id], clock.utc_now())
        report(_told(answers[case.id]))
    rows = list(answers.values())
    passed, figures = measurement.judge(rows)
    figures |= {name: sum(row[name] for row in rows) for name in ("prompt_tokens", "completion_tokens", "milliseconds")}
    if model.prices:
        figures["cost_usd"] = cost(model.prices, figures["prompt_tokens"], figures["completion_tokens"])
    measurement_store.finish(start, "passed" if passed else "failed", clock.utc_now(), figures=figures)
    return passed, figures


def _guarded(start, model, access, report):
    """Hält auch einen Abbruch fest, damit die Messung fortgesetzt werden kann."""
    try:
        return _work(start, model, access, report)
    except BaseException as error:
        text = str(error) if isinstance(error, (ModelUnavailable, ValueError)) else type(error).__name__
        measurement_store.finish(start, "interrupted", clock.utc_now(), detail=text)
        raise


def measure(application, model, access=None, *, actor, limit=0.0, report=lambda text: None):
    """Misst sofort, für die Befehle. ``access`` teilt eine Kostengrenze zwischen mehreren Messungen."""
    access = access or adapter(model, limit)
    _check(model, access)
    with alone(LOCK) as free:
        if not free:
            raise ValueError(BUSY)
        return _guarded(_begin(application, model, limit, actor), model, access, report)


def execute(start):
    """Arbeitet einen angelegten Start ab."""
    with alone(LOCK) as free:
        _STARTING.discard(start)
        if not free:
            measurement_store.finish(start, "interrupted", clock.utc_now(), detail=BUSY)
            return
        try:
            found = measurement_store.details(start)
            model = next((item for item in candidates() if (item.path, item.label) == (found["path"], found["model"])), None)
            if model is None:
                measurement_store.finish(start, "interrupted", clock.utc_now(), detail="Das Modell ist nicht mehr eingerichtet.")
                return
            _guarded(start, model, adapter(model, found["max_cost_usd"]), lambda text: None)
        except Exception as error:  # Der Grund steht in der Messung.
            print(f"Messung {start}: {type(error).__name__}", flush=True)


def begin(start):
    """Messung im Hintergrund."""
    _STARTING.add(start)
    threading.Thread(target=execute, args=(start,), name="model-measurement", daemon=True).start()


def overview():
    """Je Anwendung Fallbestand, Schwellen, Modelle mit Stand der Messung und Freigabe."""
    with alone(LOCK) as free:
        idle = free and not _STARTING
    result, models = [], {(model.path, model.label): model for model in candidates()}
    for number in case_sets.APPLICATIONS:
        basis, application = case_sets.basis(number), APPLICATIONS[number]
        found, states, rows = measurement_store.measurements(number, basis), measurement_store.releases(number, basis), []
        for item in found:
            if item["result"] == "running" and idle:
                item |= {"result": "interrupted", "detail": "Die Messung wurde beendet, etwa durch einen Neustart."}
            item["result_label"] = measurement.RESULTS[item["result"]]
        for key in dict.fromkeys((*models, *states)):
            mine, state = [item for item in found if (item["path"], item["model"]) == key], states.get(key, {"id": "none", "label": measurement.STATES["none"]})
            finished = next((item for item in mine if item["result"] in ("passed", "failed")), None)
            rows.append({"path": key[0], "path_name": PATHS[key[0]].name if key[0] in PATHS else key[0], "model": key[1], "configured": key in models, "state": state,
                         "newest": mine[0] if mine else None, "finished": finished, "count": len(mine),
                         "releasable": bool(finished) and finished["result"] == "passed" and mine[0] is finished and state["id"] != "released"})
        cases = case_sets.cases(number)
        result.append({"id": number, "name": application.name, "area": case_sets.AREAS.get(number), "release_role": application.release_role, "basis": {"ruleset": basis.ruleset, "cases": basis.cases, "rules": basis.rules},
                       "former": measurement_store.former(number, basis), "models": rows, "cases": len(cases), "unchecked": sum(case.unchecked for case in cases)})
    return {"applications": result, "limits": measurement.LIMITS, "busy": not idle}


def rankings():
    """Rangliste je Anwendung mit dem besten Modell eines Anbieters als Maßstab."""
    return {number: benchmark.ranking(measurement_store.compared(number, case_sets.basis(number), external.PROVIDERS)) for number in case_sets.APPLICATIONS}


def choices():
    """Eingerichtete Modelle mit dem Grund, aus dem sie gerade nicht messbar sind."""
    result = []
    for model in candidates():
        own = model.path in own_server.PLACES
        result.append({"path": model.path, "model": model.label, "path_name": PATHS[model.path].name, "priced": bool(model.prices),
                       "obstacle": gateway.blocked(model) or ("" if own else external.missing(external.PROVIDERS[model.provider]))})
    return result
