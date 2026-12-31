"""Protokoll der Schadenauswertungen: Läufe mit Eingabe, Ergebnisse, Vorschläge und ihre Prüfung. Einträge kommen nur hinzu."""
import json

from . import analysis
from ...database.clock import business_day

_RUN = """SELECT r.*, e.outcome, e.extraction_model, e.coverage_model, e.milliseconds, e.detail, e.recorded_at AS finished_at
          FROM claim_analysis_runs r LEFT JOIN claim_analysis_results e ON e.run_id = r.id"""


def _questions(row):
    try:
        return json.loads(row["open_questions"] or "[]")
    except ValueError:
        return []  # Nach einem Löschlauf


def _insert(db, table, values, actor, recorded):
    values = {**values, "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", tuple(values.values())).lastrowid


def content(run):
    """Gespeicherte Eingabe, ``None`` nach einem Löschlauf."""
    try:
        return json.loads(run["input"])
    except ValueError:
        return None


def runs(db, claim_id):
    """Läufe zu einem Schaden, der neueste zuerst."""
    return [dict(row) for row in db.execute(f"{_RUN} WHERE r.claim_id = ? ORDER BY r.id DESC", (claim_id,))]


def waiting(db):
    """Läufe ohne Ergebnis, der älteste zuerst."""
    return [dict(row) for row in db.execute(f"{_RUN} WHERE e.run_id IS NULL ORDER BY r.id")]


def add_run(db, claim_id, data, actor, recorded):
    return _insert(db, "claim_analysis_runs", {"claim_id": claim_id, "ruleset": analysis.RULESET, "input": json.dumps(data, ensure_ascii=False),
                                               "input_sha256": analysis.checksum(data), "invented": 1}, actor, recorded)


def finished(db, run_id):
    return db.execute("SELECT 1 FROM claim_analysis_results WHERE run_id = ?", (run_id,)).fetchone() is not None


def add_result(db, run_id, outcome, models, milliseconds, detail, findings, product_version, actor, recorded):
    """``findings``: je Teilschaden die geprüften Merkmale und die Einschätzung."""
    _insert(db, "claim_analysis_results", {"run_id": run_id, "outcome": outcome, "extraction_model": models[0], "coverage_model": models[1],
                                           "milliseconds": milliseconds, "detail": detail or None}, actor, recorded)
    for item_id, found in findings.items():
        for finding in found:
            questions = finding.get("open_questions")
            number = _insert(db, "claim_analysis_findings", {
                "run_id": run_id, "item_id": item_id, **{name: finding[name] for name in ("code", "value", "confidence", "source", "start", "length")},
                "explanation": finding.get("explanation"), "open_questions": None if questions is None else json.dumps(questions, ensure_ascii=False)}, actor, recorded)
            for term in finding.get("terms", ()):
                _insert(db, "claim_analysis_coverage_terms", {"finding_id": number, "term_id": term["term"], "product_version": product_version,
                                                              **{name: term[name] for name in ("start", "length", "effect", "reasoning")}}, actor, recorded)


def findings(db, run_id):
    """Vorschläge eines Laufs mit Bestimmungen und geltender Prüfung."""
    result = [dict(row, open_questions=_questions(row), terms=[], review=None) for row in db.execute("SELECT * FROM claim_analysis_findings WHERE run_id = ? ORDER BY id", (run_id,))]
    known = {item["id"]: item for item in result}
    chosen = "(SELECT id FROM claim_analysis_findings WHERE run_id = ?)"
    for row in db.execute(f"SELECT * FROM claim_analysis_coverage_terms WHERE finding_id IN {chosen} ORDER BY id", (run_id,)):
        known[row["finding_id"]]["terms"].append(dict(row))
    for row in db.execute(f"SELECT * FROM claim_analysis_reviews WHERE finding_id IN {chosen} ORDER BY id", (run_id,)):
        known[row["finding_id"]]["review"] = {name: row[name] for name in ("outcome", "value", "reason", "recorded_by", "recorded_at")}
    return result


def add_review(db, finding_id, outcome, value, reason, actor, recorded):
    return _insert(db, "claim_analysis_reviews", {"finding_id": finding_id, "outcome": outcome, "value": value, "reason": reason}, actor, recorded)


def open_findings(found):
    """Vorschläge, die eine Person noch prüfen muss. „Nicht angegeben“ schlägt nichts vor."""
    return [item for item in found if item["review"] is None and item["value"] != analysis.NOT_STATED]


def states(db):
    """Zustand je Lauf nach dem Vorgangskatalog."""
    result = {}
    for (run_id, outcome) in db.execute("SELECT r.id, e.outcome FROM claim_analysis_runs r LEFT JOIN claim_analysis_results e ON e.run_id = r.id").fetchall():
        found = findings(db, run_id)
        proposed = any(item["value"] != analysis.NOT_STATED for item in found)
        result[run_id] = "waiting" if outcome is None else "failed" if not proposed else "proposed" if open_findings(found) else "reviewed"
    return result
