"""Welches Modell einer Anwendung zugeordnet werden kann, und warum ein anderes gesperrt ist.

Webapp und Schnittstelle nutzen dieselbe Prüfung. Der Modellzugang ``gateway`` prüft Freigabe, Zuordnung und Schalter vor jeder Anfrage erneut.
"""
from ..database import ai_store, clock, legal_store
from ..modules.ai import rules
from ..modules.ai.contract import ModelSettings, ModelUnavailable
from ..modules.ai.register import APPLICATIONS, DATA_CLASSES, PATHS
from .models import external, gateway, own_server

# Je arbeitender Anwendung, ob das Modell seine Messung bestanden hat. Ohne Eintrag ist kein Modell wählbar.
MEASURED = {"legal-interpretation": legal_store.model_released, "legal-review": legal_store.model_released}
NOT_MEASURED = "Diese Fassung des Modells hat die Prüffälle noch nicht bestanden."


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
    if not (application.id in MEASURED and MEASURED[application.id](model.label)):
        found.append(NOT_MEASURED)
    return [reason for reason in found if reason]


def _state(application, assigned, models):
    """Ob die Anwendung arbeiten kann, und sonst der Grund."""
    if application.measuring:
        return True, "Misst Modelle und braucht keine Zuordnung."
    if not assigned:
        return False, "Kein Modell zugeordnet."
    model = next((model for model in models if (model.path, model.label) == assigned), None)
    if model is None:
        return False, "Das zugeordnete Modell ist nicht mehr eingerichtet."
    reason = gateway.obstacle(application, model) or next(iter(obstacles(application, model, clock.utc_now())), "")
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
