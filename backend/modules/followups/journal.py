"""Protokoll der Regelentscheidungen: Regelversion, Eingaben, Ergebnis und Grundlage. Eingaben nennen Kennungen, Tage und Beträge, keine Namen."""
import json

from ...database.clock import business_day

ACTOR = "Regel"


def record(db, process, ruleset, subject_kind, subject_id, outcome, summary, inputs, provisions, recorded, *, policy_id=None,
           application_id=None, actor=ACTOR):
    return db.execute("""
        INSERT INTO rule_decisions (process, ruleset, subject_kind, subject_id, policy_id, application_id, outcome, summary, inputs,
                                    provisions, recorded_by, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (process, ruleset, subject_kind, str(subject_id), policy_id, application_id, outcome, summary,
          json.dumps(inputs, ensure_ascii=False, sort_keys=True), provisions, actor, recorded, business_day(recorded))).lastrowid


def of_subject(db, process, subject_kind, subject_id):
    return [dict(row) for row in db.execute(
        "SELECT * FROM rule_decisions WHERE process = ? AND subject_kind = ? AND subject_id = ? ORDER BY id",
        (process, subject_kind, str(subject_id)))]
