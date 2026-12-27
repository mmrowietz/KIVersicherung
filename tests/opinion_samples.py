"""Erfundene Gutachten als Dateien, wie sie in ``backend/processes/opinions/texts`` liegen."""
import json

from backend.processes.opinions import SCOPES, subjects

VVG = {"kind": "provision", "act": "vvg", "key": "p28", "quote": "Text der Vorschrift.", "direction": "supports"}
DECISION = {"kind": "decision", "id": "KORE1", "place": "Rn. 2", "quote": "Nach § 28 Abs. 2 VVG ist er frei.", "direction": "limits"}


def opinion(code, *, level="2", sources=(VVG,), marks=None, **changes):
    marks = " ".join(f"[{number}]" for number in (marks or range(1, len(sources) + 1)))
    ratings = [{"event": event, "title": "", "level": level, "reason": "So steht es im Gesetz.", "provisions": "§ 28 VVG"} for event in SCOPES[code].events]
    if SCOPES[code].kind == "missing":
        ratings = [{"event": "", "title": "Meldung abgeben", "level": level, "reason": "So steht es im Gesetz.", "provisions": "§ 28 VVG"}]
    return {"written_on": "2026-12-20", "model": "testmodell", "subject": subjects()[code], "certainty": "medium", "builds_on": [], "question": "Verlangt das Gesetz eine Person?",
            "short_answer": f"Nur in bestimmten Fällen {marks}.", "facts": "Der Ablauf ist erfunden.", "counter": "Eine andere Ansicht ist möglich.", "minimum": "Eine Person prüft die Ablehnung.",
            "own_rules": "", "changes": "", "open_points": "", "sections": [{"title": "Wortlaut", "text": "Die Vorschrift ist klar.", "result": "Eine Regel genügt meist."}],
            "ratings": ratings, "sources": [dict(item) for item in sources]} | changes


def toml(data):
    """JSON-Zeichenketten sind auch gültige TOML-Zeichenketten."""
    tables = {name: value for name, value in data.items() if value and isinstance(value, list) and isinstance(value[0], dict)}
    lines = [f"{name} = {json.dumps(value, ensure_ascii=False)}" for name, value in data.items() if name not in tables]
    for name, items in tables.items():
        for item in items:
            lines += [f"[[{name}]]", *(f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in item.items())]
    return "\n".join(lines) + "\n"


def write(folder, code, **changes):
    (folder / f"{code.lower()}.toml").write_text(toml(opinion(code, **changes)), encoding="utf-8")
