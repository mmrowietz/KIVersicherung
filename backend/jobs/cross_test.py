"""Lauf „Modelle prüfen Modelle“: Testfälle erzeugen, von Modellen anderer Familien beantworten lassen, Fälle zur Prüfung auswählen.

Ein Lauf startet nur aus der Webapp. Jede Antwort wird sofort gespeichert, ein abgebrochener Lauf geht an derselben Stelle weiter.
Schalter und Monatsbudget gelten wie für jede Anfrage, dazu die Kostengrenze des Laufs.
"""
import threading

from ..database import clock, cross_test_store
from ..modules.ai import cross_test
from ..modules.ai.contract import ModelSettings, ModelUnavailable, NotAllowed
from ..modules.law_compliance_reporting.legal import generated_cases, model_cases
from .locks import alone
from .model_choices import candidates
from .models import external, gateway, own_server

LOCK = "cross-test.lock"
FAILED_BATCHES = 3  # So viele unbrauchbare Antworten in Folge beenden das Erzeugen eines Modells.
HIGHEST_COST = 1000.0
BUSY = "Es läuft schon ein Lauf."
_STARTING = set()  # Gestartete Läufe, deren Thread die Sperre noch nicht hält


def _family(model):
    return cross_test.family(model.path, model.name, model.path not in own_server.PLACES)


def choices():
    """Modelle, die gerade mitmachen könnten, mit Familie und Sperrgrund."""
    found = []
    for model in candidates():
        own = model.path in own_server.PLACES
        problem = gateway.blocked(model) or ("" if own else external.missing(external.PROVIDERS[model.provider]))
        found.append({"path": model.path, "model": model.label, "family": _family(model), "obstacle": problem})
    return found


def _models(chosen):
    known = {(model.path, model.label): model for model in candidates()}
    if not isinstance(chosen, list) or not all(isinstance(item, list) and len(item) == 2 and all(isinstance(value, str) for value in item) for item in chosen):
        raise ValueError("Bitte Modelle aus der Liste wählen.")
    keys = list(dict.fromkeys(map(tuple, chosen)))
    if any(key not in known for key in keys):
        raise ValueError("Eines der Modelle ist nicht eingerichtet.")
    return [known[key] for key in keys]


def create(area, chosen, max_cost, actor):
    """Legt einen Lauf an. Scheitert, bevor etwas gesendet wird."""
    with alone(LOCK) as free:
        if not free or _STARTING:
            raise ValueError(BUSY)
    if area not in generated_cases.AREAS:
        raise ValueError("Für diese Aufgabe gibt es keine erzeugten Testfälle.")
    if isinstance(max_cost, bool) or not isinstance(max_cost, (int, float)) or not 0 <= max_cost <= HIGHEST_COST:
        raise ValueError(f"Bitte eine Kostengrenze von 0 bis {HIGHEST_COST:.0f} US-Dollar angeben.")
    models = _models(chosen)
    for model in models:
        if reason := gateway.blocked(model):
            raise ValueError(reason)
        try:
            (own_server if model.path in own_server.PLACES else external.Access(max_cost)).check(model)
        except (ModelSettings, ModelUnavailable) as error:
            raise ValueError(str(error)) from None
    families = {(model.path, model.label): _family(model) for model in models}
    shares = cross_test.shares(families)
    if not shares:
        raise ValueError("Es braucht Modelle aus mindestens zwei Familien, denn ein Modell prüft nie Fälle seiner eigenen Familie.")
    if max_cost == 0 and any(model.prices for model in models):
        raise ValueError("Externe Modelle brauchen eine Kostengrenze über 0 US-Dollar.")
    return cross_test_store.create_run(area, [(*key, families[key], shares[key]) for key in families], max_cost, actor, clock.utc_now(), cross_test.CASES)


