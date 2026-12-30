"""Lesbare Fassung des Projektstands für das Repository. Sie entsteht aus derselben Datei wie die Seite der Webapp."""
from . import DOCS

TARGET = DOCS / "projektstand.md"


def _cell(text):
    return str(text).replace("|", "\\|") or "–"


def _links(names):
    return ", ".join(f"[{name.removesuffix('.md')}]({name})" for name in names) or "–"


def _dated(item):
    return item["state"]["label"] + (f" am {'.'.join(reversed(item['date'].split('-')))}" if item["date"] else "")


def _table(head, rows):
    return ["| " + " | ".join(head) + " |", "| " + " | ".join("---" for _ in head) + " |", *("| " + " | ".join(row) + " |" for row in rows), ""]


def render(data):
    """Markdown mit derselben Reihenfolge wie in der Webapp: zuerst, was auf eine Person wartet."""
    lines = ["# Projektstand", "", "Automatisch erzeugt aus `backend/project_status/stand.toml`, nicht von Hand ändern. "
             "Pflege und Bedeutung der Zustände: [Änderungsplanung](aenderungsplanung.md). In der Webapp: **Technischer Arbeitsplatz → Projektstand**.", "",
             f"**{data['done']} von {data['total']} Schritten sind fertig.**", "", "## Wartet auf dich", ""]
    lines += [f"- **{item['title']}** (Rolle `{item['role']}`, {item['where']}). {item['why']}" for item in data["todos"]]
    lines += ["", "Offene Entscheidungen, die wichtigsten zuerst:", ""]
    lines += _table(("Nr.", "Frage", "Vorschlag", "Hält auf"), ((item["id"], _cell(item["question"]), _cell(item["answer"]),
                    ", ".join(f"Schritt {number}" for number in item["holds"]) or "–") for item in data["open_decisions"]))
    for group in data["groups"]:
        lines += [f"## {group['label']}", ""]
        if not group["steps"]:
            lines += ["Keine Schritte.", ""]
        elif group["id"] == "done":
            lines += _table(("Schritt", "Inhalt", "Bereich", "Anmerkung", "Beschreibung"), ((str(step["id"]), _cell(step["title"]), _cell(step["area"]),
                            _cell(step["rest"]), _links(step["docs"])) for step in group["steps"]))
        else:
            lines += _table(("Schritt", "Inhalt", "Umfang", "Offen", "Wartet auf", "Modell", "Plan"), ((str(step["id"]), _cell(step["title"]), _cell(step["size"]),
                            _cell(step["rest"]), _cell(", ".join(item["ref"] or item["text"] for item in step["blockers"])), _cell(step["model"]), _links(step["docs"])) for step in group["steps"]))
    lines += ["## Entscheidungen", ""]
    lines += _table(("Nr.", "Frage", "Stand", "Antwort", "Einzelheiten"), ((item["id"], _cell(item["question"]), _dated(item), _cell(item["answer"]),
                    _links(item["docs"])) for item in data["decisions"]))
    lines += ["## Ideen und Vorgaben", ""]
    lines += _table(("Nr.", "Bereich", "Inhalt", "Quelle", "Stand", "Schritte", "Anmerkung", "Beschreibung"), ((item["id"], _cell(item["area"]), _cell(item["title"]),
                    _cell(item["source"]), item["state"]["label"], ", ".join(map(str, item["steps"])) or "–", _cell(item["note"]), _links(item["docs"])) for item in data["entries"]))
    return "\n".join(lines).rstrip() + "\n"
