"""Zugang zu Frontier-Modellen von Anthropic und OpenAI, nur für den Benchmark ``ai_benchmark``.

Der KI-Agent nutzt dieses Modul nicht. Gesendet werden ausschließlich Fälle des Benchmarks. Zugangsdaten kommen aus der Umgebung und
werden weder gespeichert noch ausgegeben. Schnittstellen, Modelle und Preise geprüft am 25. Dezember 2026:
https://platform.claude.com/docs/en/models/overview und https://developers.openai.com/api/docs/models
"""
import json
import os
import random
import time
from collections.abc import Callable
from dataclasses import dataclass

from ..modules.law_compliance_reporting.legal import benchmark
from . import legal_model
from .legal_model import ModelSettings, ModelUnavailable, Refused, Unusable

CHECKED = "2026-12-25"
EFFORT = "high"  # Gleicher Name bei beiden Anbietern, aber nicht zwingend gleicher Aufwand
MAX_OUTPUT = 20_000  # Denken zählt bei beiden Anbietern zur Antwort und wird berechnet.
OVERHEAD = 2_000  # Zuschlag für Anweisungen zum Schema, die der Anbieter ergänzt
BUSY, RETRIES, MAX_WAIT = (408, 429, 500, 502, 503, 504, 529), 4, 60


@dataclass(frozen=True)
class Provider:
    name: str
    url: str
    headers: Callable  # Kopfzeilen mit Zugangsdaten, leer ohne Zugang
    access: str  # Hinweis, welche Angabe fehlt
    body: Callable
    read: Callable  # Antworttext, sonst ``Unusable``


@dataclass(frozen=True)
class Reference:
    name: str
    provider: str
    prices: tuple[float, float]  # US-Dollar je Million Tokens für Anfrage und Antwort
    knowledge: str  # Trainingsstand
    kind = "reference"

    @property
    def label(self):
        return f"{self.name} · Aufwand {EFFORT}"


def _secret(name):
    return os.environ.get(name, "").strip()


def _anthropic_headers():
    if key := _secret("ANTHROPIC_API_KEY"):
        found = {"x-api-key": key}
    elif token := _secret("ANTHROPIC_AUTH_TOKEN"):  # Kurzlebig, etwa aus ``ant auth print-credentials --access-token``
        found = {"Authorization": f"Bearer {token}"}
    else:
        return {}
    return found | {"anthropic-version": "2026-10-21"}


def _openai_headers():
    key = _secret("OPENAI_API_KEY")
    return {"Authorization": f"Bearer {key}"} if key else {}


def _plain(schema):
    """Anthropic lehnt ``maxItems`` ab. Die Höchstzahl steht deshalb als Hinweis im Schema und wird beim Auswerten geprüft."""
    if isinstance(schema, list):
        return [_plain(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    result = {name: _plain(value) for name, value in schema.items() if name != "maxItems"}
    if isinstance(limit := schema.get("maxItems"), int):
        result["description"] = f"Höchstens {limit} Einträge." if limit else "Bleibt leer."
    return result


def _anthropic_body(model, request):
    system, *messages = request.messages
    return {"model": model.name, "max_tokens": MAX_OUTPUT, "system": system["content"], "messages": messages,
            "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": _plain(request.schema)}}}


def _anthropic_text(found):
    if (reason := found["stop_reason"]) != "end_turn":
        raise Unusable({"max_tokens": "Die Antwort des Modells ist abgeschnitten.", "refusal": "Der Anbieter hat die Antwort verweigert.",
                        "schema_enforcement_failed": "Die Antwort hält das Schema nicht ein."}.get(reason, "Die Antwort endete unerwartet."))
    return "".join(item["text"] for item in found["content"] if item["type"] == "text")


def _openai_body(model, request):
    system, *messages = request.messages
    return {"model": model.name, "max_output_tokens": MAX_OUTPUT, "instructions": system["content"], "input": messages, "store": False, "reasoning": {"effort": EFFORT},
            "text": {"format": {"type": "json_schema", "name": "antwort", "strict": True, "schema": request.schema}}}


