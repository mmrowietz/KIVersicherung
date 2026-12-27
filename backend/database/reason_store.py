"""Pflege des Begründungskatalogs. Die Rolle internal schlägt vor, die Rolle legal gibt frei."""
from contextlib import closing

from . import clock
from .store import open_store
from ..modules.reasons import demo_catalog, journal, preparation, templates


class UnknownReason(LookupError):
    pass


def overview(path=None):
    """Alle Fassungen mit Nutzung, offene Freitexte und was sich in einer Vorlage verwenden lässt."""
    with closing(open_store(path)) as db:
        used = journal.usage(db)
        return {"reasons": [dict(item, **used.get(item["id"], {"used": 0, "suggested": 0})) for item in journal.listed(db)],
                "gaps": journal.open_gaps(db), "totals": journal.totals(db), "ruleset": demo_catalog.VERSION, "preparation_ruleset": preparation.RULESET,
                "events": [{"code": code, "label": label, "outcomes": [{"code": key, "label": name} for key, (name, _) in outcomes.items()],
                            "placeholders": [{"name": name, "label": item.label, "auto": item.source == "auto"}
                                             for name, item in templates.PLACEHOLDERS.items() if code in item.events]}
                           for code, (label, outcomes) in templates.EVENTS.items()]}


def _write(action, path):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return action(db, clock.utc_now())


def _open_gap(db, number):
    if type(number) is not int or number not in {gap["id"] for gap in journal.open_gaps(db)}:
        raise UnknownReason("Dieser Freitext ist nicht offen.")
    return number


def propose(values, actor, gap=None, path=None):
    """Neue Begründung oder neue Fassung einer vorhandenen. ``gap`` ist der Freitext, aus dem der Vorschlag entstand."""
    values = templates.read(values)

    def action(db, recorded):
        known = journal.versions(db, values["code"])
        if known and (known[0]["event_code"], known[0]["outcome"]) != (values["event_code"], values["outcome"]):
            raise ValueError("Diese Kennung gehört schon zu einem anderen Vorgang oder Ausgang.")
        if any(item["state"] == "proposed" for item in known):
            raise ValueError("Zu dieser Kennung wartet schon ein Vorschlag auf Freigabe.")
        if known and all(known[-1][key] == value for key, value in values.items()):
            raise ValueError("Der Vorschlag entspricht der letzten Fassung.")
        number = gap is not None and _open_gap(db, gap)
        reason_id = journal.add(db, values, actor, recorded)
        if gap is not None:
            journal.review_gap(db, number, "proposed", reason_id, None, actor, recorded)
        return journal.find(db, reason_id)
    return _write(action, path)


def _decide(reason_id, expected, state, note, actor, path):
    def action(db, recorded):
        item = journal.find(db, reason_id)
        if item is None:
            raise UnknownReason("Begründung nicht gefunden.")
        if item["state"] != expected:
            raise ValueError(f"Diese Fassung hat den Stand „{item['state_label']}“. Das ist hier nicht möglich.")
        journal.set_state(db, reason_id, state, note, actor, recorded)
        return journal.find(db, reason_id)
    return _write(action, path)


def _note(value):
    return templates.text(value, "Eine Begründung", templates.MAX_FIELD)


def release(reason_id, actor, path=None):
    """Die Fassung steht ab sofort zur Wahl und löst die bisherige ab."""
    return _decide(reason_id, "proposed", "released", None, actor, path)


def reject(reason_id, note, actor, path=None):
    return _decide(reason_id, "proposed", "rejected", _note(note), actor, path)


def retire(reason_id, note, actor, path=None):
    """Die Begründung steht nicht mehr zur Wahl. Getroffene Entscheidungen behalten ihren Wortlaut."""
    return _decide(reason_id, "released", "retired", _note(note), actor, path)


def dismiss_gap(number, note, actor, path=None):
    note = _note(note)

    def action(db, recorded):
        journal.review_gap(db, _open_gap(db, number), "dismissed", None, note, actor, recorded)
        return {"id": number, "outcome": "dismissed"}
    return _write(action, path)
