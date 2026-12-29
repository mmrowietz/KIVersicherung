"""Aufbereitung eines Falls vor der Entscheidung und Speicherung der gewählten Begründung in der Transaktion der Entscheidung."""
from ..modules.billing import dunning, payments
from ..modules.claims import repository as claims
from ..modules.customers import conversations, identity
from ..modules.disputes import journal as disputes
from ..modules.policies import holders, renewals
from ..modules.reasons import choices, journal, preparation

_CLAIM_EVENTS = ("claim_decision", "claim_advance_decision")
_REJECTION = "termination_proposal_rejection"


def _exclusions(version):
    general = version.general_exclusions or ()
    return {item.id: item.text for item in (*general, *(exclusion for content in version.contents for exclusion in content.exclusions))}


def of_claim(db, claim, version):
    """``claim`` ist die interne Sicht auf den Schaden."""
    members = identity.members(db, claim["customer_id"])
    others = sorted(found["number"] for found in claims.of_customer(db, members)
                    if found["id"] != claim["id"] and (found["policy_id"], found["occurred_on"]) == (claim["policy_id"], claim["occurred_on"]))
    return preparation.of_claim(claim, others, _exclusions(version), journal.released(db, _CLAIM_EVENTS))


def of_termination(db, policy_id, today, start, options, cases, proposals):
    """``options`` sind die geprüften Vorgänge des Versicherers, ``cases`` die Mahnverfahren, die einen davon tragen, ``proposals`` offene Vorschläge."""
    holder = holders.holder_at(db, policy_id, today)
    members, account = identity.members(db, holder), payments.account(db, policy_id, today)
    state = dunning.overview(db, policy_id, today, holder)
    notices = [notice for case in state["cases"] if case["status"] != "ended" for notice in case["notices"]]
    reported = [claim for claim in claims.on_policy(db, policy_id) if holders.same(db, claim["customer_id"], holder)]
    return preparation.of_termination(policy_id, {
        "start": start, "agreed_end": renewals.agreed_end(db, policy_id), "overdue": account["overdue"], "currency": account["currency"],
        "open_premium": dunning.open_premium(db, policy_id, today, cases) if cases else None, "last_notice": notices[-1] if notices else None,
        "hold": state["hold"], "claims": len(reported), "open_claims": sum(claim["status"] not in ("decided", "closed") for claim in reported),
        "concern": conversations.is_open(db, members, policy_id), "dispute": disputes.is_open(db, policy_id=policy_id, members=members),
        "events": [{key: option[key] for key in ("code", "label", "allowed")} for option in options],
        "proposed": proposals["dunning"], "renewal": proposals["renewal"],
        "receipt": notices and dunning.receipt(db, notices[-1]["document_id"]) or None,
    }, journal.released(db, [option["code"] for option in options] + [_REJECTION]))


def require(case, fingerprint):
    """Die Aufbereitung, auf die sich die Person stützt, muss dem heutigen Stand entsprechen."""
    if not isinstance(fingerprint, str) or not fingerprint:
        raise ValueError("Die Entscheidung nennt die Aufbereitung, die Ihnen vorlag.")
    if fingerprint != case["fingerprint"]:
        raise ValueError("Der Fall hat sich geändert, seit Sie ihn geöffnet haben. Bitte neu öffnen und die Aufbereitung erneut ansehen.")
    return case


choose = choices.resolve


def origins(db, claim_id):
    return journal.of_claim(db, claim_id)


def record(db, basis, links, actor, recorded):
    """``links`` nennt je Begründung die gespeicherten Entscheidungen, zu denen sie gehört."""
    number = journal.prepare(db, basis["case"], actor, recorded)
    for key, targets in links.items():
        for link in targets:
            journal.record(db, number, basis["reasons"][key], link, actor, recorded)