def _openai_text(found):
    parts = [part for item in found["output"] if item["type"] == "message" for part in item["content"]]
    if any(part["type"] == "refusal" for part in parts):
        raise Unusable("Der Anbieter hat die Antwort verweigert.")
    if found["status"] != "completed":
        cut = (found.get("incomplete_details") or {}).get("reason") == "max_output_tokens"
        raise Unusable("Die Antwort des Modells ist abgeschnitten." if cut else "Die Antwort endete unerwartet.")
    return "".join(part["text"] for part in parts if part["type"] == "output_text")


PROVIDERS = {
    "anthropic": Provider("Anthropic", "https://api.anthropic.com/v1/messages", _anthropic_headers, "ANTHROPIC_API_KEY oder ANTHROPIC_AUTH_TOKEN", _anthropic_body, _anthropic_text),
    "openai": Provider("OpenAI", "https://api.openai.com/v1/responses", _openai_headers, "OPENAI_API_KEY", _openai_body, _openai_text),
}
# Je Anbieter das stärkste allgemein verfügbare Modell und das nächstgünstigere
MODELS = (
    Reference("claude-fable-5-2", "anthropic", (8.0, 40.0), "2026-06-30"),
    Reference("claude-opus-5-6", "anthropic", (4.0, 20.0), "2026-10-31"),
    Reference("gpt-6.3-astra", "openai", (8.0, 40.0), "2026-05-18"),
    Reference("gpt-6.2-sol", "openai", (2.0, 10.0), "2026-06-01"),
)


def available(model):
    return bool(PROVIDERS[model.provider].headers())


class BudgetReached(ModelUnavailable):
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
        worst = benchmark.cost(model.prices, len(json.dumps(body, ensure_ascii=False).encode()) + OVERHEAD, MAX_OUTPUT)  # Ein Token umfasst mindestens ein Byte.
        if self.spent + worst > self.limit:
            raise BudgetReached(f"Kostengrenze: {self.spent:.2f} von {self.limit:.2f} $ verbraucht, die nächste Anfrage könnte bis zu {worst:.2f} $ kosten.")
        found, spent = self._send(provider, body, worst)
        try:
            tokens = tuple(found["usage"][name] for name in ("input_tokens", "output_tokens"))
            self.spent += benchmark.cost(model.prices, *tokens)
        except (KeyError, TypeError):
            self.spent += worst
            raise ModelUnavailable(f"Die Antwort von {provider.name} hat einen unbekannten Aufbau.") from None
        try:
            served = found["model"]
            if served != model.name and not served.startswith(f"{model.name}-20"):  # Nur eine datierte Fassung desselben Modells ist zulässig.
                raise ModelUnavailable(f"{provider.name} hat mit einem anderen Modell als {model.name} geantwortet.")
            text = provider.read(found)
        except Unusable as error:
            raise Unusable(str(error), (*tokens, spent)) from None
        except (KeyError, TypeError, AttributeError):
            raise ModelUnavailable(f"Die Antwort von {provider.name} hat einen unbekannten Aufbau.") from None
        return legal_model.read(text, (*tokens, spent))

    def _send(self, provider, body, worst):
        """Wiederholt nur, was der Anbieter ohne Ergebnis abgewiesen hat. Liefert Antwort und Dauer des letzten Versuchs."""
        for attempt in range(1, RETRIES + 1):
            started = time.monotonic()
            try:
                return legal_model.exchange(provider.url, provider.headers(), body), round((time.monotonic() - started) * 1000)
            except Refused as error:
                if error.status not in BUSY or attempt == RETRIES:
                    raise ModelUnavailable(f"{provider.name} antwortet mit Status {error.status}{f' ({error.code})' if error.code else ''}.") from None
                self._pause(min(MAX_WAIT, max(error.wait, 2 ** attempt + random.random())))
            except (ModelUnavailable, ValueError) as error:  # Die Anfrage kann trotzdem berechnet sein.
                self.spent += worst
                raise ModelUnavailable(f"{provider.name}: {error}") from None