class _Run:
    def __init__(self, run_id):
        run = cross_test_store.run_details(run_id)
        self.id, self.area = run_id, run["area"]
        known = {(model.path, model.label): model for model in candidates()}
        if missing := [item["model"] for item in run["models"] if (item["path"], item["model"]) not in known]:
            raise ModelSettings(f"Nicht mehr eingerichtet: {', '.join(missing)}.")
        self.models = {(item["path"], item["model"]): known[item["path"], item["model"]] for item in run["models"]}
        self.families = {(item["path"], item["model"]): item["family"] for item in run["models"]}
        self.shares = {(item["path"], item["model"]): item["share"] for item in run["models"]}
        spent = sum(answer["cost_usd"] or 0 for case in run["cases"] for answer in case["answers"])
        self.access = external.Access(max(0.0, run["max_cost_usd"] - spent))

    def channel(self, application, model):
        return gateway.channel(application, own_server if model.path in own_server.PLACES else self.access)

    def generate(self):
        for key, share in self.shares.items():
            model, failed, number = self.models[key], 0, 0
            while failed < FAILED_BATCHES:
                made = sum((case["path"], case["model"]) == key for case in cross_test_store.run_details(self.id)["cases"])
                if made >= share:
                    break
                number += 1
                request = generated_cases.generation_request(self.area, min(cross_test.BATCH, share - made), made + number)
                cases = []
                try:
                    for item in request.read(self.channel("case-generation", model).ask(model, request).content):
                        try:
                            cases.append(generated_cases.check(self.area, item))
                        except ValueError:
                            pass  # Unbrauchbare Fälle zählen nicht, das Modell liefert Ersatz.
                except ValueError:
                    pass
                cross_test_store.add_cases(self.id, *key, cases, clock.utc_now())
                failed = 0 if cases else failed + 1

    def answer(self, model, case):
        """Höchstens zwei Versuche wie beim KI-Agenten. Liefert Ergebnis, Kosten und Dauer."""
        request, read = generated_cases.question(self.area, case["content"])
        channel, spent, milliseconds, result = self.channel("case-test", model), [0, 0], 0, None
        for _ in range(model_cases.ATTEMPTS):
            try:
                found = channel.ask(model, request)
            except ValueError as error:
                usage = getattr(error, "usage", (0, 0, 0))
                spent, milliseconds = [spent[0] + usage[0], spent[1] + usage[1]], milliseconds + usage[2]
                continue
            spent, milliseconds = [spent[0] + found.usage[0], spent[1] + found.usage[1]], milliseconds + found.usage[2]
            try:
                result = read(found.content)
                break
            except ValueError as error:
                request = request.again(found.content, (str(error),))
        cost = (spent[0] * model.prices[0] + spent[1] * model.prices[1]) / 1_000_000 if model.prices else None
        return result, cost, milliseconds

    def test(self):
        for case in cross_test_store.run_details(self.id)["cases"]:
            done = {(answer["path"], answer["model"]) for answer in case["answers"]}
            for key in cross_test.testers(self.families, (case["path"], case["model"])):
                if key not in done:
                    result, cost, milliseconds = self.answer(self.models[key], case)
                    cross_test_store.add_answer(case["id"], *key, result, cost, milliseconds, clock.utc_now())


def execute(run_id):
    """Arbeitet einen Lauf ab. Liefert ``complete`` oder ``interrupted``, ``None``, wenn schon ein Lauf arbeitet."""
    with alone(LOCK) as free:
        _STARTING.discard(run_id)
        if not free:
            return None
        try:
            work = _Run(run_id)
            work.generate()
            work.test()
            cases = cross_test_store.run_details(run_id)["cases"]
            chosen = cross_test.selection([(case["id"], case["expected"], [answer["result"] for answer in case["answers"]]) for case in cases])
            short = cross_test.CASES - len(cases)
            outcome, detail = "complete", f"{short} Fälle weniger, weil ein Modell keine brauchbaren lieferte." if short else ""
        except (ModelSettings, ModelUnavailable, NotAllowed) as error:
            outcome, detail, chosen = "interrupted", str(error), None
        except Exception as error:  # Der Lauf bleibt fortsetzbar, der Grund ist sichtbar.
            outcome, detail, chosen = "interrupted", f"{type(error).__name__}: {error}", None
        cross_test_store.finish(run_id, outcome, detail, clock.utc_now(), chosen)
        return outcome


def start(run_id):
    """Lauf im Hintergrund."""
    _STARTING.add(run_id)
    threading.Thread(target=execute, args=(run_id,), name="cross-test", daemon=True).start()


def overview():
    """Läufe mit Stand. Ohne Ergebnis und ohne arbeitenden Prozess wurde ein Lauf beendet, etwa durch einen Neustart."""
    runs = cross_test_store.overview()
    with alone(LOCK) as free:
        if free:
            for run in runs:
                if run["state"] == "running" and run["id"] not in _STARTING:
                    run |= {"state": "interrupted", "detail": "Der Lauf wurde beendet, etwa durch einen Neustart."}
    return runs


def resume(run_id):
    """Setzt einen unterbrochenen Lauf fort."""
    with cross_test_store.reading() as db:
        last = db.execute("SELECT outcome FROM test_run_results WHERE run_id = ? ORDER BY id DESC LIMIT 1", (run_id,)).fetchone() if db else None
    cross_test_store.run_details(run_id)
    if last and last["outcome"] == "complete":
        raise ValueError("Dieser Lauf ist abgeschlossen.")
    with alone(LOCK) as free:
        if not free or _STARTING:
            raise ValueError(BUSY)
    start(run_id)
