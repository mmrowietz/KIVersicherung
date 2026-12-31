"""KI-Agent: bearbeitet Aufträge mit dem Modell, das für die Aufgabe gemessen, freigegeben und ihr zugeordnet ist, eigen oder extern.

``python3 -m backend.jobs.legal_agent`` bearbeitet wartende Aufträge, ``--measure`` misst das Modell des eigenen Servers. Im Server läuft
derselbe Ablauf im Hintergrund. Der Agent speichert nur Entwürfe. Freigeben können nur Menschen.
"""
import argparse
import threading
from dataclasses import replace

from ..database import clock, legal_store, oversight_store
from ..modules.ai.contract import ModelSettings, ModelUnavailable
from ..modules.ai.measurement import ATTEMPTS
from ..modules.ai.register import APPLICATIONS as REGISTERED
from ..modules.law_compliance_reporting.legal import agent, reviews
from ..modules.oversight.register import AGENT
from ..processes import review_subjects
from . import measurements, model_choices
from .locks import alone
from .models import gateway, own_server

PAUSE_SECONDS = 60
LOCK = "legal-agent.lock"
APPLICATIONS = {"review": "legal-review", "interpretation": "legal-interpretation"}  # Je Art des Auftrags, bestimmt die Datenklasse
_WAKE, _HALT = threading.Event(), threading.Event()
RESULTS = {"complete": "abgeschlossen", "partial": "mit offenen Punkten", "interrupted": "unterbrochen"}


def status(task=None):
    """Ob der Agent arbeiten darf, und sonst der Grund. Ohne ``task`` genügt es, wenn er eine Art von Auftrag bearbeiten darf."""
    found = [model_choices.working(APPLICATIONS[item]) for item in ([task] if task else APPLICATIONS)]
    ready = [model for model, hint in found if not hint]
    names = dict.fromkeys(model.label for model in ready or [model for model, _ in found if model])
    return {"model": ", ".join(names), "ready": bool(ready), "hint": "" if ready else found[0][1]}


def wake():
    """Ein neuer Auftrag wartet nicht bis zum nächsten Durchgang."""
    _WAKE.set()


class _Work:
    """Ein Lauf zu einem Auftrag. Jede Antwort wird sofort gespeichert, damit ein Abbruch nichts verliert."""

    def __init__(self, order, model):
        self.order, self.model, self.open = order, model, 0
        self.channel = gateway.channel(APPLICATIONS[order["task"]], model_choices.adapter(model))
        self.author = reviews.Author(agent.NAME, "agent", model.label, agent.RULESET)
        self.id = legal_store.start_agent_run(order["id"], model.label, clock.utc_now())

    def log(self, target, attempt, outcome, **more):
        legal_store.record_agent_answer(self.id, target, attempt, outcome, now=clock.utc_now(), **more)

    def ask(self, target, request, keep, shorter=None):
        """Fragt höchstens zweimal, nach einer Antwort ohne lesbaren Inhalt mit ``shorter``, denn oft war die Anfrage zu lang. ``keep`` speichert eine Antwort und liefert die Gründe einer Ablehnung."""
        for attempt in range(1, ATTEMPTS + 1):
            try:
                answer = self.channel.ask(self.model, request)
            except ValueError as error:
                self.log(target, attempt, "rejected", detail=str(error))
                request = shorter or request
                continue
            errors = keep(answer, attempt)
            if not errors:
                return
            request = request.again(answer.content, errors)
        self.open += 1

    def review(self):
        number, catalog, today = self.order["review_id"], review_subjects.catalog(), clock.today()
        package = legal_store.review_package(number, catalog, today)
        if problem := legal_store.review_obstacle(package):
            return problem
        for point, replaces in legal_store.open_review_points(number, catalog, self.author, today).items():
            def keep(answer, attempt):
                try:
                    item = request.read(answer.content)
                    if item.result == "not_applicable":  # Nur im Protokoll, sonst verdecken viele leere Befunde die wichtigen.
                        self.log(point, attempt, "not_applicable", content=answer.content, usage=answer.usage)
                        return ()
                    finding = legal_store.propose_finding(number, replace(item, replaces=replaces), catalog, author=self.author, now=clock.utc_now(), today=clock.today())
                except (ValueError, LookupError) as error:
                    self.log(point, attempt, "rejected", detail=str(error), content=answer.content, usage=answer.usage)
                    return (str(error),)
                self.log(point, attempt, "stored", content=answer.content, usage=answer.usage, finding=finding)
                return ()
            request = agent.review_request(package, point)
            self.ask(point, request, keep, agent.review_request(package, point, headnotes=False))
        return ""

    def interpretation(self):
        act_id, key = self.order["act_id"], self.order["key"]
        package = legal_store.interpretation_package(act_id, key, clock.today())
        if not package["sources"]:
            return "Keine gespeicherte Entscheidung nennt diese Vorschrift."
        request, known = agent.interpretation_request(package), set(package["known"])

        def keep(answer, attempt):
            try:
                items = agent.proposals(answer.content)
            except ValueError as error:
                self.log("", attempt, "rejected", detail=str(error), content=answer.content, usage=answer.usage)
                return (str(error),)
            if not items:
                self.log("", attempt, "empty", content=answer.content, usage=answer.usage)
            errors, usage = [], answer.usage
            for item in items:
                try:
                    found = request.read(item)
                    if found.statement in known:
                        self.log("", attempt, "known", content=item, usage=usage)
                    else:
                        version = legal_store.propose_interpretation(act_id, key, found, author=self.author, now=clock.utc_now(), today=clock.today())
                        known.add(found.statement)
                        self.log("", attempt, "stored", content=item, usage=usage, interpretation=version)
                except (ValueError, LookupError) as error:
                    self.log("", attempt, "rejected", detail=str(error), content=item, usage=usage)
                    errors.append(str(error))
                usage = (0, 0, 0)  # Eine Antwort kann mehrere Aussagen enthalten, ihr Aufwand zählt einmal.
            return tuple(errors)
        self.ask("", request, keep)
        return ""

    def run(self):
        try:
            problem = self.review() if self.order["task"] == "review" else self.interpretation()
            result = "partial" if problem or self.open else "complete"
            detail = problem or (f"{self.open} offen: Das Modell lieferte keine verwertbare Antwort. Bitte selbst prüfen." if self.open else "")
        except ModelUnavailable as error:
            result, detail = "interrupted", str(error)
        except Exception as error:
            result, detail = "interrupted", f"{type(error).__name__}: {error}"
        legal_store.finish_agent_run(self.id, result, detail, clock.utc_now())
        return result, detail


