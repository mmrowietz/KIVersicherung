"""Modelltest durch Urteilsvorhersage: python3 -m backend.jobs.legal_prediction [--cases ZAHL] [--knowledge JJJJ-MM-TT] [--without-law]

``--cases`` legt eine neue Fallsammlung an und endet. Ohne diese Angabe sagt das eingestellte Modell die Urteile der neuesten Sammlung voraus.
Jede Antwort wird sofort gespeichert. Ein abgebrochener Lauf geht mit demselben Befehl weiter.
"""
import argparse
from datetime import date

from ..database import clock, legal_store
from ..modules.ai.contract import ModelSettings, ModelUnavailable
from ..modules.ai.measurement import ATTEMPTS
from ..modules.law_compliance_reporting.legal import prediction
from .locks import alone
from .models import gateway, own_server

LOCK = "legal-prediction.lock"


def predict(model, *, knowledge="", with_law=True, report=lambda text: None, adapter=own_server):
    """Liefert Nummer des Laufs, ob beide Vergleichswerte belegbar übertroffen sind, und die Kennzahlen."""
    channel = gateway.channel("legal-prediction", adapter)
    channel.check(model)
    run = legal_store.begin_prediction(model.label, knowledge, with_law, clock.utc_now(), kind=model.kind)
    for position, expected, case in legal_store.open_prediction_cases(run):
        request, found, detail, attempt, spent = prediction.request(case, with_law), None, "", 0, [0, 0, 0]
        while found is None and attempt < ATTEMPTS:
            attempt += 1
            try:
                answer = channel.ask(model, request)
            except ValueError as error:
                detail = str(error)
                spent = [total + value for total, value in zip(spent, getattr(error, "usage", (0, 0, 0)))]
                continue
            spent = [total + value for total, value in zip(spent, answer.usage)]
            try:
                found = request.read(answer.content)
            except ValueError as error:
                detail = str(error)
                request = request.again(answer.content, (detail,))
        result, chosen, reasoning = found or (None, [], "")
        legal_store.record_prediction(run, position, result=result, chosen=chosen, reasoning=reasoning, detail="" if found else detail, attempts=attempt, usage=spent, now=clock.utc_now())
        report(f"  Fall {position + 1}: {'richtig' if result == expected else 'falsch' if result else 'nichts Verwertbares'}, {spent[2] / 1000:.0f} s")
    return run, *legal_store.finish_prediction(run, clock.utc_now(), prices=model.prices)


def _day(value):
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError("Bitte ein Datum wie 2025-06-30 angeben.") from None


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m backend.jobs.legal_prediction", description="Misst ein Sprachmodell an der Vorhersage echter Urteile.")
    parser.add_argument("--cases", type=int, metavar="ZAHL", help="Neue Fallsammlung dieser Größe aus dem Bestand anlegen, etwa 90")
    parser.add_argument("--knowledge", type=_day, metavar="JJJJ-MM-TT", help="Trainingsstand des Modells. Nur spätere Urteile belegen dann das Ergebnis")
    parser.add_argument("--without-law", action="store_true", help="Zum Vergleich ohne die Vorschriften fragen")
    chosen, show = parser.parse_args(argv), lambda text: print(text, flush=True)
    knowledge = chosen.knowledge or ""
    try:
        if chosen.cases is not None:
            number = legal_store.create_prediction_set(chosen.cases, now=clock.utc_now(), today=clock.today())
            found = legal_store.prediction_sets()[0]
            show(f"Fallsammlung {number}: {found['cases']} von {found['suitable']} geeigneten Urteilen, {found['oldest']} bis {found['newest']}")
            for item in found["skipped"]:
                show(f"  {item['count']} ausgeschlossen: {item['label']}")
            return 0
        model = own_server.configured()
        if model is None:
            raise ModelSettings("Es ist kein Modellserver eingerichtet. KIV_MODEL_URL, KIV_MODEL_NAME und KIV_MODEL_VERSION setzen.")
        with alone(LOCK) as free:
            if not free:
                raise ValueError("Es läuft schon eine Vorhersage.")
            run, better, figures = predict(model, knowledge=knowledge, with_law=not chosen.without_law, report=show)
        text = lambda group: f"{group['correct']:.0%} richtig ({group['low']:.0%} bis {group['high']:.0%}) bei {group['cases']} Fällen, häufigster Ausgang {group['baseline']:.0%}, Wortzähler {group['simple']:.0%}"
        show(f"Lauf {run}, {model.label}: {text(figures)}")
        if knowledge:
            show(f"  Nach dem Trainingsstand: {text(figures['after'])}")
        show("Beide Vergleichswerte sind belegbar übertroffen." if better else "Die Vergleichswerte sind nicht belegbar übertroffen.")
        return 0
    except ModelUnavailable as error:
        show(f"{error} Derselbe Befehl setzt den Lauf fort.")
    except (ModelSettings, ValueError) as error:
        show(str(error))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
