"""Gewählte Begründung: eine freigegebene Fassung des Katalogs oder ein Freitext, wenn keine passt."""
from . import templates


def read(value):
    """``code`` ist leer, wenn keine Begründung passt. Dann nennt die Person den Text und was dem Katalog fehlt."""
    if not isinstance(value, dict) or "code" not in value:
        raise ValueError("Bitte eine Begründung aus dem Katalog wählen.")
    if value["code"] is None:
        if set(value) != {"code", "text", "missing"}:
            raise ValueError("Ein Freitext nennt den Text und was im Katalog fehlt.")
        return {"code": None, "text": templates.text(value["text"], "Eine Begründung", templates.MAX_WORDING),
                "missing": templates.text(value["missing"], "Die Angabe, was im Katalog fehlt,", templates.MAX_FIELD)}
    if set(value) != {"code", "version", "fields"} or not isinstance(value["code"], str) or type(value["version"]) is not int:
        raise ValueError("Eine Begründung aus dem Katalog nennt Kennung, Fassung und Angaben.")
    return dict(value)


def resolve(case, key, event_code, outcome, value):
    """Prüft die Wahl gegen den Fall und setzt den Wortlaut zusammen. ``key`` ist der Teilschaden oder der Vertrag."""
    value = read(value)
    target = next((item for item in case["targets"] if item["key"] == key and event_code in item["events"]), None)
    if target is None or outcome not in templates.outcomes(event_code):
        raise ValueError("Zu dieser Entscheidung gibt es keine Aufbereitung.")
    base = {"event_code": event_code, "outcome": outcome}
    if value["code"] is None:
        return base | {"reason_id": None, "suggested": False, "fields": {}, "text": value["text"], "missing": value["missing"]}
    found = next((item for item in case["reasons"] if (item["code"], item["version"], item["event_code"], item["outcome"])
                  == (value["code"], value["version"], event_code, outcome)), None)
    if found is None:
        raise ValueError("Diese Begründung gibt es für dieses Ergebnis nicht oder nicht mehr. Bitte neu wählen.")
    suggested = any((item["code"], item["version"]) == (found["code"], found["version"]) for item in target["suggestions"])
    return base | {"reason_id": found["id"], "suggested": suggested, "fields": value["fields"], "missing": None,
                   "text": templates.render(found["text"], value["fields"], target["values"], target["choices"])}
