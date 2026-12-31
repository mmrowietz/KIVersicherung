"""Benchmark der KI-Anwendungen mit Frontier-Modellen als Maßstab: python3 -m backend.jobs.ai_benchmark [--task …] [--models …] [--max-cost US-DOLLAR]

Ohne ``--max-cost`` zeigt der Befehl nur Umfang, geschätzte Kosten und die Daten, die das Haus verlassen, und sendet nichts. Mit der
Angabe befragt er die Modelle mit denselben Fällen und derselben Auswertung wie ein selbst betriebenes Modell. Eine bestandene Messung kann
die Rolle ``legal`` freigeben, der Befehl selbst gibt nichts frei. Er läuft nie von selbst.
"""
import argparse
import json

from ..database import legal_store
from ..modules.ai.contract import ModelSettings, ModelUnavailable
from ..modules.law_compliance_reporting.legal import benchmark, prediction
from . import case_sets, legal_agent, legal_prediction, measurements
from .models import external, gateway

TASKS = {"agent": "KI-Agent, Prüffälle", "prediction": "Urteilsvorhersage"}
SENT = {"agent": "erfundene Vorschriften, Urteile und Abläufe", "prediction": "Sachverhalte veröffentlichter Urteile ohne Gericht und Aktenzeichen, dazu Gesetzestexte"}
CHARACTERS, ANSWER = 2.5, 2_500  # Annahmen der Schätzung: Zeichen je Token und Tokens je Antwort mit Denken


def _requests(task):
    if task == "agent":
        return [case.request for application in case_sets.AREAS for case in case_sets.cases(application)]
    return [prediction.request(case) for _, _, case in legal_store.newest_prediction_cases()]


def estimate(task, models):
    """Zahl der Fälle und geschätzte Kosten je Modell ohne Rückfragen."""
    requests = _requests(task)
    size = sum(len(json.dumps([request.messages, request.schema], ensure_ascii=False)) for request in requests) / CHARACTERS
    return len(requests), {model.name: benchmark.cost(model.prices, size, ANSWER * len(requests)) for model in models}


def run(task, model, access, report):
    """Misst ein Modell an einer Aufgabe. Liefert die Kennzahlen je Teil."""
    if task == "agent":
        return [measurements.measure(application, model, access, actor="Befehlszeile", limit=access.limit, report=report)[1] for application in case_sets.AREAS]
    return [legal_prediction.predict(model, knowledge=model.knowledge, report=report, adapter=access)[2]]


def _models(text):
    known = {model.name: model for model in external.MODELS}
    names = list(dict.fromkeys(name.strip() for name in text.split(",")))
    if unknown := [name for name in names if name not in known]:
        raise argparse.ArgumentTypeError(f"Unbekannt: {', '.join(unknown)}. Möglich sind {', '.join(known)}.")
    return [known[name] for name in names]


def _amount(text):
    try:
        value = float(text.replace(",", "."))
    except ValueError:
        value = 0
    if not 0 < value <= 1000:
        raise argparse.ArgumentTypeError("Bitte einen Betrag über 0 bis 1000 US-Dollar angeben.")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.jobs.ai_benchmark", description="Misst Frontier-Modelle von Anthropic, OpenAI, Google und Mistral als Maßstab für die KI-Anwendungen.")
    parser.add_argument("--task", choices=(*TASKS, "all"), default="agent", help="Aufgabe, ohne Angabe die erfundenen Prüffälle des KI-Agenten")
    parser.add_argument("--models", type=_models, default=list(external.MODELS), metavar="NAME,NAME", help="Auswahl der Modelle, ohne Angabe alle")
    parser.add_argument("--max-cost", type=_amount, metavar="US-DOLLAR", help="Kostengrenze für diesen Aufruf. Erst mit dieser Angabe werden Daten gesendet")
    chosen, show = parser.parse_args(argv), lambda text: print(text, flush=True)
    tasks = list(TASKS) if chosen.task == "all" else [chosen.task]
    access = external.Access(chosen.max_cost or 0)
    try:
        for task in tasks:
            count, costs = estimate(task, chosen.models)
            show(f"{TASKS[task]}: {count} Fälle. Gesendet werden {SENT[task]}.")
            for model in chosen.models:
                show(f"  {model.name}: geschätzt {costs[model.name]:.2f} $" + (f", {problem}" if (problem := external.missing(external.PROVIDERS[model.provider])) else ""))
        if chosen.max_cost is None:
            show(f"Nichts gesendet. Die Schätzung nimmt {ANSWER} Tokens je Antwort an, Preise vom {external.CHECKED}. Start mit --max-cost und einem Betrag in US-Dollar.")
            return 0
        for model in chosen.models:
            gateway.channel("legal-model-check", access).check(model)
        with legal_agent.alone(legal_prediction.LOCK) as free:
            if not free:
                raise ValueError("Es läuft schon eine Vorhersage oder ein Benchmark.")
            for task in tasks:
                for model in chosen.models:
                    show(f"{TASKS[task]}, {model.label}")
                    for figures in run(task, model, access, show):
                        show(f"  {figures['correct']:.0%} richtig bei {figures['cases']} Fällen, {figures['cost_usd']:.2f} $")
        show(f"Verbraucht: {access.spent:.2f} $. Der Vergleich steht im Technischen Arbeitsplatz unter KI-Modelle.")
        return 0
    except (ModelSettings, ModelUnavailable, ValueError) as error:
        show(str(error))
    if access.spent:
        show(f"Verbraucht: {access.spent:.2f} $. Derselbe Befehl setzt eine abgebrochene Messung fort.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
