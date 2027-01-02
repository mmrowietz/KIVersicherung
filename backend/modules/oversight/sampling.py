"""Stichproben aus automatischen Entscheidungen. Welche Fälle geprüft werden, bestimmt eine Regel, nicht eine Person."""
import hashlib
from dataclasses import dataclass
from datetime import date, timedelta

from . import register
from .journal import insert
from ...database.clock import business_day, day_start

DECISIONS = {"accepted": "Angenommen", "eligible": "Annahmefähig", "rejected": "Abgelehnt", "expired": "Beendet", "repeated": "Bereits widerrufen",
             "unmatched": "Keinem Vertrag zugeordnet",
             "granted": "Zugesagt", "answered": "Beantwortet", "implemented": "Umgesetzt", "proposed": "Vorgeschlagen",
             "provided": "Vollständige Auskunft", "partly": "Auskunft, einzelne Texte in Prüfung", "restricted": "Eingeschränkt", "corrected": "Berichtigt",
             "data_only": "Nur Kundendaten berichtigt", "demanded": "Von einem Dritten gefordert", "dropped": "Zugunsten des Dritten beendet"}
OUTCOMES = {"correct": "Richtig entschieden", "deviation": "Abweichung"}


@dataclass(frozen=True)
class SampleRules:
    version: str
    percent: int = 5      # Anteil der gezogenen Fälle
    look_back: int = 35   # Tage, in denen ein ausgefallener Lauf nachgeholt wird

    def __post_init__(self):
        if not self.version or not 1 <= self.percent <= 100 or not 1 <= self.look_back <= 365:
            raise ValueError("Die Regeln für Stichproben sind ungültig.")


RULES = SampleRules("stichprobe-demo-v1")

_ITEMS = ("job_run_items", """
    SELECT i.id, i.policy_id, NULL AS application_id, NULL AS customer_id, NULL AS decision, i.detail AS summary, i.recorded_at
    FROM job_run_items i JOIN job_runs r ON r.id = i.run_id WHERE i.outcome = 'created' AND r.job = :process""")
_RULE_DECISIONS = ("rule_decisions", """
    SELECT d.id, d.policy_id, d.application_id, d.customer_id, d.outcome AS decision, d.summary, d.recorded_at
    FROM rule_decisions d WHERE d.process = :process AND d.outcome <> 'referred'""")
# Tabelle und Abfrage der Entscheidungen je Ablauf. Der Wortlaut wird nur gelesen und nicht in die Stichprobe kopiert.
SOURCES = {
    register.CONCLUSION: ("application_decisions", """
        SELECT d.id, (SELECT id FROM issued_policies WHERE application_id = d.application_id) AS policy_id, d.application_id, NULL AS customer_id,
               d.outcome AS decision, d.reason AS summary, d.recorded_at
        FROM application_decisions d WHERE d.outcome IN ('accepted', 'eligible', 'rejected', 'expired') AND :process = :process"""),
    register.WITHDRAWALS: ("withdrawal_results", """
        SELECT w.id, (SELECT id FROM issued_policies WHERE application_id = w.application_id) AS policy_id, w.application_id, NULL AS customer_id,
               w.outcome AS decision, w.reason AS summary, w.recorded_at
        FROM withdrawal_results w WHERE :process = :process"""),
    **dict.fromkeys((register.RENEWALS, register.ADJUSTMENTS, register.INVOICES, register.DUNNING, register.PROPOSALS, register.REFUNDS), _ITEMS),
    **dict.fromkeys((register.DEFERRALS, register.DISPUTE_REMEDIES, register.JUDGMENT_PAYMENTS, register.RECOVERY_PROPOSALS, register.OWN_REQUESTS,
                     register.BIRTH_DATES, register.MESSAGE_ANSWERS, register.SMALL_CLAIMS, register.TRANSFERS, register.RECOURSE), _RULE_DECISIONS),
}


def cases(db, process, start, end):
    """Automatisch bearbeitete Fälle, erfasst ab ``start`` und vor ``end``, beides Zeitstempel."""
    return db.execute(f"SELECT * FROM ({SOURCES[process][1]}) WHERE recorded_at >= :start AND recorded_at < :end ORDER BY recorded_at, id",
                      {"process": process, "start": start, "end": end}).fetchall()


def rank(process, number):
    """Feste Zufallszahl von 0 bis 9999 je Fall. Eine Wiederholung zieht dieselben Fälle."""
    return int(hashlib.sha256(f"{RULES.version}:{process}:{number}".encode()).hexdigest()[:12], 16) % 10000


def draw(db, today, recorded):
    """Zieht den festen Anteil und je Ablauf mindestens einen Fall im Monat. Liefert die Zahl der geprüften und der gezogenen Fälle."""
    start = day_start(str(date.fromisoformat(today) - timedelta(days=RULES.look_back)))
    end, month = day_start(str(date.fromisoformat(today) + timedelta(days=1))), today[:7]
    seen = drawn = 0
    for process, (table, _) in SOURCES.items():
        known = {row[0] for row in db.execute("SELECT source_id FROM automation_samples WHERE process = ?", (process,))}
        found = cases(db, process, start, end)
        fresh = [case for case in found if case["id"] not in known]
        chosen = {case["id"]: case for case in fresh if rank(process, case["id"]) < RULES.percent * 100}
        current = [case for case in found if business_day(case["recorded_at"])[:7] == month]
        if current and not any(case["id"] in known or case["id"] in chosen for case in current):
            first = min(current, key=lambda case: rank(process, case["id"]))
            chosen[first["id"]] = first
        for case in chosen.values():
            insert(db, "automation_samples", {"process": process, "source": table, "source_id": case["id"], "policy_id": case["policy_id"],
                                              "application_id": case["application_id"], "ruleset": RULES.version, "recorded_at": recorded, "effective_at": today})
        seen, drawn = seen + len(fresh), drawn + len(chosen)
    return seen, drawn


def listed(db, limit=100):
    """Offene Stichproben zuerst, danach die zuletzt geprüften, mit dem heutigen Wortlaut der Entscheidung."""
    result = []
    for row in db.execute("""
        SELECT s.*, r.outcome, r.note, r.recorded_by AS reviewed_by, r.recorded_at AS reviewed_at
        FROM automation_samples s LEFT JOIN automation_sample_results r ON r.sample_id = s.id
        ORDER BY r.id IS NOT NULL, CASE WHEN r.id IS NULL THEN s.id END, r.id DESC LIMIT ?""", (limit,)).fetchall():
        case = db.execute(f"SELECT * FROM ({SOURCES[row['process']][1]}) WHERE id = :id", {"process": row["process"], "id": row["source_id"]}).fetchone()
        result.append({key: row[key] for key in ("id", "process", "policy_id", "application_id", "outcome", "note", "reviewed_by", "reviewed_at")}
                      | {"title": register.PROCESSES[row["process"]].title, "drawn_on": row["effective_at"], "decided_at": case and case["recorded_at"], "customer_id": case and case["customer_id"],
                         "decision": case and DECISIONS.get(case["decision"], case["decision"]), "summary": case and case["summary"], "outcome_label": OUTCOMES.get(row["outcome"])})
    return result
