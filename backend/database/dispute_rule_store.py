"""Gibt einem Einspruch statt, wenn der angegriffene Punkt nachweislich erledigt ist. Die Regel weist nie zurück."""
from contextlib import closing

from . import clock, dispute_remedies, dispute_store
from .store import encode, open_store
from ..modules.billing import payments
from ..modules.customers import identity
from ..modules.disputes import assessments, checkpoints, journal
from ..modules.followups import journal as followups
from ..modules.followups.rules import REMEDIES as RULESET
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import DISPUTE_REMEDIES as PROCESS

# Ein eigener Name: Wer die angegriffene Entscheidung getroffen hat, darf nicht über den Einspruch entscheiden.
ACTOR = "Abhilferegel"
PROVISIONS = "Art. 22 Abs. 3 DSGVO"
KINDS = ("dunning_notice", "application_refusal", "claim_cover")


def _paid_before_notice(db, item, today):
    """Waren alle angemahnten Beträge am Tag der Mahnung schon bezahlt, nach dem heutigen Kontostand?"""
    notice = db.execute("SELECT case_id, effective_at FROM dunning_notices WHERE id = ?", (item["decision_id"],)).fetchone()
    charges = [row[0] for row in db.execute(
        "SELECT COALESCE(installment_id, invoice_id, payment_id) FROM dunning_case_items WHERE case_id = ?", (notice["case_id"],))]
    owner = identity.canonical(db, item["customer_id"])
    still = payments.open_on(db, item["policy_id"], owner, notice["effective_at"])
    if charges and not any(still.get(key) for key in charges):
        return f"Die angemahnten Beträge waren am {notice['effective_at']}, dem Tag der Mahnung, bezahlt."
    return None


def _fact(db, item, today):
    """Nachweis, dass der Punkt erledigt ist, mit der Abhilfe für das Protokoll. Sonst ``None``."""
    kind = item["decision_kind"]
    if kind == "dunning_notice":
        fact = _paid_before_notice(db, item, today)
        return fact and (fact, None, ["Die Mahnung ist gegenstandslos."])
    wanted = "application:" if kind == "application_refusal" else "claim_cover:"
    if kind == "claim_cover" and dispute_remedies.claim_item(db, item)[1]["outcome"] != "insured":
        return None
    done = next((entry for entry in dispute_remedies.corrections(db, item) if entry["id"].startswith(wanted)), None)
    return done and (f"{done['label']} am {done['day']}.", done, [f"{done['label']} am {done['day']}."])


def settle(db, dispute_id, recorded):
    """Entscheidet in der Transaktion des Aufrufers, sofern die Regel darf und der Nachweis vorliegt."""
    item = journal.find(db, dispute_id)
    if item["state"] not in journal.ACTIVE or item["decision_kind"] not in KINDS or not oversight.may_run(db, PROCESS, RULESET):
        return False
    # Nach einer früheren Abhilfe derselben Entscheidung entscheidet eine Person.
    if ACTOR in assessments.earlier_deciders(db, item["decision_kind"], item["decision_id"]):
        return False
    found = _fact(db, item, clock.business_day(recorded))
    if not found:
        return False
    fact, correction, lines = found
    point = {"code": "erledigt", "label": "Der angegriffene Punkt ist erledigt", "result": "met", "evidence": fact, "sources": encode([])}
    assessment_id = assessments.record(db, item, [point], {"summary": f"Nach Regel {RULESET}: {fact}", "prospects": "good", "amount": None,
                                                          "recommendation": "granted"}, ACTOR, recorded)
    assessments.decide(db, item, {"id": assessment_id}, {
        "outcome": "granted", "remedy": correction and "performed", "remedy_details": correction and encode(correction),
        "agreed_on": None, "agreed_channel": None}, ACTOR, recorded)
    content = f"Wir geben Ihrem Einspruch statt. {fact}"
    journal.add(db, dispute_id, "decision", "insurer", ACTOR, recorded, content=content)
    dispute_store.letter(db, item, "decision", recorded, content=content, outcome="granted", remedy=lines, agreed_on=None)
    followups.record(db, PROCESS, RULESET, "dispute", dispute_id, "granted", fact, {"decision_kind": item["decision_kind"],
                     "decision_id": item["decision_id"]}, PROVISIONS, recorded, policy_id=item["policy_id"],
                     application_id=item["application_id"], actor=ACTOR)
    return True


def supervise(today=None, path=None):
    """Tageslauf: Liefert die Zahl der geprüften Einsprüche, der Abhilfen und der Fehler."""
    changed = failed = 0
    with closing(open_store(path)) as db:
        found = [item["id"] for item in journal.open_ones(db) if item["decision_kind"] in KINDS]
        for dispute_id in found:
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    changed += settle(db, dispute_id, clock.utc_now())
            except Exception as error:  # Ein fehlerhafter Fall bleibt bei der Person und hält die übrigen nicht auf.
                failed += 1
                print(f"Einspruch {dispute_id}: {type(error).__name__}, wird wiederholt.")
    return len(found), changed, failed
