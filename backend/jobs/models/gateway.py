"""Einziger Weg einer Anwendung zu einem Sprachmodell.

Vor jeder Anfrage prüft der Zugang die Regel für Anwendung, Datenklasse und Weg, den Schalter und die Freigabe des Weges, Zuordnung und
Freigabe des Modells und das Monatsbudget. Dann schreibt er das Protokoll. Gelingt das nicht, geht nichts hinaus. Nicht innerhalb einer Datenbanktransaktion aufrufen, eine Antwort kann Minuten dauern.
"""
import hashlib
import json

from ...database import ai_store, clock
from ...modules.ai import rules
from ...modules.ai.contract import ModelUnavailable, NotAllowed, NotSent, cost
from ...modules.ai.register import APPLICATIONS, PATHS, SWITCH_OF
from .. import case_sets


def blocked(model):
    """Grund, aus dem der Schalter des Weges jede Anfrage sperrt, sonst leer."""
    switch = SWITCH_OF[PATHS[model.path].place]
    return rules.switched_off(switch, ai_store.enabled(switch))


def obstacle(application, model):
    """Grund, aus dem die Anwendung dieses Modell gerade nicht fragen darf, ohne Blick auf das Budget. Sonst leer."""
    path = PATHS[model.path]
    return rules.refusal(application, path) or ai_store.obstacle(application.id, application.data_class, path.id, model.label, clock.utc_now(), **_demands(application, path))


def _demands(application, path):
    """Messungen brauchen weder Zuordnung noch Freigabe des Modells, denn sie vergleichen Modelle."""
    return {"switch": SWITCH_OF[path.place], "release": rules.needs_release(application.data_class, path), "assigned": not application.measuring,
            "basis": None if application.measuring else case_sets.basis(application.id)}


class Channel:
    """Zugang einer Anwendung über einen Adapter."""

    def __init__(self, application, adapter):
        self.application, self.adapter = application, adapter

    def check(self, model):
        """Prüft Schalter, Freigaben, Zuordnung, Einstellungen und Erreichbarkeit. Dabei gehen keine Inhalte hinaus."""
        if reason := obstacle(self.application, model):
            raise NotAllowed(reason)
        self.adapter.check(model)

    def ask(self, model, request):
        """``ValueError``: Die Antwort ist unbrauchbar. ``ModelUnavailable``: Es gab keine, ``NotAllowed``: Es wurde nichts gesendet."""
        content = json.dumps([list(request.messages), request.schema], ensure_ascii=False, sort_keys=True)
        path = PATHS.get(model.path)
        reason = rules.refusal(self.application, path)
        worst = self.adapter.worst(model, request) if model.prices and not reason else 0.0
        call, reason = ai_store.begin_call(self.application.id, self.application.data_class, model.path, model.label, rules.RULESET, reason,
                                           hashlib.sha256(content.encode()).hexdigest(), clock.utc_now(), worst=worst, **({} if reason else _demands(self.application, path)))
        if reason:
            raise NotAllowed(reason)

        def permit():
            """Vor jeder Wiederholung: Schalter, Freigaben oder Zuordnung können sich geändert haben."""
            if off := obstacle(self.application, model):
                raise NotSent(off)
        price = lambda usage: cost(model.prices, *usage[:2]) if model.prices else None
        try:
            answer = self.adapter.ask(model, request, permit)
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
