"""Stand der Rechtsprüfung für eine feste Liste von Prüfgegenständen und die Angaben für fehlende Prüfaufträge."""
STATES = {"missing": "Kein Prüfauftrag", "recheck": "Neu zu prüfen", "open": "Befund offen", "released": "Befund freigegeben"}


def overview(items, reviews):
    """``items``: Art, Kennung, Titel und Vorschriften. ``reviews``: alle Prüfaufträge, je Gegenstand zählt der jüngste."""
    latest = {}
    for review in reviews:
        key = review["subject"]["kind"], review["subject"]["code"]
        if key not in latest or review["id"] > latest[key]["id"]:
            latest[key] = review
    result = []
    for kind, code, title, provisions in items:
        review = latest.get((kind, code))
        if review is None:
            state = "missing"
        elif review["outdated"] or review["counts"]["recheck"]:
            state = "recheck"
        else:
            state = "released" if review["counts"]["released"] and not review["counts"]["proposed"] else "open"
        result.append({"code": code, "title": title, "legal_basis": provisions, "state": state, "state_label": STATES[state],
                       "review_id": review and review["id"], "orderable": review is None or bool(review["outdated"])})
    return result


def orders(kind, question, items):
    """Angaben für fehlende und veraltete Prüfaufträge aus dem Ergebnis von ``overview``."""
    return [{"kind": kind, "code": item["code"], "question": question, "provisions": item["legal_basis"]} for item in items if item["orderable"]]
