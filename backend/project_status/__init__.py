"""Projektstand: eine Datei für Schritte, Entscheidungen, Ideen und offene Aufgaben, siehe docs/aenderungsplanung.md."""
import tomllib
from pathlib import Path

SOURCE = Path(__file__).with_name("stand.toml")
DOCS = Path(__file__).parents[2] / "docs"
STEP_STATES = {"done": "Fertig", "partly": "Teilweise fertig", "approved": "Freigegeben", "proposed": "Vorschlag", "postponed": "Zurückgestellt"}
DECISION_STATES = {"decided": "Entschieden", "open": "Offen", "legal": "Zwischenregel bis zur Rechtsprüfung", "postponed": "Zurückgestellt"}
ENTRY_STATES = {"done": "Fertig", "demand": "Bei Bedarf", "operation": "Vor einem echten Betrieb nötig", "postponed": "Zurückgestellt", "rejected": "Verworfen"}
GROUPS = {"next": "Als Nächstes möglich", "blocked": "Freigegeben, aber blockiert", "proposed": "Vorschläge, noch nicht freigegeben",
          "postponed": "Zurückgestellt", "done": "Fertig"}
_REQUIRED = {"todos": ("title", "why", "where", "href", "role"), "steps": ("id", "title", "area", "state"),
             "decisions": ("id", "question", "state"), "entries": ("id", "area", "title", "source")}
_OPTIONAL = {"todos": (), "steps": ("size", "needs", "decisions", "docs", "rest", "external", "model"),
             "decisions": ("answer", "date", "docs"), "entries": ("state", "steps", "docs", "note")}


def load(path=SOURCE):
    """Inhalt der Datei mit allen Feldern. Widersprüche führen zu ``ValueError`` mit allen Fundstellen."""
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    problems = [f"Unbekannter Abschnitt: {name}" for name in raw.keys() - _REQUIRED.keys()]
    data = {}
    for kind, required in _REQUIRED.items():
        data[kind] = []
        for item in raw.get(kind, []):
            name = f"{kind} {item.get('id', item.get('title', '?'))}"
            problems += [f"{name}: {field} fehlt" for field in required if not item.get(field)]
            problems += [f"{name}: unbekanntes Feld {field}" for field in item.keys() - {*required, *_OPTIONAL[kind]}]
            blank = {field: [] if field in ("needs", "decisions", "docs", "steps") else "" for field in (*required, *_OPTIONAL[kind])}
            data[kind].append(blank | item)
    if not problems:
        problems = _contradictions(data) + _unlocated(data)
        for kind in ("steps", "decisions", "entries"):
            for item in data[kind]:
                item["docs"] = [_locate(name) for name in item["docs"]]
    if problems:
        raise ValueError("\n".join(problems))
    return data


def _locate(name):
    """Pfad eines Dokuments unter ``docs``, relativ dazu. Der Name genügt, die Ordner sind nur Ablage. Ein unbekannter oder mehrdeutiger Name bleibt wie er ist."""
    found = sorted(path.relative_to(DOCS).as_posix() for path in DOCS.rglob(name))
    return found[0] if len(found) == 1 else name


def _unlocated(data):
    """Dokumente, die es nicht gibt oder doppelt gibt."""
    found = []
    for kind in ("steps", "decisions", "entries"):
        for item in data[kind]:
            for name in item["docs"]:
                matches = list(DOCS.rglob(name))
                if len(matches) != 1:
                    found.append(f"{kind} {item.get('id', '?')}: Dokument {name} gibt es {'nicht' if not matches else 'mehrfach'}")
    return found


