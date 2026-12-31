"""KI-Agent: bearbeitet Aufträge mit einem selbst betriebenen Modell und misst Modelle an Prüffällen.

``python3 -m backend.jobs.legal_agent`` bearbeitet wartende Aufträge, ``--measure`` misst das eingestellte Modell. Im Server läuft derselbe
Ablauf im Hintergrund. Der Agent speichert nur Entwürfe. Freigeben können nur Menschen.
"""
import argparse
import threading
from dataclasses import replace

from ..database import clock, legal_store, oversight_store
from ..modules.ai.contract import ModelSettings, ModelUnavailable
from ..modules.ai.register import APPLICATIONS as REGISTERED
from ..modules.law_compliance_reporting.legal import agent, benchmark, model_cases, reviews
from ..modules.oversight.register import AGENT
from ..processes import review_subjects
from . import model_choices
from .locks import alone
from .models import gateway, own_server

PAUSE_SECONDS = 60
LOCK = "legal-agent.lock"
ATTEMPTS = model_cases.ATTEMPTS
APPLICATIONS = {"review": "legal-review", "interpretation": "legal-interpretation"}  # Je Art des Auftrags, bestimmt die Datenklasse
_WAKE, _HALT = threading.Event(), threading.Event()
RESULTS = {"complete": "abgeschlossen", "partial": "mit offenen Punkten", "interrupted": "unterbrochen"}


def status(task=None):
    """Ob der Agent arbeiten darf, und sonst der Grund. Ohne ``task`` genügt es, wenn er eine Art von Auftrag bearbeiten darf."""
    try:
        model = own_server.configured()
    except ModelSettings as error:
        return {"model": "", "ready": False, "hint": str(error)}
    if model is None:
        return {"model": "", "ready": False, "hint": "Es ist kein Modellserver eingerichtet."}
    if off := gateway.blocked(model):
        return {"model": model.label, "ready": False, "hint": off}
    if not legal_store.model_released(model.label):
        return {"model": model.label, "ready": False, "hint": model_choices.NOT_MEASURED}
    hints = [gateway.obstacle(REGISTERED[APPLICATIONS[item]], model) for item in ([task] if task else APPLICATIONS)]
    return {"model": model.label, "ready": not all(hints), "hint": hints[0] if all(hints) else ""}


def wake():
    """Ein neuer Auftrag wartet nicht bis zum nächsten Durchgang."""
    _WAKE.set()


class _Work:
    """Ein Lauf zu einem Auftrag. Jede Antwort wird sofort gespeichert, damit ein Abbruch nichts verliert."""

    def __init__(self, order, model):
        self.order, self.model, self.open = order, model, 0
        self.channel = gateway.channel(APPLICATIONS[order["task"]], own_server)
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
    """Bearbeitet wartende Aufträge der Reihe nach. Liefert die Ergebnisse der Läufe."""
    results = []
    tasks = [task for task in APPLICATIONS if status(task)["ready"]]  # Aufträge ohne zugeordnetes Modell warten und halten die übrigen nicht auf.
    if not tasks or legal_store.next_agent_order(tasks) is None:
        return results
    model = own_server.configured()
    with alone(LOCK) as free:
        while free and not _HALT.is_set() and oversight_store.may_run(AGENT, agent.RULESET) and (order := legal_store.next_agent_order(tasks)):
            gateway.channel(APPLICATIONS[order["task"]], own_server).check(model)  # Ausgeschaltet, ohne Zuordnung oder ohne Modellserver bleibt der Auftrag ohne vermerkten Lauf liegen.
            result, detail = _Work(order, model).run()
            results.append(result)
            report(f"KI-Agent, Auftrag {order['id']}: {RESULTS[result]}{f'. {detail}' if detail else ''}")
            if result == "interrupted":
                break
    return results


def measure(model, report=lambda text: None, adapter=own_server):
    """Misst das Modell an allen Prüffällen und speichert das Ergebnis. Liefert, ob es bestanden hat, und die Kennzahlen.

    ``adapter`` ist der eigene Modellserver oder ein externer Zugang mit Kostengrenze.
    """
    channel = gateway.channel("legal-model-check", adapter)
    channel.check(model)
    results, spent = [], [0, 0, 0]
    for name, expected, careful, request, read in model_cases.questions():
        found, attempt = None, 0
        while found is None and attempt < ATTEMPTS:
            attempt += 1
            try:
                answer = channel.ask(model, request)
            except ValueError as error:
                spent = [total + value for total, value in zip(spent, getattr(error, "usage", (0, 0, 0)))]
                continue
            spent = [total + value for total, value in zip(spent, answer.usage)]
            try:
                found = read(answer.content)
            except ValueError as error:
                request = request.again(answer.content, (str(error),))
        results.append({"id": name, "expected": expected, "careful": careful, "result": found, "attempts": attempt})
        report(f"  {name}: {'richtig' if found == expected else f'erwartet {expected or 'keine Aussage'}, erhalten {'nichts Verwertbares' if found is None else found or 'keine Aussage'}'}")
    passed, figures = model_cases.judge(results)
    figures |= dict(zip(("prompt_tokens", "completion_tokens", "milliseconds"), spent))
    if model.prices:
        figures["cost_usd"] = benchmark.cost(model.prices, *spent[:2])
    legal_store.record_model_check(model.label, passed, figures, clock.utc_now(), kind=model.kind)
    return passed, figures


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
    """Startet den Agenten nur mit eingerichtetem Modellserver. Liefert die Funktion zum Beenden."""
    _HALT.clear()
    try:
        model = own_server.configured()
    except ModelSettings as error:
        print(f"KI-Agent: {error}", flush=True)
        model = None
    if model:
        print(f"KI-Agent nutzt {model.label}.", flush=True)
        threading.Thread(target=_loop, name="legal-agent", daemon=True).start()

    def stop():
        _HALT.set()
        _WAKE.set()
    return stop


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.jobs.legal_agent", description="Bearbeitet Aufträge an den KI-Agenten.")
    parser.add_argument("--measure", action="store_true", help="Das eingestellte Modell an den Prüffällen messen")
    measuring, show = parser.parse_args(argv).measure, lambda text: print(text, flush=True)
    try:
        model = own_server.configured()
        if model is None:
            raise ModelSettings("Es ist kein Modellserver eingerichtet. KIV_MODEL_URL, KIV_MODEL_NAME und KIV_MODEL_VERSION setzen.")
        if measuring:
            passed, figures = measure(model, show)
            show(f"{model.label}: {'bestanden' if passed else 'nicht bestanden'}, {figures['correct']:.0%} richtig, {figures['usable']:.0%} verwertbar, "
                 f"{figures['careful']:.0%} der heiklen Fälle richtig, {figures['milliseconds'] / 1000 / figures['cases']:.1f} s je Fall")
            return 0 if passed else 1
        if hint := status()["hint"]:
            raise ModelSettings(hint + (" Zuerst mit --measure messen." if hint == model_choices.NOT_MEASURED else ""))
        results = run_pending(show)
        show(f"{len(results)} Aufträge bearbeitet")
        return 0 if all(result == "complete" for result in results) else 1
    except (ModelSettings, ModelUnavailable) as error:
        show(str(error))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
