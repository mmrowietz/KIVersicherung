"""Schadenmeldung, Nachmeldung von Teilschäden, Ergänzung, Vertragszuordnung, Notiz, Prüfung und Entscheidung, je in einer Transaktion."""
from contextlib import closing

from . import clock, consequences, defence_view
from .store import open_store
from ..modules.claims import decisions, models, payments, repository, reserves, service
from ..modules.customers import identity
from ..modules.customers.privacy import erasure_journal, measures
from ..modules.documents import attachments
from ..modules.policies import holders, tariffs
from ..modules.products.catalog import VERSIONS

SHOWN_CLAIMS = 100
_LABELS = {kind.code: kind.label for version in VERSIONS.values() if version.claim_rules for kind in version.claim_rules.kinds}
# Was der Kunde zu seinem Schaden sieht. Neue Angaben bleiben intern, bis sie hier stehen.
_CUSTOMER_FIELDS = ("id", "number", "policy_id", "recorded_at", "occurred_on", "status", "status_label", "outcome", "in_defence", "statements", "attachments", "proceedings")
_CUSTOMER_ITEM_FIELDS = ("position", "damage_kind", "damage_label", "description", "claimant", "estimated_amount", "channel",
                         "recorded_at", "outcome", "decision_reason", "decision", "paid", "reclaim")


def damage_kinds():
    return [{"code": code, "label": label} for code, label in _LABELS.items()]


def _with_labels(items):
    return [dict(item, damage_label=_LABELS.get(item["damage_kind"], item["damage_kind"])) for item in items]


def _with_result(entry):
    return entry and dict(entry, label=decisions.OUTCOMES[entry["outcome"]])


def _labelled(claim):
    return dict(claim, items=[dict(item, decision=_with_result(item["decision"])) for item in _with_labels(claim["items"])],
                status_label=repository.STATUS[claim["status"]])


def _customer_view(claim):
    return {**{key: claim[key] for key in _CUSTOMER_FIELDS if key in claim},
            "items": [{key: item[key] for key in _CUSTOMER_ITEM_FIELDS} for item in claim["items"]]}


def _own(db, claim_id, customer_id):
    claim = repository.get(db, claim_id)
    if customer_id is not None and not holders.same(db, claim["customer_id"], customer_id):
        raise repository.UnknownClaim("Schaden nicht gefunden.")
    return claim


def claim_file(db, claim_id, customer_id=None):
    claim = _labelled(_own(db, claim_id, customer_id))
    claim["statements"] = repository.statements(db, claim_id)
    # Dateien des Versicherers zum Schaden sind Arbeitsunterlagen und bleiben intern.
    claim["attachments"] = [attachments.view(item, customer_id is None) for item in attachments.listed(db, "claim_id", claim_id)
                            if customer_id is None or item["sender"] == "customer"]
    if customer_id is not None:
        return _customer_view(claim | defence_view.for_customer(db, claim_id))
    root = identity.canonical(db, claim["customer_id"])
    person = identity.version_at(db, root) or {}
    for item in claim["items"]:
        current = service.assess(db, claim["policy_id"], claim["customer_id"], claim["occurred_on"], item["damage_kind"])
        item["payments"] = [dict(entry, state_label=payments.STATES[entry["state"]], recipient_label=payments.RECIPIENTS[entry["recipient"]])
                            for entry in item["payments"]]
        item["deductible"] = service.deductible(item)
        item["changed"] = ({key: current[key] for key in ("outcome", "decision_reason", "product_version", "coverage_limit")}
                           if service.differs(item, current) else None)
    return dict(claim, customer_id=root, customer_name=" ".join(person.get(f, "") for f in ("first_name", "last_name")).strip(),
                policies=holders.ever_held(db, identity.members(db, root)),
                assignments=[dict(entry, items=_with_labels(entry["items"])) for entry in repository.assignments(db, claim_id)],
                reviews=repository.reviews(db, claim_id),
                decisions=[_with_result(entry) for entry in repository.decisions(db, claim_id)],
                reserves=[dict(entry, basis_label=reserves.BASES[entry["basis"]]) for entry in repository.reserves(db, claim_id)],
                notes=repository.notes(db, claim_id), **defence_view.of_claim(db, claim, clock.today()))


def _apply(db, code, initiator, policy_id, day, recorded, change):
    """Führt die Folgen aus, die der Vorgangskatalog der Produktversion am Schadentag vorsieht."""
    version = tariffs.at(db, policy_id, day)
    service.rules(version)
    event = version.business_events.resolve(code, initiator, "claim")
    consequences.apply(db, event, consequences.Context(policy_id, recorded, {"effective_at": day}, change=change))


