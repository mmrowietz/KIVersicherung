"""Kündigung durch den Versicherer: Vorschlag, Prüfung und Entscheidung durch einen Menschen."""
import json
from contextlib import closing
from datetime import date, timedelta

from . import case_store, clock, consequences, settlement
from .clock import effective_date
from .cancellation_journal import current_cancellation
from .policy_store import open_cancellation
from .rules_store import _reference_calculation, _termination_request
from .store import open_store
from ..modules.billing import dunning, payments
from ..modules.claims import repository as claims
from ..modules.customers import identity
from ..modules.policies import holders, renewals, tariffs, withdrawals
from ..modules.policies.periods import months_later, year_end_from
from ..modules.products.business_events import RECENT_CLAIM_DAYS

PROPOSAL_EVENTS = ("first_premium_rescission", "payment_default")
PROPOSAL_RULESET = "termination-proposal-demo-v2"
_DUNNED = {"completed_dunning": False, "completed_first_premium_dunning": True}  # Voraussetzung und ob es um den Erstbeitrag geht


def contract_terms(db, policy_id, day=None):
    """Beginn, Erststand und Vorgänge der Produktversion, die an ``day`` gilt, ohne Angabe heute."""
    row = db.execute("""
        SELECT v.effective_at, v.snapshot FROM policy_versions v WHERE v.policy_id = ? AND v.change_key = 'issue'
    """, (policy_id,)).fetchone()
    if row is None:
        raise ValueError("Police nicht gefunden.")
    catalog = tariffs.at(db, policy_id, day or clock.today()).business_events
    if catalog is None:
        raise ValueError("Für diese Produktversion sind keine Vorgänge definiert.")
    return row["effective_at"], json.loads(row["snapshot"]), catalog


def active_on(db, policy_id, day):
    return db.execute("""
        SELECT 1 FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
        WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from <= ?
          AND (i.business_valid_to IS NULL OR ? < i.business_valid_to)
          AND json_extract(v.snapshot, '$.status') = 'active'
    """, (policy_id, day, day)).fetchone() is not None


def _prevents_renewal(db, policy_id, target):
    """Das vereinbarte Ende selbst ist zulässig, solange sich der Vertrag dann verlängern würde."""
    return (str(target) == renewals.agreed_end(db, policy_id) and renewals.renews(db, policy_id)
            and active_on(db, policy_id, str(target - timedelta(days=1))))


def _recent_claim_benefit(db, policy_id, today, delivery_days):
    """Die Kündigung muss innerhalb eines Monats nach der Entscheidung zugehen."""
    received = date.fromisoformat(today) + timedelta(days=delivery_days)
    since = received - timedelta(days=RECENT_CLAIM_DAYS)
    while months_later(since, 1) < received:
        since += timedelta(days=1)
    return claims.benefit_since(db, policy_id, identity.members(db, holders.holder_at(db, policy_id, today)), str(since))


def _dunned_cases(db, policy_id, event, today):
    """Mahnverfahren, die diesen Vorgang tragen, oder nichts, wenn er keine Mahnung voraussetzt."""
    return [case for name, initial in _DUNNED.items() if name in event.preconditions
            for case in dunning.completed_cases(db, policy_id, today, initial=initial)]


def _rescission_problem(db, policy_id, event, today):
    if not _dunned_cases(db, policy_id, event, today):
        return "Ein Rücktritt setzt voraus, dass der erste Beitrag nach abgeschlossener Mahnung offen ist, ohne Mahnsperre, offenen Einspruch und laufendes Verfahren dazu."
    paid, undecided = withdrawals.benefits(db, policy_id)
    if paid or undecided:
        return "Zu diesem Vertrag gibt es einen versicherten Schaden, über den noch zu entscheiden ist oder für den eine Leistung vorgesehen ist. Ein Rücktritt ist deshalb nicht möglich."
    return None


