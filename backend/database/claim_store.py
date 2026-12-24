"""Schadenmeldung, Ergänzung, Vertragszuordnung und interne Notiz, je in einer Transaktion."""
from contextlib import closing

from . import clock, consequences
from .store import open_store
from ..modules.claims import models, repository, service
from ..modules.customers import identity
from ..modules.customers.privacy import erasure_journal, measures
from ..modules.policies import holders, tariffs
from ..modules.products.catalog import VERSIONS

SHOWN_CLAIMS = 100
_LABELS = {kind.code: kind.label for version in VERSIONS.values() if version.claim_rules for kind in version.claim_rules.kinds}
# Was der Kunde zu seinem Schaden sieht. Neue Angaben bleiben intern, bis sie hier stehen.
_CUSTOMER_FIELDS = ("id", "number", "policy_id", "recorded_at", "occurred_on", "damage_kind", "damage_label", "status",
                    "status_label", "outcome", "decision_reason", "statements")


def damage_kinds():
    return [{"code": code, "label": label} for code, label in _LABELS.items()]


def _labelled(claim):
    return dict(claim, damage_label=_LABELS.get(claim["damage_kind"], claim["damage_kind"]),
                status_label=repository.STATUS[claim["status"]])


def _customer_view(claim):
    return {key: claim[key] for key in _CUSTOMER_FIELDS if key in claim}


def _own(db, claim_id, customer_id):
    claim = repository.get(db, claim_id)
    if customer_id is not None and not holders.same(db, claim["customer_id"], customer_id):
        raise repository.UnknownClaim("Schaden nicht gefunden.")
    return claim


def _details(db, claim_id, customer_id=None):
    claim = _labelled(_own(db, claim_id, customer_id))
    claim["statements"] = repository.statements(db, claim_id)
    if customer_id is not None:
        return _customer_view(claim)
    root = identity.canonical(db, claim["customer_id"])
    person = identity.version_at(db, root) or {}
    current = service.assess(db, claim["policy_id"], claim["customer_id"], claim["occurred_on"], claim["damage_kind"])
    return dict(claim, customer_id=root, customer_name=" ".join(person.get(f, "") for f in ("first_name", "last_name")).strip(),
                policies=holders.ever_held(db, identity.members(db, root)),
                assignments=[dict(item, damage_label=_LABELS.get(item["damage_kind"], item["damage_kind"]))
                             for item in repository.assignments(db, claim_id)],
                notes=repository.notes(db, claim_id),
                changed={key: current[key] for key in ("outcome", "decision_reason", "product_version", "coverage_limit")}
                if service.differs(claim, current) else None)


def _apply(db, code, initiator, policy_id, day, recorded, change):
    """Führt die Folgen aus, die der Vorgangskatalog der Produktversion am Schadentag vorsieht."""
    version = tariffs.at(db, policy_id, day)
    service.rules(version)
    event = version.business_events.resolve(code, initiator, "claim")
    consequences.apply(db, event, consequences.Context(policy_id, recorded, {"effective_at": day}, change=change))


def _require_contract(db, policy_id, members):
    if not isinstance(policy_id, str) or policy_id not in holders.ever_held(db, members):
        raise ValueError("Police nicht gefunden.")
    if erasure_journal.contract_erased(db, policy_id, members):
        raise ValueError("Die Daten dieses Vertrags wurden gelöscht.")


def report_claim(policy_id, details, actor, *, customer_id=None, path=None):
    """Meldung im Portal mit ``customer_id``. Intern zählt der Versicherungsnehmer am Schadentag."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        report = models.Report.read(recorded, **details)
        if not isinstance(policy_id, str) or (
                customer_id is not None and policy_id in holders.ever_held(db, identity.members(db, customer_id))
                and not holders.visible_tenures(db, policy_id, customer_id, recorded[:10])):
            raise ValueError("Police nicht gefunden.")
        owner = identity.canonical(db, customer_id or holders.holder_at(db, policy_id, report.occurred_on))
        members = identity.members(db, owner)
        measures.require_unrestricted(db, owner)
        _require_contract(db, policy_id, members)
        known = repository.duplicate(db, members, policy_id, report)
        if known:
            raise ValueError(f"Dieser Schaden ist bereits unter {known} gemeldet.")
        change = {"customer_id": owner, "report": report, "channel": "internal" if customer_id is None else "customer",
                  "actor": actor, "damage_kind": report.damage_kind, "reason": None}
        _apply(db, "claim_report", "customer", policy_id, report.occurred_on, recorded, change)
        return _details(db, change["claim_id"], customer_id)


def _write(claim_id, action, customer_id=None, path=None):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        claim = _own(db, claim_id, customer_id)
        measures.require_unrestricted(db, claim["customer_id"])
        members = identity.members(db, claim["customer_id"])
        _require_contract(db, claim["policy_id"], members)
        action(db, claim, members, clock.utc_now())
        return _details(db, claim_id, customer_id)


def supplement_claim(claim_id, description, actor, *, customer_id=None, path=None):
    description = models.text(description, "Eine Ergänzung", models.MAX_DESCRIPTION, required=True)
    return _write(claim_id, lambda db, claim, members, recorded: repository.supplement(
        db, claim_id, description, "internal" if customer_id is None else "customer", actor, recorded), customer_id, path)


def add_claim_note(claim_id, content, actor, path=None):
    content = models.text(content, "Eine Notiz", models.MAX_DESCRIPTION, required=True)
    return _write(claim_id, lambda db, claim, members, recorded: repository.note(db, claim_id, content, actor, recorded), path=path)


def assign_claim(claim_id, policy_id, occurred_on, damage_kind, reason, actor, path=None):
    """Hält eine neue Zuordnung fest, auch zur erneuten Prüfung nach einer Vertragsänderung."""
    reason = models.text(reason, "Eine Begründung", models.MAX_SHORT, required=True)

    def action(db, claim, members, recorded):
        day = models.loss_day(occurred_on, recorded)
        _require_contract(db, policy_id, members)
        _apply(db, "claim_reassignment", "insurer", policy_id, day, recorded,
               {"claim_id": claim_id, "customer_id": claim["customer_id"], "previous": claim, "damage_kind": damage_kind,
                "reason": reason, "actor": actor})
    return _write(claim_id, action, path=path)


def claim_details(claim_id, *, customer_id=None, path=None):
    with closing(open_store(path)) as db:
        return _details(db, claim_id, customer_id)


def own_claims(customer_id, path=None):
    with closing(open_store(path)) as db:
        return [_customer_view(_labelled(claim)) for claim in repository.of_customer(db, identity.members(db, customer_id))]


def list_claims(search=None, path=None):
    search = models.text(search, "Der Suchbegriff", models.MAX_SHORT)
    with closing(open_store(path)) as db:
        claims, total = repository.recent(db, search, SHOWN_CLAIMS)
        return {"claims": [_labelled(claim) for claim in claims], "total": total}
