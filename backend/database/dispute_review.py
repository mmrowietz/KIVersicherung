"""Bewertung und Entscheidung über Einsprüche, Rückfragen und Zwischenbescheide. Nur die zuständige, unbeteiligte Person handelt."""
from . import clock, dispute_decisions, dispute_evidence, dispute_remedies
from .dispute_store import RULES, eligible, letter, write
from .store import encode
from ..modules.claims import models
from ..modules.disputes import assessments, checkpoints, journal

_ASSESSMENT = {"points", "summary", "prospects", "amount", "recommendation"}


def _require_responsible(db, item, actor):
    if item["assignee"] != actor or actor not in eligible(db, item):
        raise ValueError("Das kann nur die zuständige Person. Bitte übernehmen Sie den Fall zuerst.")


def _choice(value, allowed, label):
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"{label} fehlt oder ist ungültig.")
    return value


def _points(required, given, sources):
    """Ergebnis und Beleg zu jedem vorgesehenen Punkt, in der Reihenfolge der Prüfliste."""
    if not isinstance(given, dict) or set(given) != {point.code for point in required}:
        raise ValueError("Bitte beurteilen Sie jeden Prüfpunkt.")
    result = []
    for point in required:
        entry = given[point.code]
        if not isinstance(entry, dict) or set(entry) != {"result", "evidence"}:
            raise ValueError("Jeder Prüfpunkt braucht Ergebnis und Beleg.")
        result.append({"code": point.code, "label": point.label, "result": _choice(entry["result"], checkpoints.RESULTS, f"Das Ergebnis zu „{point.label}“"),
                       "evidence": models.text(entry["evidence"], f"Der Beleg zu „{point.label}“", models.MAX_DESCRIPTION, required=True),
                       "sources": encode(sources[point.code])})
    return result


def assess_dispute(dispute_id, assessment, actor, path=None):
    """Speichert eine Bewertung. Frühere bleiben lesbar."""
    if not isinstance(assessment, dict) or set(assessment) != _ASSESSMENT:
        raise ValueError("Prüfpunkte, Zusammenfassung, Aussichten, Streitwert und Empfehlung werden benötigt.")
    values = {"summary": models.text(assessment["summary"], "Eine Zusammenfassung", journal.MAX_CONTENT, required=True),
              "prospects": _choice(assessment["prospects"], assessments.PROSPECTS, "Die Einschätzung der Aussichten"),
              "amount": models.amount(assessment["amount"], "Der Streitwert"),
              "recommendation": _choice(assessment["recommendation"], journal.OUTCOMES, "Die Empfehlung")}

    def action(db, item, recorded):
        _require_responsible(db, item, actor)
        required = dispute_evidence.points(db, item)
        day = dispute_decisions.describe(db, item["decision_kind"], item["decision_id"]).day or item["received_on"]
        assessments.record(db, item, _points(required, assessment["points"], dispute_evidence.sources(required, day)), values, actor, recorded)
    return write(dispute_id, action, None, path)


def _agreement(outcome, item, agreed_on, agreed_channel, today):
    if outcome != "settled":
        if agreed_on or agreed_channel:
            raise ValueError("Eine Zustimmung des Kunden gehört nur zu einem Vergleich.")
        return {"agreed_on": None, "agreed_channel": None}
    day = clock.effective_date(agreed_on)
    if not item["received_on"] <= day <= today:
        raise ValueError("Der Kunde muss dem Vergleich zwischen dem Eingang des Einspruchs und heute zugestimmt haben.")
    return {"agreed_on": day, "agreed_channel": _choice(agreed_channel, journal.CHANNELS, "Der Weg der Zustimmung")}


def decide_dispute(dispute_id, outcome, content, actor, *, remedy=None, agreed_on=None, agreed_channel=None, path=None):
    """Entscheidet, führt die Abhilfe aus und antwortet dem Kunden. Alles entsteht gemeinsam oder gar nicht."""
    _choice(outcome, journal.OUTCOMES, "Das Ergebnis")
    content = models.text(content, "Eine Begründung für den Kunden", journal.MAX_CONTENT, required=True)

    def action(db, item, recorded):
        _require_responsible(db, item, actor)
        found = assessments.of_dispute(db, dispute_id)
        problem = assessments.problem(item, found[0] if found else None, outcome, actor)
        if problem:
            raise ValueError(problem)
        chosen = dispute_remedies.read(remedy, outcome, item["decision_kind"])
        agreement = _agreement(outcome, item, agreed_on, agreed_channel, clock.business_day(recorded))
        done, lines = dispute_remedies.carry_out(db, item, outcome, chosen, actor, recorded) if chosen else (None, [])
        assessments.decide(db, item, found[0], {"outcome": outcome, "remedy": chosen and chosen["kind"], "remedy_details": chosen and encode(done),
                                                **agreement}, actor, recorded)
        journal.add(db, dispute_id, "decision", "insurer", actor, recorded, content=content)
        letter(db, item, "decision", recorded, content=content, outcome=outcome, remedy=lines, agreed_on=agreement["agreed_on"])
    return write(dispute_id, action, None, path)


def question_dispute(dispute_id, content, actor, path=None):
    """Fragt den Kunden nach fehlenden Angaben. Frist und Schutz laufen weiter."""
    content = models.text(content, "Eine Frage", journal.MAX_CONTENT, required=True)

    def action(db, item, recorded):
        _require_responsible(db, item, actor)
        journal.add(db, dispute_id, "question", "insurer", actor, recorded, content=content)
        letter(db, item, "question", recorded, content=content)
    return write(dispute_id, action, None, path)


def extend_dispute(dispute_id, due_on, content, actor, path=None):
    """Zwischenbescheid mit Grund und neuem Termin."""
    content = models.text(content, "Ein Grund für die Verzögerung", journal.MAX_CONTENT, required=True)
    due_on = clock.effective_date(due_on)

    def action(db, item, recorded):
        _require_responsible(db, item, actor)
        RULES.extended_to(due_on, item["due_on"], clock.business_day(recorded))
        journal.add(db, dispute_id, "interim", "insurer", actor, recorded, content=content, due_on=due_on)
        letter(db, item, "interim", recorded, content=content, due_on=due_on)
    return write(dispute_id, action, None, path)