def require_contract(db, policy_id, members):
    if not isinstance(policy_id, str) or policy_id not in holders.ever_held(db, members):
        raise ValueError("Police nicht gefunden.")
    if erasure_journal.contract_erased(db, policy_id, members):
        raise ValueError("Die Daten dieses Vertrags wurden gelöscht.")


def apply_event(db, code, claim, recorded, change, initiator="insurer"):
    """Vorgang zu einem bestehenden Schaden."""
    _apply(db, code, initiator, claim["policy_id"], claim["occurred_on"], recorded, {"claim_id": claim["id"], **change})


def require_current_cover(db, claim, item):
    if service.differs(item, service.assess(db, claim["policy_id"], claim["customer_id"], claim["occurred_on"], item["damage_kind"])):
        raise ValueError(f"Die Deckung von Teilschaden Nr. {item['position']} hat sich geändert. "
                         "Bitte zuerst die Zuordnung neu speichern.")


def report_claim(policy_id, details, actor, *, customer_id=None, path=None):
    """Meldung im Portal mit ``customer_id``. Intern zählt der Versicherungsnehmer am Schadentag."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        report = models.Report.read(recorded, **details)
        if not isinstance(policy_id, str) or (
                customer_id is not None and policy_id in holders.ever_held(db, identity.members(db, customer_id))
                and not holders.visible_tenures(db, policy_id, customer_id, clock.business_day(recorded))):
            raise ValueError("Police nicht gefunden.")
        owner = identity.canonical(db, customer_id or holders.holder_at(db, policy_id, report.occurred_on))
        members = identity.members(db, owner)
        measures.require_unrestricted(db, owner)
        require_contract(db, policy_id, members)
        known = repository.duplicate(db, members, policy_id, report)
        if known:
            raise ValueError(f"Dieser Schaden ist bereits unter {known} gemeldet.")
        change = {"customer_id": owner, "report": report, "channel": "internal" if customer_id is None else "customer",
                  "actor": actor, "reason": None}
        _apply(db, "claim_report", "customer", policy_id, report.occurred_on, recorded, change)
        return claim_file(db, change["claim_id"], customer_id)


def write_claim(claim_id, action, customer_id=None, path=None):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        claim = _own(db, claim_id, customer_id)
        measures.require_unrestricted(db, claim["customer_id"])
        members = identity.members(db, claim["customer_id"])
        require_contract(db, claim["policy_id"], members)
        action(db, claim, members, clock.utc_now())
        return claim_file(db, claim_id, customer_id)


def supplement_claim(claim_id, description, actor, *, customer_id=None, path=None):
    description = models.text(description, "Eine Ergänzung", models.MAX_DESCRIPTION, required=True)
    return write_claim(claim_id, lambda db, claim, members, recorded: apply_event(db, "claim_supplement", claim, recorded, {
        "description": description, "channel": "internal" if customer_id is None else "customer", "actor": actor}, "customer"),
        customer_id, path)


def add_claim_item(claim_id, details, actor, *, customer_id=None, path=None):
    """Weiterer Teilschaden desselben Ereignisses. Er folgt der geltenden Zuordnung."""
    item = models.Item.read(details)

    def action(db, claim, members, recorded):
        if len(claim["items"]) >= models.MAX_ITEMS:
            raise ValueError(f"Ein Schaden enthält höchstens {models.MAX_ITEMS} Teilschäden.")
        if any((known["reported_kind"], known["description"], known["claimant"], known["estimated_amount"]) ==
               (item.damage_kind, item.description, item.claimant, item.estimated_amount) for known in claim["items"]):
            raise ValueError("Dieser Teilschaden ist bereits gemeldet.")
        _apply(db, "claim_item_report", "customer", claim["policy_id"], claim["occurred_on"], recorded,
               {"claim_id": claim_id, "customer_id": claim["customer_id"], "assignment_id": claim["assignment_id"], "item": item,
                "channel": "internal" if customer_id is None else "customer", "actor": actor})
    return write_claim(claim_id, action, customer_id, path)


def add_claim_note(claim_id, content, actor, path=None):
    content = models.text(content, "Eine Notiz", models.MAX_DESCRIPTION, required=True)
    return write_claim(claim_id, lambda db, claim, members, recorded: apply_event(
        db, "claim_note", claim, recorded, {"content": content, "actor": actor}), path=path)


def reassign(db, claim, members, recorded, policy_id, occurred_on, reason, actor, damage_kinds=None):
    """Neue Zuordnung in der Transaktion des Aufrufers. Entscheidungen auf der bisherigen Deckungsprüfung entfallen."""
    day = models.loss_day(occurred_on, recorded)
    require_contract(db, policy_id, members)
    corrected = {} if damage_kinds is None else damage_kinds
    if not isinstance(corrected, dict) or not set(corrected) <= {str(item["position"]) for item in claim["items"]}:
        raise ValueError("Berichtigte Schadenarten beziehen sich auf Nummern vorhandener Teilschäden.")
    _apply(db, "claim_reassignment", "insurer", policy_id, day, recorded,
           {"claim_id": claim["id"], "customer_id": claim["customer_id"], "previous": claim, "reason": reason, "actor": actor,
            "kinds": {item["id"]: corrected.get(str(item["position"]), item["damage_kind"]) for item in claim["items"]}})


def assign_claim(claim_id, policy_id, occurred_on, reason, actor, damage_kinds=None, path=None):
    """Neue Zuordnung mit Deckungsprüfung aller Teilschäden, auch nach einer Vertragsänderung.

    ``damage_kinds`` berichtigt Schadenarten je Nummer des Teilschadens. Nicht genannte bleiben.
    """
    reason = models.text(reason, "Eine Begründung", models.MAX_SHORT, required=True)
    return write_claim(claim_id, lambda db, claim, members, recorded: reassign(
        db, claim, members, recorded, policy_id, occurred_on, reason, actor, damage_kinds), path=path)


def refresh_cover(db, policy_id, since, reason, actor, recorded):
    """Prüft Schäden ab diesem Tag neu, wenn ein geänderter Vertragsstand ihre Deckung ändert. Liefert ihre Nummern."""
    result = []
    for claim in repository.of_policy(db, policy_id, since):
        if any(service.differs(item, service.assess(db, policy_id, claim["customer_id"], claim["occurred_on"], item["damage_kind"]))
               for item in claim["items"]):
            reassign(db, claim, identity.members(db, claim["customer_id"]), recorded, policy_id, claim["occurred_on"], reason, actor)
            result.append(claim["number"])
    return result


def start_claim_review(claim_id, actor, path=None):
    """Nimmt den Schaden in Prüfung, übernimmt sie von einer anderen Person oder bestätigt neue Angaben."""
    def action(db, claim, members, recorded):
        if claim["reviewer"] == actor and not claim["new_information"]:
            raise ValueError("Sie prüfen diesen Schaden bereits.")
        apply_event(db, "claim_review", claim, recorded, {"actor": actor})
    return write_claim(claim_id, action, path=path)


def decide_claim(claim_id, items, actor, path=None):
    """Entscheidet einen oder mehrere Teilschäden. Vorher wird ihre Deckung mit dem heutigen Kenntnisstand verglichen."""
    decided = decisions.read_all(items)

    def action(db, claim, members, recorded):
        if claim["reviewer"] != actor:
            raise ValueError("Bitte den Schaden zuerst in Prüfung nehmen." if claim["reviewer"] is None else
                             f"Diesen Schaden prüft {claim['reviewer']}. Bitte zuerst die Prüfung übernehmen.")
        decide(db, claim, decided, actor, recorded)
    return write_claim(claim_id, action, path=path)


def decide(db, claim, decided, actor, recorded):
    """Prüft und speichert Entscheidungen in der Transaktion des Aufrufers."""
    decisions.check(claim["items"], decided)
    chosen = {decision.position for decision in decided}
    for item in claim["items"]:
        if item["position"] in chosen:
            require_current_cover(db, claim, item)
    apply_event(db, "claim_decision", claim, recorded, {"previous": claim, "decisions": decided, "actor": actor})


def claim_details(claim_id, *, customer_id=None, path=None):
    with closing(open_store(path)) as db:
        return claim_file(db, claim_id, customer_id)


def own_claims(customer_id, path=None):
    with closing(open_store(path)) as db:
        return [_customer_view(_labelled(claim)) for claim in repository.of_customer(db, identity.members(db, customer_id))]


def list_claims(search=None, path=None):
    search = models.text(search, "Der Suchbegriff", models.MAX_SHORT)
    with closing(open_store(path)) as db:
        claims, total = repository.recent(db, search, SHOWN_CLAIMS)
        return {"claims": [_labelled(claim) for claim in claims], "total": total,
                "reserve_totals": repository.reserve_totals(db), "pending_payments": payments.pending(db),
                "defences": defence_view.work_list(db, clock.today())}
