"""Schadenmeldung, Nachmeldung von Teilschäden, Ergänzung, Vertragszuordnung, Notiz, Prüfung und Entscheidung, je in einer Transaktion."""
from contextlib import closing
from dataclasses import replace
from decimal import Decimal

from . import case_store, clock, consequences, defence_view, recourse_view, small_claim_view
from .store import open_store
from ..modules.claims import advances, consents, coverage, decisions, dialogue, models, payments, repository, reserves, service, small_claim_journal, small_claims
from ..modules.customers import identity
from ..modules.customers.privacy import erasure_journal, measures
from ..modules.documents import attachments
from ..modules.injuries import annuities, large_losses
from ..modules.policies import holders, tariffs
from ..modules.products.catalog import VERSIONS

SHOWN_CLAIMS = 100
_LABELS = {kind.code: kind.label for version in VERSIONS.values() if version.claim_rules for kind in version.claim_rules.kinds}
# Was der Kunde zu seinem Schaden sieht. Neue Angaben bleiben intern, bis sie hier stehen.
_CUSTOMER_FIELDS = ("id", "number", "policy_id", "recorded_at", "occurred_on", "status", "status_label", "outcome", "in_defence", "statements", "attachments", "proceedings", "advance", "instant_decision", "demand", "third_parties")
_CUSTOMER_ITEM_FIELDS = ("position", "damage_kind", "damage_label", "description", "claimant", "estimated_amount", "channel",
                         "recorded_at", "outcome", "decision_reason", "decision", "advance", "paid", "reclaim", "coverage_check", "dialogue")


def damage_kinds():
    return [{"code": code, "label": label} for code, label in _LABELS.items()]


def _with_labels(items):
    return [dict(item, damage_label=_LABELS.get(item["damage_kind"], item["damage_kind"])) for item in items]


def _with_result(entry):
    return entry and dict(entry, label="Abschlag" if entry.get("advance") else decisions.OUTCOMES[entry["outcome"]])


def _labelled(claim):
    return dict(claim, items=[dict(item, decision=_with_result(item["decision"])) for item in _with_labels(claim["items"])],
                advance=advances.state(claim, clock.today()), status_label=repository.STATUS[claim["status"]])


def _coverage_check(item):
    """Befund für den Kunden, ohne interne Gründe. Leistungen erst, wenn die Zuordnung feststeht."""
    finding = item["finding"]
    return {"outcome": finding["outcome"], "label": coverage.OUTCOMES[finding["outcome"]],
            "coverages": [entry["title"] for entry in finding["coverages"]] if finding["outcome"] == "assigned" else []}


def _dialogue_open(version, item):
    return coverage.is_detailed(version) and item["outcome"] == "insured" and item["decision"] is None and item["finding"]["basis"] != "person"


def _dialogue(version, item, entries, internal):
    """Transkript und nächste Frage. Wer intern geantwortet hat, sieht der Kunde nicht."""
    available = _dialogue_open(version, item)
    return {"available": available, "status": dialogue.status(entries), "notice": dialogue.NOTICE if available else None,
            "next": dialogue.describe(dialogue.next_question(version, dialogue.current(entries))) if available else None,
            "questions": {key: dialogue.describe(dialogue.QUESTIONS[key]) for key in dialogue.current(entries)} if available else {},
            "entries": [entry if internal else {key: value for key, value in entry.items() if key != "recorded_by"} for entry in entries]}


def _customer_view(claim):
    return {**{key: claim[key] for key in _CUSTOMER_FIELDS if key in claim},
            "items": [{key: item[key] for key in _CUSTOMER_ITEM_FIELDS if key in item} for item in
                      (dict(item, coverage_check=_coverage_check(item)) for item in claim["items"])]}


def _own(db, claim_id, customer_id):
    claim = repository.get(db, claim_id)
    if customer_id is not None and not holders.same(db, claim["customer_id"], customer_id):
        raise repository.UnknownClaim("Schaden nicht gefunden.")
    return claim


def undecided(claim):
    return any(item["outcome"] == "insured" and item["decision"] is None for item in claim["items"])


