"""Kennzahlen je Ablauf. Sie nennen nie Mitarbeitende, denn gemessen wird der Ablauf und nicht die Person."""
from datetime import datetime

from .register import AGENT, CLAIM_ANALYSIS, CONCLUSION, LEGAL, LETTER_READING, MARKET, MESSAGE_ANSWERS, MESSAGE_TRIAGE, OPINIONS, PROCESSES, PROPOSALS, RECOURSE, RENEWALS, SMALL_CLAIMS, WITHDRAWALS
from .sampling import SOURCES
from ..claims import recourse, small_claim_journal, small_claims

RULESET = "automatik-kennzahlen-v1"
_WITHOUT_RUNS = {WITHDRAWALS, LEGAL, OPINIONS, AGENT, CLAIM_ANALYSIS, MESSAGE_TRIAGE, MESSAGE_ANSWERS, LETTER_READING, MARKET}  # Protokoll außerhalb von job_runs
_SPAN = "recorded_at >= :start AND recorded_at < :end"
_DECIDED = f"outcome IN ('accepted', 'eligible', 'rejected', 'expired') AND {_SPAN}"
# Fälle, in denen im Zeitraum eine Person eingreifen musste
_BY_PERSON = {
    CONCLUSION: f"""SELECT COUNT(DISTINCT application_id) FROM application_decisions WHERE {_DECIDED} AND application_id IN (
        SELECT application_id FROM identity_decisions WHERE outcome IN ('manual_new', 'manual_existing', 'legacy_assignment'))""",
    RENEWALS: f"""SELECT COUNT(*) FROM termination_proposal_decisions WHERE {_SPAN} AND proposal_id IN (
        SELECT id FROM termination_proposals WHERE term_end IS NOT NULL)""",
}
_CASES = {
    CONCLUSION: f"SELECT COUNT(DISTINCT application_id) FROM application_decisions WHERE {_DECIDED}",
    WITHDRAWALS: f"SELECT COUNT(DISTINCT declaration_id) FROM withdrawal_results WHERE {_SPAN}",
}
# Widerrufe ohne passenden Vertrag klärt der Kunde oder eine Person
_BY_PERSON[WITHDRAWALS] = f"""SELECT COUNT(*) FROM withdrawal_results WHERE {_SPAN} AND outcome = 'unmatched' AND id IN (
    SELECT MAX(id) FROM withdrawal_results GROUP BY declaration_id)"""


# Bestätigte Schäden. Was die Regel nicht zusagt oder nur mitrechnet, entscheidet eine Person.
_CASES[SMALL_CLAIMS] = f"SELECT COUNT(DISTINCT claim_id) FROM claim_rule_checks WHERE {_SPAN}"
_BY_PERSON[SMALL_CLAIMS] = f"""SELECT COUNT(DISTINCT claim_id) FROM claim_rule_checks WHERE {_SPAN} AND claim_id NOT IN (
    SELECT claim_id FROM claim_rule_checks WHERE stage = 'decision' AND outcome = 'grant' AND {_SPAN})"""
# Schäden, bei denen ein Dritter haften kann. Ohne Forderung der Regel entscheidet eine Person.
_POSSIBLE = f"SELECT COUNT(DISTINCT claim_id) FROM recourse_checks WHERE {_SPAN} AND outcome IN ('missing', 'person', 'demand')"
_CASES[RECOURSE] = _POSSIBLE
_BY_PERSON[RECOURSE] = f"""{_POSSIBLE} AND claim_id NOT IN (
    SELECT claim_id FROM recourse_cases WHERE id IN (SELECT case_id FROM recourse_decisions WHERE recorded_by = '{recourse.ACTOR}' AND {_SPAN}))"""


def _seconds(row):
    return (datetime.fromisoformat(row["finished_at"]) - datetime.fromisoformat(row["recorded_at"])).total_seconds()


def _share(part, whole):
    return round(100 * part / whole, 1) if whole else None


