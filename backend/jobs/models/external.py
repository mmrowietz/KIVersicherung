"""Zugang zu externen Modellen mit Kostengrenze je Lauf, bisher Anthropic und OpenAI für den Benchmark ``ai_benchmark``.

Welche Anwendung hierüber fragen darf, entscheidet ``gateway``. Zugangsdaten kommen aus der Umgebung und
werden weder gespeichert noch ausgegeben. Schnittstellen, Modelle und Preise geprüft am 25. Dezember 2026:
https://platform.claude.com/docs/en/models/overview und https://developers.openai.com/api/docs/models
"""
import json
import random
import time
from dataclasses import dataclass

from ...modules.ai.contract import ModelSettings, ModelUnavailable, NotSent, Unusable, cost, read
from . import anthropic, openai, transport
from .provider import EFFORT, MAX_OUTPUT

CHECKED = "2026-12-25"
OVERHEAD = 2_000  # Zuschlag für Anweisungen zum Schema, die der Anbieter ergänzt
BUSY, RETRIES, MAX_WAIT = (408, 429, 500, 502, 503, 504, 529), 4, 60


@dataclass(frozen=True)
class Reference:
    name: str
    provider: str
    prices: tuple[float, float]  # US-Dollar je Million Tokens für Anfrage und Antwort
    knowledge: str  # Trainingsstand
    kind = "reference"

    @property
    def path(self):
        return self.provider

    @property
    def label(self):
        return f"{self.name} · Aufwand {EFFORT}"


PROVIDERS = {"anthropic": anthropic.PROVIDER, "openai": openai.PROVIDER}
# Je Anbieter das stärkste allgemein verfügbare Modell und das nächstgünstigere
MODELS = (
    Reference("claude-fable-5-2", "anthropic", (8.0, 40.0), "2026-06-30"),
    Reference("claude-opus-5-6", "anthropic", (4.0, 20.0), "2026-10-31"),
    Reference("gpt-6.3-astra", "openai", (8.0, 40.0), "2026-05-18"),
    Reference("gpt-6.2-sol", "openai", (2.0, 10.0), "2026-06-01"),
)


def available(model):
    return bool(PROVIDERS[model.provider].headers())


class BudgetReached(NotSent):
    """Die nächste Anfrage könnte die Kostengrenze überschreiten."""


class Access:
    """Stellt Anfragen an die Anbieter und hält die Kostengrenze ein. Vor jeder Anfrage muss der ungünstigste Fall noch hineinpassen."""

    def __init__(self, limit, pause=time.sleep):
        self.limit, self.spent, self._pause = limit, 0.0, pause

    def check(self, model):
        if not available(model):
            raise ModelSettings(f"Für {model.name} fehlt {PROVIDERS[model.provider].access}.")

    def ask(self, model, request):
        provider = PROVIDERS[model.provider]
        body = provider.body(model, request)
        worst = cost(model.prices, len(json.dumps(body, ensure_ascii=False).encode()) + OVERHEAD, MAX_OUTPUT)  # Ein Token umfasst mindestens ein Byte.
        if self.spent + worst > self.limit:
            raise BudgetReached(f"Kostengrenze: {self.spent:.2f} von {self.limit:.2f} $ verbraucht, die nächste Anfrage könnte bis zu {worst:.2f} $ kosten.")
        found, spent = self._send(provider, body, worst)
        try:
            tokens = tuple(found["usage"][name] for name in ("input_tokens", "output_tokens"))
            paid = cost(model.prices, *tokens)
            self.spent += paid
        except (KeyError, TypeError):
            self.spent += worst
            raise ModelUnavailable(f"Die Antwort von {provider.name} hat einen unbekannten Aufbau.", worst) from None
        try:
            served = found["model"]
            if served != model.name and not served.startswith(f"{model.name}-20"):  # Nur eine datierte Fassung desselben Modells ist zulässig.
                raise ModelUnavailable(f"{provider.name} hat mit einem anderen Modell als {model.name} geantwortet.", paid)
            text = provider.read(found)
        except Unusable as error:
            raise Unusable(str(error), (*tokens, spent)) from None
        except (KeyError, TypeError, AttributeError):
            raise ModelUnavailable(f"Die Antwort von {provider.name} hat einen unbekannten Aufbau.", paid) from None
        return read(text, (*tokens, spent), served)

    def _send(self, provider, body, worst):
        """Wiederholt nur, was der Anbieter ohne Ergebnis abgewiesen hat. Liefert Antwort und Dauer des letzten Versuchs."""
        for attempt in range(1, RETRIES + 1):
            started = time.monotonic()
            try:
                return transport.exchange(provider.url, provider.headers(), body), round((time.monotonic() - started) * 1000)
            except transport.Refused as error:
                if error.status not in BUSY or attempt == RETRIES:
                    raise ModelUnavailable(f"{provider.name} antwortet mit Status {error.status}{f' ({error.code})' if error.code else ''}.") from None
                self._pause(min(MAX_WAIT, max(error.wait, 2 ** attempt + random.random())))
            except (ModelUnavailable, ValueError) as error:  # Die Anfrage kann trotzdem berechnet sein.
                self.spent += worst
                raise ModelUnavailable(f"{provider.name}: {error}", worst) from None
