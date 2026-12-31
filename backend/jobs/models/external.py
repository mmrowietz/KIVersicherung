"""Zugang zu externen Modellen von Anthropic, OpenAI, Google und Mistral mit Kostengrenze je Lauf, bisher für den Benchmark ``ai_benchmark``.

Welche Anwendung hierüber fragen darf und ob Schalter und Monatsbudget es zulassen, entscheidet ``gateway``. Zugangsdaten kommen aus der
Umgebung und werden weder gespeichert noch ausgegeben. Schnittstellen, Modelle und Preise geprüft am 31. Dezember 2026, Quellen in
``docs/plaene/externe-modelle-plan.md``.
"""
import json
import random
import threading
import time
from dataclasses import dataclass

from ...modules.ai.contract import ModelSettings, ModelUnavailable, NotSent, Unusable, cost, read
from . import anthropic, google, mistral, official, openai
from .provider import EFFORT, MAX_OUTPUT
from .transport import Refused

CHECKED = "2026-12-31"
OVERHEAD = 2_000  # Zuschlag für Anweisungen zum Schema, die der Anbieter ergänzt
BUSY, RETRIES, MAX_WAIT = (408, 429, 500, 502, 503, 504, 529), 4, 60


@dataclass(frozen=True)
class Reference:
    name: str
    provider: str
    prices: tuple[float, float]  # US-Dollar je Million Tokens für Anfrage und Antwort
    knowledge: str = ""  # Trainingsstand, leer ohne Angabe des Anbieters
    effort: str = EFFORT  # Leer, wenn das Modell keine Angabe zum Aufwand kennt
    kind = "reference"

    @property
    def path(self):
        return self.provider

    @property
    def label(self):
        return f"{self.name} · Aufwand {self.effort or 'nicht wählbar'}"


PROVIDERS = {"anthropic": anthropic.PROVIDER, "openai": openai.PROVIDER, "google": google.PROVIDER, "mistral": mistral.PROVIDER}
# Je Anbieter das Spitzenmodell und ein kleineres (E54)
MODELS = (
    Reference("claude-opus-5-6", "anthropic", (4.0, 20.0), "2026-10-31"),
    Reference("claude-sonnet-5-6", "anthropic", (2.0, 10.0), "2026-10-31"),
    Reference("gpt-6.3-astra", "openai", (8.0, 40.0), "2026-05-18"),
    Reference("gpt-6.2-sol", "openai", (2.0, 10.0), "2026-06-01"),
    Reference("gemini-4-carbon", "google", (4.0, 20.0)),
    Reference("gemini-helium", "google", (1.5, 7.5)),
    Reference("mistral-large-4-0", "mistral", (0.7, 2.1)),
    Reference("mistral-5-flash", "mistral", (0.21, 0.6), effort=""),
)


def missing(provider):
    """Was zur Nutzung des Anbieters fehlt, sonst leer."""
    if not provider.key():
        return f"Zugang fehlt ({provider.access})"
    return "" if provider.installed else "Paket fehlt (pip install -r requirements-ai.txt)"


def available(model):
    return not missing(PROVIDERS[model.provider])


def overview():
    """Je Anbieter Zugang, Paket und Modelle mit Preis. Nennt nie Zugangsdaten."""
    return [{"id": code, "name": item.name, "address": item.url.split("/")[2], "has_key": bool(item.key()), "installed": item.installed, "access": item.access,
             "models": [{"name": model.name, "prices": list(model.prices)} for model in MODELS if model.provider == code]} for code, item in PROVIDERS.items()]


class BudgetReached(NotSent):
    """Die nächste Anfrage könnte die Kostengrenze überschreiten."""


class Access:
    """Stellt Anfragen an die Anbieter und hält die Kostengrenze des Laufs ein. Vor jeder Anfrage muss der ungünstigste Fall noch hineinpassen."""

    def __init__(self, limit, pause=time.sleep):
        self.limit, self.spent, self._pause, self._lock = limit, 0.0, pause, threading.Lock()

    def check(self, model):
        if problem := missing(PROVIDERS[model.provider]):
            raise ModelSettings(f"{model.name}: {problem}.")

    def worst(self, model, request):
        """Höchster möglicher Preis der Anfrage. Ein Token umfasst mindestens ein Byte."""
        size = len(json.dumps(PROVIDERS[model.provider].body(model, request), ensure_ascii=False).encode())
        return cost(model.prices, size + OVERHEAD, MAX_OUTPUT)

    def ask(self, model, request, permit=lambda: None):
        """``permit`` prüft vor jeder Wiederholung, ob noch gesendet werden darf."""
        if problem := missing(PROVIDERS[model.provider]):
            raise NotSent(f"{model.name}: {problem}.")
        worst = paid = self.worst(model, request)
        with self._lock:
            if self.spent + worst > self.limit:
                raise BudgetReached(f"Kostengrenze: {self.spent:.2f} von {self.limit:.2f} $ verbraucht, die nächste Anfrage könnte bis zu {worst:.2f} $ kosten.")
            self.spent += worst  # Vormerken, bis der Preis feststeht
        try:
            answer = self._ask(PROVIDERS[model.provider], model, request, worst, permit)
            paid = cost(model.prices, *answer.usage[:2])
            return answer
        except ModelUnavailable as error:
            paid = error.cost
            raise
        except Unusable as error:
            paid = cost(model.prices, *error.usage[:2])
            raise
        finally:
            with self._lock:
                self.spent += paid - worst

    def _ask(self, provider, model, request, worst, permit):
        found, spent = self._send(provider, provider.body(model, request), worst, permit)
        try:
            tokens = provider.usage(found)
            paid = cost(model.prices, *tokens)
        except (KeyError, TypeError, AttributeError):
            raise ModelUnavailable(f"Die Antwort von {provider.name} hat einen unbekannten Aufbau.", worst) from None
        try:
            served = found["model"].removeprefix("models/")
            if served != model.name and not served.startswith(f"{model.name}-20"):  # Nur eine datierte Fassung desselben Modells ist zulässig.
                raise ModelUnavailable(f"{provider.name} hat mit einem anderen Modell als {model.name} geantwortet.", paid)
            text = provider.read(found)
        except Unusable as error:
            raise Unusable(str(error), (*tokens, spent)) from None
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ModelUnavailable(f"Die Antwort von {provider.name} hat einen unbekannten Aufbau.", paid) from None
        return read(text, (*tokens, spent), served)

    def _send(self, provider, body, worst, permit):
        """Wiederholt nur, was der Anbieter ohne Ergebnis abgewiesen hat. Liefert Antwort und Dauer des letzten Versuchs."""
        for attempt in range(1, RETRIES + 1):
            started = time.monotonic()
            try:
                return official.exchange(provider, body), round((time.monotonic() - started) * 1000)
            except Refused as error:
                if error.status not in BUSY or attempt == RETRIES:
                    raise ModelUnavailable(f"{provider.name} antwortet mit Status {error.status}{f' ({error.code})' if error.code else ''}.") from None
                self._pause(min(MAX_WAIT, max(error.wait, 2 ** attempt + random.random())))
                permit()
            except NotSent:
                raise
            except (ModelUnavailable, ValueError) as error:  # Die Anfrage kann trotzdem berechnet sein.
                raise ModelUnavailable(f"{provider.name}: {error}", worst) from None
