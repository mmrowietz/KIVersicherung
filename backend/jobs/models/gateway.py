"""Einziger Weg einer Anwendung zu einem Sprachmodell.

Vor jeder Anfrage prüft der Zugang die Regel für Anwendung, Datenklasse und Weg und schreibt das Protokoll. Gelingt das Protokoll nicht,
geht nichts hinaus. Nicht innerhalb einer Datenbanktransaktion aufrufen, eine Antwort kann Minuten dauern.
"""
import hashlib
import json

from ...database import ai_store, clock
from ...modules.ai import rules
from ...modules.ai.contract import ModelUnavailable, NotAllowed, NotSent, cost
from ...modules.ai.register import APPLICATIONS, PATHS


class Channel:
    """Zugang einer Anwendung über einen Adapter."""

    def __init__(self, application, adapter):
        self.application, self.adapter = application, adapter

    def check(self, model):
        """Prüft Einstellungen und Erreichbarkeit. Dabei gehen keine Inhalte hinaus."""
        self.adapter.check(model)

    def ask(self, model, request):
        """``ValueError``: Die Antwort ist unbrauchbar. ``ModelUnavailable``: Es gab keine, ``NotAllowed``: Es wurde nichts gesendet."""
        content = json.dumps([list(request.messages), request.schema], ensure_ascii=False, sort_keys=True)
        reason = rules.refusal(self.application, PATHS.get(model.path))
        call = ai_store.begin_call(self.application.id, self.application.data_class, model.path, model.label, rules.RULESET, reason,
                                   hashlib.sha256(content.encode()).hexdigest(), clock.utc_now())
        if reason:
            raise NotAllowed(reason)
        price = lambda usage: cost(model.prices, *usage[:2]) if model.prices else None
        try:
            answer = self.adapter.ask(model, request)
        except ModelUnavailable as error:
            ai_store.finish_call(call, "not_sent" if isinstance(error, NotSent) else "unavailable", clock.utc_now(), cost=error.cost if model.prices else None, detail=str(error))
            raise
        except ValueError as error:
            usage = getattr(error, "usage", (0, 0, 0))
            ai_store.finish_call(call, "unusable", clock.utc_now(), usage=usage, cost=price(usage), detail=str(error))
            raise
        ai_store.finish_call(call, "answered", clock.utc_now(), served=answer.served, usage=answer.usage, cost=price(answer.usage))
        return answer


def channel(application, adapter):
    """Öffnet den Zugang für eine Anwendung aus ``register.APPLICATIONS``."""
    if application not in APPLICATIONS:
        raise LookupError(f"Die Anwendung {application} steht nicht im Verzeichnis des Modellzugangs.")
    return Channel(APPLICATIONS[application], adapter)
