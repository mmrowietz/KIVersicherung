"""Übersicht der Mitarbeiterbeteiligung: Aufgaben, Anteil je Bereich und Stand der Rechtsprüfung geplanter Automatisierungen."""
from ..modules.law_compliance_reporting.legal import citations
from ..modules.law_compliance_reporting.legal.reviews import Subject
from . import review_status, staff_duties, staff_tasks
from .event_catalog import event_catalog

QUESTION = ("Ist die vorgeschlagene Automatisierung nach den genannten Vorschriften zulässig? Welche Bedingungen, Hinweise und "
            "Eingriffsmöglichkeiten sind nötig, und was muss ein Mensch entscheiden?")
PREFIX = "automatisierung:"


def _proposed():
    """Aufgaben, für die eine weitere Automatisierung vorgeschlagen ist."""
    return [task for task in staff_tasks.TASKS if task.verdict in ("automate", "partly")]


def subjects():
    """Prüfgegenstände für die Rechtsdatenbank. Die vorläufige Einschätzung fehlt bewusst, damit der Befund unabhängig entsteht."""
    labels = {code: event["label"] for code, event in _events().items()}
    return [Subject("workflow", PREFIX + task.code, f"Automatisierung: {task.title}", "planned", tuple(
        [("today", "Heute", task.today), ("proposal", "Vorschlag", task.proposal), ("stays", "Bleibt beim Menschen", task.stays)]
        + [(f"need-{number}", "Voraussetzung", text) for number, text in enumerate(task.needs, 1)]
        + [("events", "Vorgänge", ", ".join(labels[code] for code in task.events))])) for task in _proposed()]


def _events():
    data = event_catalog()
    return {event["code"]: event for events in (*(entry["catalog"]["events"] for entry in data["catalogs"]), data["general"]["events"]) for event in events}


def review_states(reviews):
    return review_status.overview([("workflow", PREFIX + task.code, task.title, task.provisions) for task in _proposed()], reviews)


def orders(reviews):
    return review_status.orders("workflow", QUESTION, review_states(reviews))


def _provisions(text):
    return [{"label": item.label, "act": item.act_id, "key": item.key} for item in citations.in_text(text, staff_tasks.AS_OF)]


def _choice(choices, code):
    return {"id": code, "label": choices[code][0], "description": choices[code][1]}


def _sources(sources):
    return [{"label": source.label, "href": source.href} for source in sources]


def _duty(code):
    duty = staff_duties.BY_TASK[code]
    return _choice(staff_duties.DUTIES, duty.kind) | {"text": duty.text, "provisions": _provisions(duty.provisions)}


def _areas(events):
    """Umgesetzte Vorgänge je Bereich, gezählt nach Beteiligung. ``none`` sind Vorgänge ohne Mitarbeitende."""
    result = []
    for area, label in staff_tasks.AREAS.items():
        counts = dict.fromkeys(("required", "exception", "channel", "none"), 0)
        for code, event in events.items():
            if event["category"] == area and event["state"] == "implemented":
                task = staff_tasks.task_of(code)
                counts[task.role if task else "none"] += 1
        result.append({"id": area, "label": label, "counts": counts})
    return result


def overview(reviews):
    events, states = _events(), {item["code"]: item for item in review_states(reviews)}
    tasks = [{"code": task.code, "area": task.area, "title": task.title, "role": _choice(staff_tasks.ROLES, task.role),
              "verdict": _choice(staff_tasks.VERDICTS, task.verdict), "legal": _choice(staff_tasks.LEGAL, task.legal), "legal_text": task.legal_text,
              "duty": _duty(task.code),
              "provisions": _provisions(task.provisions), "today": task.today, "proposal": task.proposal, "stays": task.stays, "needs": list(task.needs),
              "recommended": task.recommended, "review": states.get(PREFIX + task.code),
              "events": [{"code": code, "label": events[code]["label"], "state": events[code]["state"]} for code in task.events]} for task in staff_tasks.TASKS]
    return {"version": staff_tasks.VERSION, "as_of": staff_tasks.AS_OF, "notice": staff_tasks.NOTICE, "areas": _areas(events), "tasks": tasks,
            "roles": [_choice(staff_tasks.ROLES, code) for code in staff_tasks.ROLES], "verdicts": [_choice(staff_tasks.VERDICTS, code) for code in staff_tasks.VERDICTS],
            "duties": [_choice(staff_duties.DUTIES, code) for code in staff_duties.DUTIES],
            "principles": [{"title": item.title, "text": item.text, "provisions": _provisions(item.provisions), "sources": _sources(item.sources)}
                           for item in staff_tasks.PRINCIPLES]}