def run_pending(report=lambda text: None):
    """Bearbeitet wartende Aufträge der Reihe nach. Liefert die Ergebnisse der Läufe.

    Aufträge ohne arbeitsfähiges Modell warten. Fällt ein Modell aus, geht es mit den Aufträgen eines anderen weiter.
    """
    results, problem = [], None
    models = {task: model for task in APPLICATIONS for model, hint in (model_choices.working(APPLICATIONS[task]),) if not hint}
    if not models or legal_store.next_agent_order(tuple(models)) is None:
        return results
    with alone(LOCK) as free:
        while free and models and not _HALT.is_set() and oversight_store.may_run(AGENT, agent.RULESET) and (order := legal_store.next_agent_order(tuple(models))):
            model = models[order["task"]]
            try:  # Ausgeschaltet, ohne Freigabe oder ohne Modellserver bleibt der Auftrag ohne vermerkten Lauf liegen.
                gateway.channel(APPLICATIONS[order["task"]], model_choices.adapter(model)).check(model)
            except (ModelSettings, ModelUnavailable) as error:
                problem, result = error, "interrupted"
            else:
                result, detail = _Work(order, model).run()
                results.append(result)
                report(f"KI-Agent, Auftrag {order['id']}: {RESULTS[result]}{f'. {detail}' if detail else ''}")
            if result == "interrupted":
                models = {task: other for task, other in models.items() if other != model}
    if problem:
        raise problem
    return results


def _loop():
    told = ""
    while not _HALT.is_set():
        _WAKE.clear()
        try:
            run_pending(lambda text: print(text, flush=True))
            told = ""
        except Exception as error:  # Der Server bleibt erreichbar, der nächste Versuch folgt nach der Pause.
            text = str(error) if isinstance(error, ModelUnavailable) else f"{type(error).__name__}: {error}"
            if text != told:
                print(f"KI-Agent: {text}", flush=True)
            told = text
        _WAKE.wait(PAUSE_SECONDS)


def start_background():
    """Startet den Agenten. Ohne zugeordnetes Modell wartet er, denn die Zuordnung kann im Betrieb folgen. Liefert die Funktion zum Beenden."""
    _HALT.clear()
    threading.Thread(target=_loop, name="legal-agent", daemon=True).start()

    def stop():
        _HALT.set()
        _WAKE.set()
    return stop


def _measure(show):
    """Misst das Modell des eigenen Servers für jede Aufgabe. Liefert, ob es überall bestanden hat."""
    model = own_server.configured()
    if model is None:
        raise ModelSettings("Es ist kein Modellserver eingerichtet. KIV_MODEL_URL, KIV_MODEL_NAME und KIV_MODEL_VERSION setzen.")
    results = []
    for application in APPLICATIONS.values():
        show(f"{REGISTERED[application].name}, {model.label}")
        passed, figures = measurements.measure(application, model, actor="Befehlszeile", report=show)
        show(f"  {'Bestanden' if passed else 'Nicht bestanden'}: {figures['correct']:.0%} richtig, {figures['usable']:.0%} verwertbar, {figures['careful']:.0%} der heiklen Fälle richtig, "
             f"{figures['invented']} erfundene Angaben, {figures['milliseconds'] / 1000 / figures['cases']:.1f} s je Fall")
        results.append(passed)
    if any(results):
        show("Freigeben kann die Rolle legal in der Rechtsdatenbank unter KI-Freigaben.")
    return all(results)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.jobs.legal_agent", description="Bearbeitet Aufträge an den KI-Agenten.")
    parser.add_argument("--measure", action="store_true", help="Das Modell des eigenen Servers an den Prüffällen messen")
    measuring, show = parser.parse_args(argv).measure, lambda text: print(text, flush=True)
    try:
        if measuring:
            return 0 if _measure(show) else 1
        if hint := status()["hint"]:
            raise ModelSettings(f"{hint} Messen geht mit --measure, freigeben in der Webapp unter KI-Freigaben, zuordnen unter KI-Modelle.")
        results = run_pending(show)
        show(f"{len(results)} Aufträge bearbeitet")
        return 0 if all(result == "complete" for result in results) else 1
    except (ModelSettings, ModelUnavailable, ValueError) as error:
        show(str(error))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