def _contradictions(data):
    found = []
    for kind in ("steps", "decisions", "entries"):
        ids = [item["id"] for item in data[kind]]
        found += [f"{kind} {number}: Nummer mehrfach vergeben" for number in sorted({i for i in ids if ids.count(i) > 1}, key=str)]
    steps, decisions = _by_id(data["steps"]), _by_id(data["decisions"])
    for step in steps.values():
        name = f"Schritt {step['id']}"
        found += [f"{name}: unbekannter Zustand {step['state']}"] if step["state"] not in STEP_STATES else []
        found += [f"{name}: unbekannter Schritt {number}" for number in step["needs"] if number not in steps]
        found += [f"{name}: unbekannte Entscheidung {code}" for code in step["decisions"] if code not in decisions]
        if step["state"] == "partly" and not step["rest"]:
            found.append(f"{name}: teilweise fertig, aber ohne offenen Rest")
        if step["state"] == "done":
            found += [f"{name}: fertig, obwohl Schritt {number} nicht begonnen ist" for number in step["needs"]
                      if number in steps and steps[number]["state"] not in ("done", "partly")]
            found += [f"{name}: fertig, obwohl {code} offen ist" for code in step["decisions"] if code in decisions and decisions[code]["state"] == "open"]
    if not found and (loop := _loop(steps)):
        found.append(f"Schritte warten aufeinander: {', '.join(map(str, loop))}")
    for item in decisions.values():
        if item["state"] not in DECISION_STATES:
            found.append(f"{item['id']}: unbekannter Zustand {item['state']}")
        elif item["state"] != "open" and not item["answer"]:
            found.append(f"{item['id']}: ohne Antwort, aber nicht offen")
    for item in data["entries"]:
        if bool(item["steps"]) == bool(item["state"]):
            found.append(f"{item['id']}: braucht entweder Schritte oder einen eigenen Zustand")
        elif item["state"] and item["state"] not in ENTRY_STATES:
            found.append(f"{item['id']}: unbekannter Zustand {item['state']}")
        found += [f"{item['id']}: unbekannter Schritt {number}" for number in item["steps"] if number not in steps]
    return found


def _by_id(items):
    return {item["id"]: item for item in items}


def _loop(steps):
    """Schritte, die sich gegenseitig voraussetzen, sonst eine leere Liste."""
    waiting = {number: set(step["needs"]) for number, step in steps.items()}
    while ready := [number for number, needs in waiting.items() if not needs & waiting.keys()]:
        for number in ready:
            del waiting[number]
    return sorted(waiting)


def _blockers(step, steps, decisions):
    return ([{"ref": f"Schritt {number}", "text": steps[number]["title"]} for number in step["needs"] if steps[number]["state"] != "done"]
            + [{"ref": code, "text": decisions[code]["question"]} for code in step["decisions"] if decisions[code]["state"] in ("open", "postponed")]
            + ([{"ref": "", "text": step["external"]}] if step["external"] else []))


def _entry_state(entry, steps):
    """Der Stand einer Idee folgt aus ihren Schritten. So wird er nie doppelt gepflegt."""
    if entry["state"]:
        return {"id": entry["state"], "label": ENTRY_STATES[entry["state"]]}
    states = {steps[number]["state"] for number in entry["steps"]}
    state = states.pop() if len(states) == 1 else "partly" if states & {"done", "partly"} else "approved" if "approved" in states else "proposed"
    return {"id": state, "label": STEP_STATES[state]}


def overview(data=None):
    """Stand für Webapp und Dokument: abgeleitete Gruppen, Hindernisse und was eine offene Entscheidung aufhält."""
    data = data or load()
    steps, decisions = _by_id(data["steps"]), _by_id(data["decisions"])
    shown = []
    for step in data["steps"]:
        blockers = [] if step["state"] == "done" else _blockers(step, steps, decisions)
        group = step["state"] if step["state"] in ("done", "proposed", "postponed") else "blocked" if blockers else "next"
        shown.append(step | {"state": {"id": step["state"], "label": STEP_STATES[step["state"]]}, "blockers": blockers, "group": group})
    answers = [item | {"date": str(item["date"]), "state": {"id": item["state"], "label": DECISION_STATES[item["state"]]},
                       "holds": [step["id"] for step in data["steps"] if step["state"] != "done" and item["id"] in step["decisions"]]} for item in data["decisions"]]
    return {"groups": [{"id": key, "label": label, "steps": [step for step in shown if step["group"] == key]} for key, label in GROUPS.items()],
            "total": len(shown), "done": sum(step["group"] == "done" for step in shown), "todos": data["todos"],
            "open_decisions": sorted((item for item in answers if item["state"]["id"] == "open"), key=lambda item: -len(item["holds"])),
            "decisions": answers, "entries": [entry | {"state": _entry_state(entry, steps)} for entry in data["entries"]]}
