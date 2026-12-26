"""Schreiben an den Kunden am Ende eines eigenen Mahnbescheids oder einer eigenen Klage. Vor einem echten Betrieb rechtlich zu prüfen."""
VERSION = "forderung-demo-v1"
TITLE = "Ergebnis zu unserer Forderung"


def result(recovery, item, *, still, content=None, changes=()):
    """``still`` ist der danach noch offene Betrag der eingereichten Forderungen."""
    where = f"{item['kind_label']}, {item['body']}" + (f", Aktenzeichen {item['reference']}" if item["reference"] else "")
    return [f"Verfahren: {where}", f"Police: {recovery['policy_id']}", f"Eingereichte Forderung: {item['claimed_amount']} {recovery['currency']}, ohne Zinsen und Kosten",
            f"Ergebnis: {item['outcome_label']}.", *([f"Davon stehen uns zu: {item['amount']} {recovery['currency']}."] if item["amount"] else []),
            *(["", "Das ändert sich:", *changes] if changes else []), *(["", "Erläuterung:", content] if content else []), "",
            *([f"Noch offen sind {still} {recovery['currency']}. Zinsen und Kosten des Verfahrens sind darin nicht enthalten.",
               "Können Sie den Betrag nicht auf einmal zahlen, sprechen Sie uns bitte an."] if float(still) else ["Von dieser Forderung ist nichts mehr offen."]),
            "Dieses Verfahren ist beendet.", "", f"Fassung dieses Schreibens: {VERSION}"]