def claim_file(db, claim_id, customer_id=None):
    claim = _labelled(_own(db, claim_id, customer_id))
    claim["statements"] = repository.statements(db, claim_id)
    claim["instant_decision"] = {**consents.of_claim(db, claim_id), "available": undecided(claim)}
    # Dateien des Versicherers zum Schaden sind Arbeitsunterlagen und bleiben intern.
    claim["attachments"] = [attachments.view(item, customer_id is None) for item in attachments.listed(db, "claim_id", claim_id)
                            if customer_id is None or item["sender"] == "customer"]
    version = tariffs.at(db, claim["policy_id"], claim["occurred_on"])
    transcripts = repository.dialogues(db, [item["id"] for item in claim["items"]])
    for item in claim["items"]:
        item["dialogue"] = _dialogue(version, item, transcripts[item["id"]], customer_id is None)
    if customer_id is not None:
        return _customer_view(claim | defence_view.for_customer(db, claim_id) | {"demand": small_claim_view.for_customer(db, claim), "third_parties": recourse_view.for_customer(db, claim_id)})
    root = identity.canonical(db, claim["customer_id"])
    person = identity.version_at(db, root) or {}
    for item in claim["items"]:
        current = service.reassess(db, claim["policy_id"], claim["customer_id"], claim["occurred_on"], item)
        item["payments"] = [dict(entry, state_label=payments.STATES[entry["state"]], recipient_label=payments.RECIPIENTS[entry["recipient"]])
                            for entry in item["payments"]]
        item["deductible"] = service.deductible(item)
        item["changed"] = ({key: current[key] for key in ("outcome", "decision_reason", "product_version", "coverage_limit")}
                           if service.differs(item, current) else None)
    origins = case_store.origins(db, claim_id)
    result = dict(claim, customer_id=root, coverages=[{"id": content.id, "title": content.title} for content in version.contents],
                first_premium_note=service.first_premium_note(db, claim), customer_name=" ".join(person.get(f, "") for f in ("first_name", "last_name")).strip(),
                policies=holders.ever_held(db, identity.members(db, root)),
                assignments=[dict(entry, items=_with_labels(entry["items"])) for entry in repository.assignments(db, claim_id)],
                reviews=repository.reviews(db, claim_id),
                decisions=[dict(_with_result(entry), basis=origins.get(entry["id"])) for entry in repository.decisions(db, claim_id)],
                reserves=[dict(entry, basis_label=reserves.BASES[entry["basis"]]) for entry in repository.reserves(db, claim_id)],
                advance_requests=advances.history(db, claim_id), advance_grounds=advances.GROUNDS, notes=repository.notes(db, claim_id), small_claim=small_claim_view.for_staff(db, claim), recourse=recourse_view.for_staff(db, claim_id), **defence_view.of_claim(db, claim, clock.today()))
    return dict(result, preparation=case_store.of_claim(db, result, version))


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
    if service.differs(item, service.reassess(db, claim["policy_id"], claim["customer_id"], claim["occurred_on"], item)):
        raise ValueError(f"Die Deckung von Teilschaden Nr. {item['position']} hat sich geändert. "
                         "Bitte zuerst die Zuordnung neu speichern.")


def _instant_decision(db, claim_id, owner, members, wanted, notice_version, actor, recorded):
    """Einwilligung des Kunden bei der Meldung. Ohne eigene Wahl gilt seine Einstellung."""
    general = consents.setting(db, members)["granted"]
    if wanted and not general:
        consents.require_notice(notice_version)
    if general if wanted is None else wanted:
        consents.record(db, owner, claim_id, True, "setting" if general else "claim", actor, recorded)