def _review(db, policy_id, event, start, today, effective=None):
    """Prüft Voraussetzungen und Frist. Ohne ``effective`` gilt das früheste zulässige Datum."""
    start = date.fromisoformat(start)
    terms = [date.fromisoformat(day) for day in renewals.term_starts(db, policy_id)]
    if event.effective_rule == "contract_start":
        earliest = start
    else:
        earliest = max(start, event.earliest(date.fromisoformat(today)))
        if event.effective_rule == "insurance_year_end":
            earliest = year_end_from(start, earliest, terms)
    target = date.fromisoformat(effective) if effective else earliest
    problem = None
    if "completed_first_premium_dunning" in event.preconditions:
        problem = _rescission_problem(db, policy_id, event, today) or (None if target == start else "Ein Rücktritt wirkt immer ab Vertragsbeginn.")
    elif "completed_dunning" in event.preconditions and not _dunned_cases(db, policy_id, event, today):
        problem = "Eine Kündigung wegen Zahlungsverzugs setzt eine abgeschlossene Mahnung über einen Folgebeitrag ohne Mahnsperre, ohne offenen Einspruch und ohne laufendes Verfahren dazu voraus."
    elif "recent_claim_benefit" in event.preconditions and not _recent_claim_benefit(db, policy_id, today, event.delivery_days):
        problem = "Eine Kündigung nach einem Schaden muss dem Kunden innerhalb eines Monats nach der Entscheidung über eine Leistung zugehen."
    elif target < earliest:
        problem = f"Die Kündigung ist frühestens zum {earliest} möglich."
    elif event.effective_rule == "insurance_year_end" and year_end_from(start, target, terms) != target:
        problem = "Die ordentliche Kündigung ist nur zum Ende eines Versicherungsjahres möglich."
    elif not active_on(db, policy_id, str(target)) and not _prevents_renewal(db, policy_id, target):
        problem = "Der Vertrag ist zu diesem Datum nicht aktiv."
    return str(earliest), problem


def _open_proposals(db, policy_id):
    return db.execute("""
        SELECT p.* FROM termination_proposals p WHERE p.policy_id = ?
          AND NOT EXISTS (SELECT 1 FROM termination_proposal_decisions d WHERE d.proposal_id = p.id)
        ORDER BY p.id
    """, (policy_id,)).fetchall()


def _proposable(db, policy_id, today):
    """Abgeschlossene Mahnverfahren eines Vertrags, der noch nicht gekündigt ist, je mit dem Vorgang, den sie tragen."""
    start, _, catalog = contract_terms(db, policy_id, today)
    if current_cancellation(db, policy_id):
        return {}
    result = {}
    for event in catalog.events("insurer", "termination"):
        if event.code in PROPOSAL_EVENTS and event.state == "implemented" and _review(db, policy_id, event, start, today)[1] is None:
            result |= {case: event for case in _dunned_cases(db, policy_id, event, today)}
    return dict(sorted(result.items()))


def policies_to_propose(db, today):
    return dunning.expired_final_notices(db, today)


