"""Gutachten zur Automatisierung: Zuschnitt, Texte im Repository und Übersicht für die Webapp."""
import tomllib
from pathlib import Path

from ...modules.law_compliance_reporting.legal import opinions
from ..event_catalog import event_catalog
from .scope import AREAS, KINDS, OF_EVENT, SCOPES, VERSION, subjects

TEXTS = Path(__file__).with_name("texts")
NOTICE = "KI-erstellt, nicht juristisch geprüft. Ein Gutachten schaltet keine Automatisierung frei."


def read(code):
    """Text eines Gutachtens aus dem Repository, sonst ``None``. Ein unvollständiger Text führt zu ``ValueError``."""
    path = TEXTS / f"{SCOPES[code].code.lower()}.toml"
    if not path.is_file():
        return None
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise ValueError(f"Die Datei ist nicht lesbar: {error}") from None
    opinion = opinions.check(data)
    scope, rated = SCOPES[code], [rating["event"] for rating in opinion.ratings]
    if scope.events and sorted(rated) != sorted(scope.events):
        raise ValueError("Die Einstufungen nennen nicht genau die Vorgänge des Zuschnitts.")
    if not scope.events and any(rated):
        raise ValueError("Dieses Gutachten umfasst keine Vorgänge des Katalogs.")
    if scope.kind == "missing" and not rated:
        raise ValueError("Ein Gutachten zu einem fehlenden Prozess stuft dessen Schritte ein.")
    if set(opinion.builds_on) - {item.code for item in SCOPES.values() if item.kind == "basis"} or code in opinion.builds_on:
        raise ValueError("Ein Gutachten baut nur auf anderen Grundlagen auf.")
    return opinion


def _labels():
    data = event_catalog()
    return {event["code"]: event for events in (*(entry["catalog"]["events"] for entry in data["catalogs"]), data["general"]["events"]) for event in events}


def _shown(versions):
    """Maßgeblich ist die freigegebene Fassung, sonst der jüngste offene Vorschlag, sonst die jüngste Fassung."""
    for wanted in (("released", "recheck"), ("proposed",)):
        if found := next((item for item in versions if item["state"]["id"] in wanted), None):
            return found
    return versions[0] if versions else None


def _summary(scope, versions, obstacle, events):
    shown = _shown(versions)
    ratings = shown["ratings"] if shown and shown["state"]["id"] in opinions.OPEN else []
    levels = {rating["event"]: rating["level"] for rating in ratings}
    waiting = next((item["id"] for item in versions if item["state"]["id"] == "proposed" and item is not shown), None)
    return {"code": scope.code, "title": scope.title, "kind": {"id": scope.kind, "label": KINDS[scope.kind]}, "area": scope.area, "start": scope.start,
            "state": shown["state"] if shown else {"id": "blocked", "label": "Nicht übernommen"} if obstacle else {"id": "missing", "label": "Noch nicht geschrieben"},
            "obstacle": obstacle, "waiting": waiting, "short_answer": shown["short_answer"] if shown else "", "certainty": shown["certainty"] if shown else None,
            "recorded_at": shown["recorded_at"] if shown else None, "levels": [code for code in opinions.LEVELS if any(rating["level"]["id"] == code for rating in ratings)],
            "events": [{"code": code, "label": events[code]["label"], "state": events[code]["state"], "level": levels.get(code)} for code in scope.events]}


def overview(threads, obstacles):
    """``threads``: Fassungen je Kennung, neueste zuerst. ``obstacles``: Warum ein Text noch nicht übernommen ist."""
    events = _labels()
    items = [_summary(scope, threads.get(code, []), obstacles.get(code, ""), events) for code, scope in SCOPES.items()]
    levels = {event["code"]: event["level"]["id"] if event["level"] else "none" for item in items for event in item["events"]}
    areas = []
    for area, label in AREAS.items():
        found = [levels[code] for code, event in events.items() if event["category"] == area and code in levels]
        if found:
            areas.append({"id": area, "label": label, "counts": {code: found.count(code) for code in (*opinions.LEVELS, "none")}})
    return {"version": VERSION, "notice": NOTICE, "opinions": items, "areas": areas, "area_labels": AREAS, "kinds": KINDS,
            "levels": [{"id": code, "label": label, "description": text} for code, (label, text) in opinions.LEVELS.items()]}


def details(code, threads, obstacle):
    """Ein Gutachten mit allen Fassungen. Verweist es auf nicht freigegebene Grundlagen, steht es unter Vorbehalt."""
    events, scope = _labels(), SCOPES[code]
    released = {basis for basis, versions in threads.items() if any(item["state"]["id"] == "released" for item in versions)}
    versions = [version | {"reservation": [f"{basis} {SCOPES[basis].title}" for basis in version["builds_on"] if basis not in released],
                           "basis": [{"code": basis, "title": SCOPES[basis].title} for basis in version["builds_on"]],
                           "ratings": [rating | {"title": rating["title"] or (events[rating["event"]]["label"] if rating["event"] in events else rating["event"])} for rating in version["ratings"]]}
                for version in threads.get(code, [])]
    return _summary(scope, threads.get(code, []), obstacle, events) | {"versions": versions, "notice": NOTICE, "area_label": AREAS[scope.area]}
