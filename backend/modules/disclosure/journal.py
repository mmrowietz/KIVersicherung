"""Gespeicherte Fälle zu falschen Angaben und Gefahrerhöhung. Der Stand folgt aus Anhörung, Antworten, Entscheidung und Ergebnis."""
import json
from dataclasses import asdict

from . import rules
from ..governance.journal import insert
from ..policies import holders

STATES = {"hearing": "Anhörung läuft", "decision": "Entscheidung offen", "signature": "Schreiben zu unterschreiben", "closed": "Abgeschlossen"}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def add(db, table, values, actor, recorded):
    return insert(db, table, values, actor, recorded)


def open_case(db, values, finding, actor, recorded):
    return add(db, "disclosure_cases", {**values, "stated": encode(values["stated"]), "actual": encode(values["actual"]), "finding": encode(asdict(finding)),
                                        "ruleset": rules.VERSION}, actor, recorded)


def _rows(db, table, case_id):
    return [dict(row) for row in db.execute(f"SELECT * FROM {table} WHERE case_id = ? ORDER BY id", (case_id,))]


def _case(db, row, today):
    case = dict(row)
    case |= {key: json.loads(row[key]) for key in ("stated", "actual")}
    case["finding"] = rules.Finding(**json.loads(row["finding"]))
    case |= {"hearing": next(iter(_rows(db, "disclosure_hearings", row["id"])), None), "answers": _rows(db, "disclosure_answers", row["id"]),
             "decisions": _rows(db, "disclosure_decisions", row["id"]), "result": next(iter(_rows(db, "disclosure_results", row["id"])), None)}
    case["decision"] = case["decisions"][-1] if case["decisions"] else None
    days = rules.deadlines(row["kind"], row["known_on"], case["finding"], row["deception"])
    case["last_day"] = max(days, default=None)
    case["act_until"] = case["decision"]["act_until"] if case["decision"] else next((day for day in days if day >= today), case["last_day"])
    case["state"] = ("closed" if case["result"] else "signature" if case["decision"] else
                     "decision" if case["answers"] or case["hearing"] and case["hearing"]["answer_until"] < today else "hearing")
    return case


def find(db, case_id, today):
    row = db.execute("SELECT * FROM disclosure_cases WHERE id = ?", (case_id,)).fetchone()
    return row and _case(db, row, today)


def listed(db, today, policy_id=None):
    """Alle Fälle, neueste zuerst, auf Wunsch nur zu einem Vertrag."""
    return [_case(db, row, today) for row in db.execute("SELECT * FROM disclosure_cases WHERE ? IS NULL OR policy_id = ? ORDER BY id DESC", (policy_id, policy_id)).fetchall()]


def open_ones(db, today, policy_id=None):
    return [_case(db, row, today) for row in db.execute(
        "SELECT * FROM disclosure_cases c WHERE NOT EXISTS (SELECT 1 FROM disclosure_results r WHERE r.case_id = c.id) AND (? IS NULL OR policy_id = ?) ORDER BY id",
        (policy_id, policy_id)).fetchall()]


def notified(db, application_id):
    """Lag dem Antrag der gesonderte Hinweis nach § 19 Abs. 5 VVG bei?"""
    return db.execute(f"SELECT 1 FROM application_consents WHERE application_id = ? AND ruleset IN ({', '.join('?' for _ in rules.NOTICE_RULESETS)})",
                      (application_id, *rules.NOTICE_RULESETS)).fetchone() is not None


def governs_birth_date(db, policy_id, birth_date):
    """Regelt ein Fall, ob dieses höher zu bepreisende Geburtsdatum für den Vertrag gilt? Dann berechnet ihn keine Berichtigung neu."""
    return any(json.loads(row["actual"]).get("birth_date") == birth_date and rules.Finding(**json.loads(row["finding"])).material for row in db.execute(
        "SELECT actual, finding FROM disclosure_cases WHERE policy_id = ? AND kind = ?", (policy_id, rules.STATEMENT)))


def termination_right(db, policy_id, today):
    """Jüngste Anpassung, nach der der Kunde ohne Frist kündigen darf."""
    row = db.execute("""
        SELECT r.terminable_until, r.effective_at FROM disclosure_results r JOIN disclosure_cases c ON c.id = r.case_id
        WHERE c.policy_id = ? AND r.terminable_until >= ? ORDER BY r.id DESC LIMIT 1
    """, (policy_id, today)).fetchone()
    return row and dict(row)


def answer_until(db, policy_id, customer_id, today):
    """Ende der frühesten laufenden Anhörung, auf die dieser Kunde noch nicht geantwortet hat."""
    return min((case["hearing"]["answer_until"] for case in open_ones(db, today, policy_id) if case["state"] == "hearing"
                and holders.same(db, case["customer_id"], customer_id)), default=None)


def claim_doubts(db, policy_id, customer_id, day):
    """Gründe, aus denen für einen Schaden an diesem Tag der Schutz entfallen sein kann.

    Falsche Angaben schaden nur nach Rücktritt oder Anfechtung (§ 21 Abs. 2, § 22 VVG), nicht nach einer Kündigung. Eine Gefahrerhöhung
    schadet bis zur Anpassung oder bis die Frist ungenutzt ablief (§ 26 VVG, Abs. 3 Nr. 2).
    """
    for row in db.execute("""
        SELECT c.kind, c.customer_id, c.occurred_on, r.outcome, r.effective_at AS closed_on FROM disclosure_cases c
        LEFT JOIN disclosure_results r ON r.case_id = c.id WHERE c.policy_id = ? ORDER BY c.id
    """, (policy_id,)).fetchall():
        if not holders.same(db, row["customer_id"], customer_id) or row["occurred_on"] > day:
            continue
        if row["kind"] == rules.STATEMENT and row["outcome"] in (None, "rescinded", "contested"):
            return ["Zu den Angaben im Antrag " + ("läuft eine Prüfung" if row["outcome"] is None else "gab es einen Rücktritt oder eine Anfechtung")
                    + ". Der Schutz kann nach §§ 21, 22 VVG entfallen sein."]
        if row["kind"] == rules.INCREASE and (row["outcome"] in (None, "terminated") or row["outcome"] in ("adjusted", "expired") and day < row["closed_on"]):
            return ["Am Schadentag war das Risiko höher als uns bekannt. Der Schutz kann nach § 26 VVG ganz oder teilweise entfallen sein."]
    return []