def report_claim(policy_id, details, actor, *, customer_id=None, instant_decision=None, notice_version=None, path=None):
    """Meldung im Portal mit ``customer_id``. Intern zählt der Versicherungsnehmer am Schadentag, eine Einwilligung entsteht dort nicht."""
    if instant_decision is not None and not isinstance(instant_decision, bool):
        raise ValueError("Bitte angeben, ob Sie einwilligen.")
    if customer_id is None and instant_decision:
        raise ValueError("Einwilligen kann nur der Kunde selbst im Portal.")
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
        if customer_id is not None:
            _instant_decision(db, change["claim_id"], owner, members, instant_decision, notice_version, actor, recorded)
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
    changed = {item["id"] for item in claim["items"] if corrected.get(str(item["position"]), item["damage_kind"]) != item["damage_kind"]}
    _apply(db, "claim_reassignment", "insurer", policy_id, day, recorded,
           {"claim_id": claim["id"], "customer_id": claim["customer_id"], "previous": claim, "reason": reason, "actor": actor, "corrected": changed,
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
        if any(service.differs(item, service.reassess(db, policy_id, claim["customer_id"], claim["occurred_on"], item))
               for item in claim["items"]):
            reassign(db, claim, identity.members(db, claim["customer_id"]), recorded, policy_id, claim["occurred_on"], reason, actor)
            result.append(claim["number"])
    return result


def _item(claim, position):
    found = next((item for item in claim["items"] if type(position) is int and item["position"] == position), None)
    if found is None:
        raise ValueError("Diesen Teilschaden gibt es nicht.")
    return found


def _talk(claim_id, code, position, build, actor, customer_id, path):
    def action(db, claim, members, recorded):
        item, version = _item(claim, position), tariffs.at(db, claim["policy_id"], claim["occurred_on"])
        if not _dialogue_open(version, item):
            raise ValueError("Zu diesem Teilschaden ist kein Dialog möglich. Bitte ergänzen Sie Ihre Angaben als Text.")
        entries = repository.dialogues(db, [item["id"]])[item["id"]]
        entry = build(version, entries)
        known = next((old for old in reversed(entries) if old["kind"] == "answer" and old["question"] == entry.get("question")), None)
        if known and (known["answer"], known["content"]) == (entry["answer"], entry["content"]):
            return  # Dieselbe Antwort noch einmal gesendet
        apply_event(db, code, claim, recorded, {
            "item_id": item["id"], "entry": entry, "channel": "internal" if customer_id is None else "customer", "actor": actor,
            "customer_id": claim["customer_id"], "assignment_id": claim["assignment_id"], "kinds": {item["id"]: item["damage_kind"]}, "previous": claim}, "customer")
    return write_claim(claim_id, action, customer_id, path)


def answer_claim_question(claim_id, position, question, answer, actor, text=None, *, customer_id=None, path=None):
    """Antwort im Schadendialog. Eine Korrektur ist ein weiterer Eintrag."""
    return _talk(claim_id, "claim_dialogue_answer", position, lambda version, entries: dialogue.answer(version, entries, question, answer, text),
                 actor, customer_id, path)


def complete_claim_dialogue(claim_id, position, actor, text=None, *, customer_id=None, path=None):
    """Schließt den Dialog ab und ordnet den Teilschaden neu zu."""
    return _talk(claim_id, "claim_dialogue_completion", position, lambda version, entries: dialogue.complete(version, entries, text), actor, customer_id, path)


def confirm_claim_coverage(claim_id, position, assessment_id, coverages, reason, actor, path=None):
    """Eine Person legt die Leistungen fest, die erste führt. Ohne Leistung ist der Teilschaden nicht gedeckt."""
    reason = models.text(reason, "Eine Begründung", models.MAX_ITEM, required=True)

    def action(db, claim, members, recorded):
        item = _item(claim, position)
        if claim["reviewer"] != actor:
            raise ValueError("Bitte den Schaden zuerst selbst in Prüfung nehmen.")
        if item["assessment_id"] != assessment_id:
            raise ValueError(f"Teilschaden Nr. {position} wurde inzwischen neu geprüft. Bitte den Schaden neu öffnen.")
        if item["outcome"] == "insured":
            require_current_cover(db, claim, item)
        kind, assessment, finding = service.confirm(db, claim, item, coverages, reason)
        known = item["finding"]
        if (known["outcome"], known["basis"], known["reason"], [entry["coverage_id"] for entry in known["coverages"]]) == (
                finding["outcome"], "person", reason, [entry["coverage_id"] for entry in finding["coverages"]]):
            raise ValueError("Diese Zuordnung ist bereits gespeichert.")
        apply_event(db, "claim_coverage_assignment", claim, recorded, {
            "item_id": item["id"], "assignment_id": claim["assignment_id"], "kind": kind, "assessment": assessment, "finding": finding,
            "actor": actor, "previous": claim})
    return write_claim(claim_id, action, path=path)


def start_claim_review(claim_id, actor, path=None):
    """Nimmt den Schaden in Prüfung, übernimmt sie von einer anderen Person oder bestätigt neue Angaben."""
    def action(db, claim, members, recorded):
        if claim["reviewer"] == actor and not claim["new_information"]:
            raise ValueError("Sie prüfen diesen Schaden bereits.")
        apply_event(db, "claim_review", claim, recorded, {"actor": actor})
    return write_claim(claim_id, action, path=path)


def decide_claim(claim_id, items, preparation, actor, path=None):
    """Entscheidet einen oder mehrere Teilschäden. Vorher wird ihre Deckung mit dem heutigen Kenntnisstand verglichen.

    ``preparation`` ist die Prüfsumme der Aufbereitung, die der Person vorlag.
    """
    entries = decisions.read_all(items)

    def action(db, claim, members, recorded):
        if claim["reviewer"] != actor:
            raise ValueError("Bitte den Schaden zuerst in Prüfung nehmen." if claim["reviewer"] is None else
                             f"Diesen Schaden prüft {claim['reviewer']}. Bitte zuerst die Prüfung übernehmen.")
        if small_claims.blocks([entry.outcome for entry in entries], small_claim_journal.hints(db, claim_id)):
            raise ValueError("Zu diesem Schaden gibt es ungeprüfte Auffälligkeiten. Bitte zuerst klären. Bis dahin ist nur die volle Leistung möglich.")
        case = case_store.require(claim_file(db, claim_id)["preparation"], preparation)
        reasons = {entry.position: case_store.choose(case, str(entry.position), "claim_decision", entry.outcome, entry.choice)
                   for entry in decisions.known(claim["items"], entries)}
        decided = [replace(entry, reason=reasons[entry.position]["text"], choice=None) for entry in entries]
        decide(db, claim, decided, actor, recorded, {"case": case, "reasons": reasons})
        for entry in decided:
            if entry.payment:
                propose_with_decision(db, claim_id, entry.position, entry.payment, actor, recorded)
    return write_claim(claim_id, action, path=path)


def propose_with_decision(db, claim_id, position, recipient, actor, recorded):
    """Der Zahlungsvorschlag folgt aus der Entscheidung (B18). Die Freigabe braucht weiter eine zweite Person."""
    claim = repository.get(db, claim_id)
    item = payments.item_at(claim, position)
    if Decimal(item["payable"]) > 0:
        apply_event(db, "claim_payment_proposal", claim, recorded, {"item": item, "recipient": recipient, "actor": actor})


def require_management(db, claim, recorded, amounts=None):
    """Großschaden: Steigen die Leistungen über die Grenze, müssen vorher zwei Personen der Geschäftsleitung zustimmen. Ohne ``amounts`` zählt der erreichte Stand."""
    capital = annuities.capital(db, claim["id"], clock.business_day(recorded))
    before = large_losses.benefit(claim["items"]) + capital if amounts is not None else large_losses.ZERO
    large_losses.require(db, claim, large_losses.benefit(claim["items"], amounts) + capital, before)


def _require_room(db, claim, recorded, amounts):
    """Auch Renten verbrauchen die Leistungsgrenze. Eine Kürzung bleibt möglich."""
    for part in (item for item in claim["items"] if amounts.get(item["position"]) and item["coverage_limit"] is not None):
        same = [item for item in claim["items"] if item["coverage_id"] == part["coverage_id"]]
        capital = annuities.capital(db, claim["id"], clock.business_day(recorded), items={item["id"] for item in same})
        total = large_losses.benefit(same, amounts) + capital
        if capital and total > Decimal(part["coverage_limit"]) and total > large_losses.benefit(same) + capital:
            raise ValueError(f"Mit den Renten überschreiten die Leistungen von zusammen {total:.2f} {part['currency']} die Leistungsgrenze von {part['coverage_limit']} {part['currency']} je Schaden.")


def decide(db, claim, decided, actor, recorded, basis=None, automatic=False, judged=False):
    """Prüft und speichert Entscheidungen in der Transaktion des Aufrufers. ``basis`` fehlt nach Einspruch und Urteil und bei ``automatic``, der Zusage nach Regel.

    ``judged``: Ein Gericht hat entschieden. Das hält die Geschäftsleitung nicht auf, erst die Zahlung braucht ihre Zustimmung.
    """
    decisions.check(claim["items"], decided)
    if not judged:
        amounts = {decision.position: decision.amount for decision in decided}
        _require_room(db, claim, recorded, amounts)
        require_management(db, claim, recorded, amounts)
    chosen = {decision.position for decision in decided}
    for item in claim["items"]:
        if item["position"] in chosen:
            require_current_cover(db, claim, item)
    apply_event(db, "claim_decision", claim, recorded, {"previous": claim, "decisions": decided, "actor": actor, "basis": basis, "automatic": automatic})


def request_claim_advance(claim_id, actor, *, customer_id=None, path=None):
    """Der Kunde verlangt einen Abschlag. Ob er das schon kann, entscheidet die Regel ohne Mitarbeitende."""
    def action(db, claim, members, recorded):
        advances.check_request(claim, clock.business_day(recorded))
        apply_event(db, "claim_advance_request", claim, recorded, {
            "channel": "internal" if customer_id is None else "customer", "actor": actor}, "customer")
    return write_claim(claim_id, action, customer_id, path)


def answer_claim_advance(claim_id, request_id, outcome, reason, preparation, actor, items=None, ground=None, path=None):
    """Die prüfende Person gewährt den voraussichtlichen Mindestbetrag oder lehnt mit gesetzlichem Grund ab."""
    granted = advances.read_answer(outcome, items, ground)

    def action(db, claim, members, recorded):
        known = advances.state(claim, clock.business_day(recorded))["request"]
        if known is None or known["id"] != request_id:
            raise ValueError("Dieses Verlangen ist nicht mehr offen. Bitte den Schaden neu öffnen.")
        if claim["reviewer"] != actor:
            raise ValueError("Bitte den Schaden zuerst selbst in Prüfung nehmen.")
        case = case_store.require(claim_file(db, claim_id)["preparation"], preparation)
        chosen_reason = case_store.choose(case, "advance", "claim_advance_decision", ground or "granted", reason)
        advances.check_amounts(claim, granted, clock.business_day(recorded))
        chosen = [decisions.Decision(entry["position"], entry["assessment_id"], "partial", chosen_reason["text"], entry["amount"]) for entry in granted]
        decisions.check(claim["items"], chosen)
        _require_room(db, claim, recorded, {entry.position: entry.amount for entry in chosen})
        require_management(db, claim, recorded, {entry.position: entry.amount for entry in chosen})
        for entry in chosen:
            require_current_cover(db, claim, _item(claim, entry.position))
        apply_event(db, "claim_advance_decision", claim, recorded, {
            "previous": claim, "decisions": chosen, "request_id": request_id, "outcome": outcome, "ground": ground,
            "reason": chosen_reason["text"], "actor": actor, "basis": {"case": case, "reasons": {None: chosen_reason}}})
    return write_claim(claim_id, action, path=path)


def claim_details(claim_id, *, customer_id=None, path=None):
    with closing(open_store(path)) as db:
        return claim_file(db, claim_id, customer_id)


def own_claims(customer_id, path=None):
    with closing(open_store(path)) as db:
        return [_customer_view(_labelled(claim)) for claim in repository.of_customer(db, identity.members(db, customer_id))]


def _advance_requests(db):
    """Offene Verlangen. Sie haben Vorrang, weil der Abschlag sofort geschuldet ist."""
    found = (repository.get(db, claim_id) for claim_id in advances.pending(db))
    return [{"claim_id": claim["id"], "number": claim["number"], "recorded_at": claim["advance_request"]["recorded_at"]}
            for claim in found if advances.undecided(claim)]


def list_claims(search=None, path=None):
    search = models.text(search, "Der Suchbegriff", models.MAX_SHORT)
    with closing(open_store(path)) as db:
        claims, total = repository.recent(db, search, SHOWN_CLAIMS)
        return {"claims": [_labelled(claim) for claim in claims], "total": total,
                "reserve_totals": repository.reserve_totals(db), "pending_payments": payments.pending(db),
                "advance_requests": _advance_requests(db), "defences": defence_view.work_list(db, clock.today())}
