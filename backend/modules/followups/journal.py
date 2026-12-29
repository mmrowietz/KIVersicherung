"""Protokoll der Regelentscheidungen: Regelversion, Eingaben, Ergebnis und Grundlage. Eingaben nennen Kennungen, Tage und Beträge, keine Namen.

``customer_id`` steht bei Entscheidungen zu einem Kunden ohne Bezug zu einem Vertrag oder Antrag.
"""
import json

from ...database.clock import business_day

ACTOR = "Regel"


def record(db, process, ruleset, subject_kind, subject_id, outcome, summary, inputs, provisions, recorded, *, policy_id=None,
           application_id=None, customer_id=None, actor=ACTOR):
    return db.execute("""
        INSERT INTO rule_decisions (process, ruleset, subject_kind, subject_id, policy_id, application_id, customer_id, outcome, summary, inputs,
                                    provisions, recorded_by, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (process, ruleset, subject_kind, str(subject_id), policy_id, application_id, customer_id, outcome, summary,
          json.dumps(inputs, ensure_ascii=False, sort_keys=True), provisions, actor, recorded, business_day(recorded))).lastrowid


def of_subject(db, process, subject_kind, subject_id):
    return [dict(row) for row in db.execute(
        "SELECT * FROM rule_decisions WHERE process = ? AND subject_kind = ? AND subject_id = ? ORDER BY id",
        (process, subject_kind, str(subject_id)))]


def of_customer(db, process, members):
    """Entscheidungen eines Ablaufs zu allen zusammengeführten Datensätzen einer Person."""
    return [dict(row, inputs=json.loads(row["inputs"])) for row in db.execute(
        "SELECT * FROM rule_decisions WHERE process = ? AND customer_id IN (SELECT value FROM json_each(?)) ORDER BY id", (process, json.dumps(list(members))))]