def propose(db, policy_id, today, recorded):
    """Schlägt je Mahnverfahren höchstens einmal eine Kündigung vor."""
    result = []
    for case_id, event in _proposable(db, policy_id, today).items():
        if db.execute("SELECT 1 FROM termination_proposals WHERE case_id = ?", (case_id,)).fetchone():
            continue
        proposal_id = db.execute("""
            INSERT INTO termination_proposals (policy_id, case_id, event_code, ruleset, recorded_at, effective_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (policy_id, case_id, event.code, PROPOSAL_RULESET, recorded, today)).lastrowid
        result.append({"id": proposal_id, "case_id": case_id})
    return result


def _options(db, policy_id, start, catalog, today):
    options = []
    for event in catalog.events("insurer", "termination"):
        earliest, problem = _review(db, policy_id, event, start, today)
        options.append({"code": event.code, "label": event.label, "earliest": earliest,
                        "allowed": problem is None, "message": problem, "retroactive": event.effective_rule == "contract_start"})
    return options


def _case(db, policy_id, today, start, catalog, options):
    """Aufbereitung zur Beendigung, für alle Vorgänge des Versicherers dieselbe."""
    cases = [case for event in catalog.events("insurer", "termination") for case in _dunned_cases(db, policy_id, event, today)]
    return case_store.of_termination(db, policy_id, today, start, options, cases, bool(_open_proposals(db, policy_id)))


def _current_case(db, policy_id, today):
    start, _, catalog = contract_terms(db, policy_id)
    return _case(db, policy_id, today, start, catalog, _options(db, policy_id, start, catalog, today))


def list_proposals(today=None, path=None):
    """Offene Vorschläge, deren Voraussetzungen weiterhin erfüllt sind, je Vertrag einer."""
    today = today or clock.today()
    result, seen = [], set()
    with closing(open_store(path)) as db:
        for row in db.execute("""
            SELECT p.* FROM termination_proposals p
            WHERE NOT EXISTS (SELECT 1 FROM termination_proposal_decisions d WHERE d.proposal_id = p.id)
            ORDER BY p.id
        """).fetchall():
            # Ein Vorschlag nach früherer Regel kann eine Kündigung nennen, wo nur der Rücktritt zulässig ist. Es gilt der heutige Vorgang.
            event = None if row["policy_id"] in seen else _proposable(db, row["policy_id"], today).get(row["case_id"])
            if event is None:
                continue
            seen.add(row["policy_id"])
            customer = settlement.holder(db, row["policy_id"])
            current = payments.account(db, row["policy_id"], today)
            earliest, _ = _review(db, row["policy_id"], event, contract_terms(db, row["policy_id"], today)[0], today)
            result.append({"id": row["id"], "policy_id": row["policy_id"], "proposed_at": row["effective_at"],
                           "code": event.code, "label": event.label, "retroactive": event.effective_rule == "contract_start",
                           "customer_name": f"{customer['first_name']} {customer['last_name']}",
                           "overdue": current["overdue"], "currency": current["currency"], "earliest": earliest,
                           "preparation": _current_case(db, row["policy_id"], today)})
    return result


def insurer_case(policy_id, today=None, path=None):
    """Mögliche Vorgänge des Versicherers und die Aufbereitung dazu."""
    today = today or clock.today()
    with closing(open_store(path)) as db:
        start, _, catalog = contract_terms(db, policy_id)
        options = _options(db, policy_id, start, catalog, today)
        return {"options": options, "preparation": _case(db, policy_id, today, start, catalog, options)}


def insurer_options(policy_id, today=None, path=None):
    return insurer_case(policy_id, today, path)["options"]


def insurer_cancel(policy_id, reason, effective, justification, preparation, actor, path=None):
    """``reason`` ist der Vorgang, ``justification`` die Begründung dazu und ``preparation`` die Prüfsumme der gesehenen Aufbereitung."""
    effective = effective_date(effective)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        start, _, catalog = contract_terms(db, policy_id)
        event = catalog.resolve(reason, "insurer")
        issue, customer_id, previous = open_cancellation(db, policy_id, effective)
        case = case_store.require(_current_case(db, policy_id, today), preparation)
        earliest, problem = _review(db, policy_id, event, start, today, effective)
        chosen = None if problem else case_store.choose(case, "contract", event.code, "ended", justification)
        application_id = db.execute("SELECT application_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]
        request_id = _termination_request(
            db, application_id, policy_id, event.code, recorded, effective, earliest, catalog.version,
            "rejected" if problem else "accepted", problem or "Voraussetzungen und Frist sind erfüllt.",
            event, catalog, actor=actor)
        if problem:
            db.commit()
            raise ValueError(problem)
        cases = _dunned_cases(db, policy_id, event, today)
        proposals = [p["id"] for p in _open_proposals(db, policy_id) if p["case_id"] in cases]
        result = consequences.apply(db, event, consequences.Context(policy_id, recorded, dict(
            _reference_calculation(db, json.loads(issue["snapshot"])), customer_id=customer_id, status="cancelled",
            effective_at=effective, recorded_at=recorded, cancellation_reason=event.label,
            cancellation_reason_code=event.code, reason_catalog_version=catalog.version,
            termination_ruleset=catalog.version, cancelled_by="insurer"), previous, change={
                "request_id": request_id, "reason": chosen["text"], "actor": actor, "basis": {"case": case, "reasons": {None: chosen}},
                "cure": dunning.open_premium(db, policy_id, today, cases) if cases else None}))
        for proposal_id in proposals:
            _decide(db, proposal_id, "approved", None, request_id, actor, recorded)
        return result


def _decide(db, proposal_id, outcome, reason, request_id, actor, recorded):
    return db.execute("""
        INSERT INTO termination_proposal_decisions
        (proposal_id, outcome, reason, request_id, recorded_by, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (proposal_id, outcome, reason, request_id, actor, recorded, clock.business_day(recorded))).lastrowid


def reject_proposal(policy_id, reason, preparation, actor, path=None):
    """Lehnt die offenen Vorschläge des Vertrags ab. Für dasselbe Mahnverfahren entsteht kein neuer."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        proposals = [p["id"] for p in _open_proposals(db, policy_id)]
        if not proposals:
            raise ValueError("Für diesen Vertrag liegt kein offener Kündigungsvorschlag vor.")
        recorded = clock.utc_now()
        case = case_store.require(_current_case(db, policy_id, clock.business_day(recorded)), preparation)
        chosen = case_store.choose(case, "contract", "termination_proposal_rejection", "kept", reason)
        numbers = [_decide(db, proposal_id, "rejected", chosen["text"], None, actor, recorded) for proposal_id in proposals]
        case_store.record(db, {"case": case, "reasons": {None: chosen}}, {None: [{"proposal_decision_id": number} for number in numbers]}, actor, recorded)
        return {"ids": proposals, "outcome": "rejected"}