def measure(db, start, end):
    """Kennzahlen aller Abläufe für Einträge ab ``start`` und vor ``end``."""
    span, result = {"start": start, "end": end}, {}
    count = lambda query, **more: db.execute(query, span | more).fetchone()[0]
    for code in PROCESSES:
        runs = db.execute(f"SELECT recorded_at, finished_at, checked, created, failed FROM job_runs WHERE job = :job AND {_SPAN}", span | {"job": code}).fetchall()
        finished = [_seconds(row) for row in runs if row["finished_at"]]
        cases = count(_CASES.get(code) or f"SELECT COUNT(*) FROM ({SOURCES[code][1]}) WHERE {_SPAN}", process=code) if code in SOURCES else None
        by_person = count(_BY_PERSON[code]) if code in _BY_PERSON else 0
        total = cases + (by_person if code == RENEWALS else 0) if cases is not None else None
        reviewed = dict(db.execute(f"""
            SELECT outcome, COUNT(*) FROM automation_sample_results WHERE {_SPAN} AND sample_id IN (SELECT id FROM automation_samples WHERE process = :code)
            GROUP BY outcome""", span | {"code": code}).fetchall())
        result[code] = {
            "runs": None if code in _WITHOUT_RUNS else len(runs), "seconds": round(sum(finished) / len(finished), 1) if finished else None, "failed": None if code in _WITHOUT_RUNS else sum(row["failed"] or 0 for row in runs),
            "cases": total, "without_person": None if total is None or code == PROPOSALS else _share(total - by_person, total),
            "pauses": count(f"SELECT COUNT(*) FROM automation_switches WHERE process = :code AND state = 'paused' AND {_SPAN}", code=code),
            "releases": count(f"SELECT COUNT(*) FROM automation_releases WHERE process = :code AND origin = 'person' AND {_SPAN}", code=code),
            "samples": {"correct": reviewed.get("correct", 0), "deviation": reviewed.get("deviation", 0),
                        "open": count("SELECT COUNT(*) FROM automation_samples s WHERE process = :code AND recorded_at < :end AND NOT EXISTS ("
                                      "SELECT 1 FROM automation_sample_results r WHERE r.sample_id = s.id AND r.recorded_at < :end)", code=code)}}
    return result


def deviations(db, start, end):
    """Wie oft Personen einem Vorschlag der App nicht folgten."""
    span = {"start": start, "end": end}
    proposals = db.execute(f"SELECT COUNT(*), COALESCE(SUM(outcome = 'rejected'), 0) FROM termination_proposal_decisions WHERE {_SPAN}", span).fetchone()
    reasons = db.execute(f"SELECT COUNT(*), COALESCE(SUM(suggested = 0), 0) FROM case_reasons WHERE {_SPAN}", span).fetchone()
    analyses = db.execute(f"""SELECT COUNT(*), COALESCE(SUM(outcome <> 'accepted'), 0) FROM claim_analysis_reviews WHERE {_SPAN}
                              AND id IN (SELECT MAX(id) FROM claim_analysis_reviews GROUP BY finding_id)""", span).fetchone()
    marks = db.execute(f"""SELECT COUNT(*), COALESCE(SUM(m.matter NOT IN (SELECT value FROM json_each(r.matters))), 0) FROM message_marks m JOIN message_reviews r ON r.id = (
        SELECT MIN(id) FROM message_reviews WHERE conversation_id = m.conversation_id AND entry_id >= m.entry_id)
        WHERE r.recorded_at >= :start AND r.recorded_at < :end""", span).fetchone()
    places = db.execute(f"SELECT COUNT(*), COALESCE(SUM(outcome = 'dismissed'), 0) FROM proceeding_letter_checks WHERE outcome <> 'done' AND {_SPAN}", span).fetchone()
    compared = [item["verdict"] for item in small_claim_journal.comparisons(db, start, end)]
    hints = small_claim_journal.hint_figures(db, start, end)
    return [{"code": code, "label": label, "decided": decided, "deviating": other, "share": _share(other, decided)} for code, label, (decided, other) in (
        ("termination-proposals", "Kündigungsvorschläge, die abgelehnt wurden", proposals),
        ("decision-reasons", "Begründungen, die nicht vorgeschlagen waren", reasons),
        ("claim-analyses", "Vorschläge der Schadenauswertung, die berichtigt oder verworfen wurden", analyses),
        ("message-marks", "Hinweise zu Nachrichten, die eine Person nicht bestätigt hat", marks),
        ("letter-places", "Mögliche Fristen in Schreiben, die keine waren", places),
        ("small-claims", "Kleine Schäden, die eine Person anders entschieden hat als die mitrechnende Regel", (len(compared), len(compared) - compared.count("same"))),
        *((f"claim-hint-{kind}", f"Auffälligkeit „{small_claims.HINT_LABELS[kind]}“, die harmlos war", found) for kind, found in hints.items()))]
