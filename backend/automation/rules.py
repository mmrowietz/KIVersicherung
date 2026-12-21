"""Versionierte Entscheidungen über Folgeaktionen."""

RULESET = "local-example-v1"


def decide(kind, origin):
    actions = {"PolicyCancelled": "cancellation_confirmation", "InvoiceDue": "prepare_invoice"}
    action = actions.get(kind, "unassigned")
    if kind not in actions:
        return action, "review", "Für diesen Ereignistyp ist keine Regel definiert."
    if origin != "regular":
        return action, "review", "Import, Korrektur oder Sonderfall erfordert fachliche Prüfung."
    return action, "ready", "Reguläres Ereignis für die Vorbereitung der Folgeaktion."
