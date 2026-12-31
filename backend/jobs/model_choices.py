"""Welches Modell einer Anwendung zugeordnet werden kann, und warum ein anderes gesperrt ist.

Webapp und Schnittstelle nutzen dieselbe Prüfung. Der Modellzugang ``gateway`` prüft Freigabe, Zuordnung und Schalter vor jeder Anfrage erneut.
"""
import math

from ..database import ai_store, clock, measurement_store
from ..modules.ai import rules
from ..modules.ai.contract import ModelSettings, ModelUnavailable
from ..modules.ai.register import APPLICATIONS, DATA_CLASSES, PATHS
from . import case_sets
from .models import external, gateway, own_server


def adapter(model, limit=math.inf):
    """Zugang zum Modell. ``limit`` begrenzt die Kosten externer Anfragen zusätzlich zum Monatsbudget."""
    return own_server if model.path in own_server.PLACES else external.Access(limit)


def candidates():
    """Alle eingerichteten Modelle: das eigene, falls eingestellt, und die der externen Anbieter."""
    try:
        own = own_server.configured()
    except ModelSettings:
        own = None
    return ([own] if own else []) + list(external.MODELS)


def obstacles(application, model, now):
    """Alle Gründe, aus denen das Modell nicht wählbar ist. Der Schalter gehört nur beim eigenen Server dazu, denn aus lässt er sich nicht prüfen."""
    path, own = PATHS[model.path], model.path in own_server.PLACES
    found = [rules.refusal(application, path)]
    if rules.needs_release(application.data_class, path):
        found.append(rules.unreleased(ai_store.path_reviews(application.data_class, now)[path.id]["state"]))
    if own:
        found.append(gateway.blocked(model))
    elif problem := external.missing(external.PROVIDERS[model.provider]):
        found.append(f"{problem}.")
    found.append(measurement_store.obstacle(application.id, model.path, model.label, case_sets.basis(application.id)))
    return [reason for reason in found if reason]


def working(application, assigned=None, models=None):
    """Zugeordnetes Modell einer Anwendung und der Grund, aus dem es gerade nicht arbeiten darf. Ohne Grund ist sie bereit."""
    application, now = APPLICATIONS[application], clock.utc_now()
    assigned = assigned or ai_store.assignments().get(application.id)
    if not assigned:
        return None, "Der Anwendung ist unter KI-Modelle im Technischen Arbeitsplatz kein Modell zugeordnet."
    model = next((model for model in models or candidates() if (model.path, model.label) == assigned), None)
    if model is None:
        try:
            own_server.configured()
        except ModelSettings as error:
            if assigned[0] in own_server.PLACES:
                return None, str(error)
        return None, f"Das zugeordnete Modell {assigned[1]} ist nicht mehr eingerichtet."
    reasons = (gateway.obstacle(application, model), *obstacles(application, model, now), ai_store.budget_hold(application.id, *assigned, now) if model.prices else "")
    return model, next(filter(None, reasons), "")


def _state(application, assigned, models):
    """Ob die Anwendung arbeiten kann, und sonst der Grund."""
    if application.measuring:
        return True, "Misst Modelle und braucht keine Zuordnung."
    if not assigned:
        return False, "Kein Modell zugeordnet."
    _, reason = working(application.id, assigned, models)
    return not reason, reason or "Bereit."


def overview():
    """Je Anwendung Datenklasse, Zuordnung, Zustand und alle Modelle mit ihren Sperrgründen."""
    models, assigned, now, result = candidates(), ai_store.assignments(), clock.utc_now(), []
    for item in APPLICATIONS.values():
        chosen = assigned.get(item.id)
        ready, state = _state(item, chosen, models)
        result.append({"id": item.id, "name": item.name, "data_class": DATA_CLASSES[item.data_class], "measuring": item.measuring, "ready": ready, "state": state,
                       "assigned": chosen and {"path": chosen[0], "path_name": PATHS[chosen[0]].name if chosen[0] in PATHS else chosen[0], "model": chosen[1]},
                       "choices": [] if item.measuring else [{"path": model.path, "path_name": PATHS[model.path].name, "model": model.label,
                                                              "obstacles": obstacles(item, model, now)} for model in models]})
    return result


def assign(application, path, model, reason, actor):
    """Ordnet ein wählbares Modell zu. Leerer Weg und leeres Modell beenden die Zuordnung."""
    if not all(isinstance(value, str) for value in (application, path, model)) or bool(path) != bool(model):
        raise ValueError("Bitte Anwendung, Weg und Modell angeben.")
    if application not in APPLICATIONS or APPLICATIONS[application].measuring:
        raise LookupError("Dieser Anwendung wird kein Modell zugeordnet.")
    now = clock.utc_now()
    if path:
        found = next((item for item in candidates() if (item.path, item.label) == (path, model)), None)
        if found is None:
            raise ValueError("Dieses Modell ist nicht eingerichtet.")
        if reasons := obstacles(APPLICATIONS[application], found, now):
            raise ValueError(" ".join(reasons))
        if path in own_server.PLACES:
            try:
                gateway.channel("legal-model-check", own_server).check(found)  # Wählbar ist nur ein Modell, das dort läuft (E50). Es gehen keine Inhalte hinaus.
            except ModelUnavailable as error:
                raise ValueError(str(error)) from None
    ai_store.assign(application, path, model, reason, actor, now)
