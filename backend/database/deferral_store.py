"""Zahlungsaufschub auf Antrag im Portal (E44). Die Regel sagt zu oder gibt den Antrag an eine Person, sie lehnt nie ab."""
from contextlib import closing
from datetime import date, timedelta

from . import clock, conversation_store, settlement
from .cancellation_journal import cancelled_by, current_cancellation
from .store import open_store
from ..modules.billing import dunning
from ..modules.customers import deaths, identity
from ..modules.documents import service as documents
from ..modules.followups import journal
from ..modules.followups.rules import DEFERRALS as RULES
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import DEFERRALS as PROCESS
from ..modules.policies.periods import months_later

PROVISIONS = "§ 38 VVG"
REASONS = {"held": "Die Regel ist angehalten oder nicht freigegeben.", "too_long": f"Gewünscht sind mehr als {RULES.max_days} Tage.",
           "hold": "Für den Vertrag besteht schon eine Mahnsperre.", "repeated": "Die Regel hat in den letzten zwölf Monaten schon einmal zugesagt.",
           "termination": "Zum Vertrag läuft ein Verfahren, das zur Kündigung führen kann.", "first_premium": "Der erste Beitrag ist offen.",
           "death": "Zum Kunden liegt eine Todesfallmeldung vor.", "nothing_open": "Zurzeit ist kein Beitrag offen."}


def _reasons(db, policy_id, customer_id, until, today):
    found = []
    if not oversight.may_run(db, PROCESS, RULES.version):
        found.append("held")
    if (date.fromisoformat(until) - date.fromisoformat(today)).days > RULES.max_days:
        found.append("too_long")
    if dunning.active_hold(db, policy_id, today):
        found.append("hold")
    since = str(months_later(date.fromisoformat(today), -RULES.months))
    if any(entry["outcome"] == "granted" and entry["effective_at"] > since for entry in journal.of_subject(db, PROCESS, "policy", policy_id)):
        found.append("repeated")
    proposal = db.execute("""SELECT 1 FROM termination_proposals p WHERE p.policy_id = ?
        AND NOT EXISTS (SELECT 1 FROM termination_proposal_decisions d WHERE d.proposal_id = p.id)""", (policy_id,)).fetchone()
    if proposal or cancelled_by(current_cancellation(db, policy_id)) == "insurer" or dunning.final_notice_open(db, policy_id, customer_id) \
            or dunning.lapsed(db, policy_id, customer_id, today):
        found.append("termination")
    if dunning.first_premium_open(db, policy_id, customer_id, today):
        found.append("first_premium")
    if deaths.restricted_since(db, "dunning", customer_id, policy_id):
        found.append("death")
    if not dunning.open_amounts(db, policy_id, customer_id, today):
        found.append("nothing_open")
    return found


def request_deferral(policy_id, until, actor, *, customer_id, path=None):
    """Antrag des Versicherungsnehmers, die offenen Beiträge erst bis ``until`` zahlen zu müssen."""
    until = clock.effective_date(until)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        if until <= today:
            raise ValueError("Der Tag muss in der Zukunft liegen.")
        owner = identity.canonical(db, customer_id)
        reasons = _reasons(db, policy_id, owner, until, today)
        inputs = {"customer_id": owner, "until": until, "reasons": reasons}
        conversation_id = None
        if reasons:
            conversation_id = conversation_store.open_in(
                db, customer_id, f"contract:{policy_id}", "Bitte um Zahlungsaufschub",
                f"Ich bitte um Zahlungsaufschub bis zum {until}.", actor, recorded)
            journal.record(db, PROCESS, RULES.version, "policy", policy_id, "referred", " ".join(REASONS[code] for code in reasons),
                           inputs, PROVISIONS, recorded, policy_id=policy_id)
        else:
            hold = dunning.place_hold(db, policy_id, "Zahlungsaufschub nach Regel", until, journal.ACTOR, today, recorded)
            documents.create_deferral_document(db, policy_id, until, settlement.recipient(db, owner), recorded)
            journal.record(db, PROCESS, RULES.version, "policy", policy_id, "granted", f"Zahlungsaufschub bis {until} zugesagt.",
                           inputs | {"hold_id": hold["id"]}, PROVISIONS, recorded, policy_id=policy_id)
    return {"granted": not reasons, "until": until, "conversation_id": conversation_id}
