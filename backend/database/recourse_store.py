"""Rückgriff bei Dritten, siehe docs/schaden/rueckgriff.md: Beteiligte melden, nach jeder Zahlung prüfen, fordern und Eingänge festhalten.

Die App versendet nichts an Dritte. Vor Gericht führt ``recovery_store`` die Forderung weiter.
"""
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal

from . import clock, recovery_statement, settlement
from .claim_store import write_claim
from .store import open_store
from ..modules.billing.payments import positive_amount
from ..modules.claims import dialogue, models, recourse, recourse_journal as journal, repository, service
from ..modules.customers.privacy import measures
from ..modules.disputes import ancillary, journal as disputes, proceedings, recoveries
from ..modules.followups import journal as rule_journal
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import RECOURSE as PROCESS

RULES, ACTOR, UnknownCase = recourse.RULES, recourse.ACTOR, journal.UnknownCase
PROVISIONS = "§ 86 VVG; § 426 BGB; Art. 6 Abs. 1 Buchst. f, Art. 14 DSGVO"
CURRENCY, SHOWN = "EUR", 50


# Beteiligte

def report_party(claim_id, values, actor, *, customer_id=None, party_id=None, path=None):
    """Erfasst einen weiteren Beteiligten oder berichtigt ihn. Jede Berichtigung ist eine neue Fassung, auch eines vom Kunden gemeldeten."""
    party = recourse.read_party(values, customer_id is not None)

    def action(db, claim, members, recorded):
        known = journal.parties(db, claim_id)
        former = next((entry for entry in known if entry["root_id"] == party_id), None)
        if party_id is not None and former is None:
            raise ValueError("Diesen Beteiligten gibt es nicht.")
        if any((entry["kind"], entry["name"].casefold()) == (party["kind"], party["name"].casefold()) for entry in known if entry is not former):
            raise ValueError("Dieser Beteiligte ist bereits gespeichert.")
        if former is None and len(known) >= recourse.MAX_PARTIES:
            raise ValueError(f"Ein Schaden nennt höchstens {recourse.MAX_PARTIES} weitere Beteiligte.")
        if former and all(former[key] == value for key, value in party.items()):
            raise ValueError("An den Angaben ändert sich nichts.")
        cases = [case for case in journal.of_claim(db, claim_id) if former and case["party_id"] == party_id and case["state"] in recourse.LIVE]
        if party["street"] is None and any(case["demand"] for case in cases) and not recourse.excluded(party):
            raise ValueError("Zu diesem Beteiligten läuft eine Forderung. Dafür wird die Anschrift benötigt.")
        journal.insert(db, "claim_third_parties", {"claim_id": claim_id, "root_id": party_id, **party, "channel": "internal" if customer_id is None else "customer"}, actor, recorded)
        for case in cases if recourse.excluded(party) else ():
            _stop(db, case, recourse.assess(party, recourse.Facts(Decimal(0)), 1).reasons[0], recorded)
    return write_claim(claim_id, action, customer_id, path)


def _stop(db, case, reason, recorded):
    """Die Regel beendet einen Rückgriff nur zugunsten des Dritten."""
    journal.insert(db, "recourse_decisions", {"case_id": case["id"], "kind": "drop", "paid": _last_paid(db, case), "currency": CURRENCY, "reason": reason, "ruleset": RULES.version}, ACTOR, recorded)
    rule_journal.record(db, PROCESS, RULES.version, "recourse", case["id"], "dropped", f"Rückgriff {case['number']} beendet.", {"claim_id": case["claim_id"], "party": case["party_id"]},
                        PROVISIONS, recorded, policy_id=case["policy_id"], actor=ACTOR)


def _last_paid(db, case):
    found = journal.checks(db, case["claim_id"])
    return found[-1]["paid"] if found else "0.00"


# Prüfung nach jeder Zahlung

def _facts(db, claim, today):
    paid = [item for item in claim["items"] if Decimal(item["paid"])]
    total = sum((Decimal(item["paid"]) for item in paid), recourse.ZERO) + journal.annuities_paid(db, claim["id"])
    answers = repository.dialogues(db, [item["id"] for item in claim["items"]])
    causers = {(dialogue.completed(entries) or {"facts": {}})["facts"].get("causer") for entries in answers.values()}
    return recourse.Facts(
        total, bool(paid) and all(item["damage_kind"] == "bad_debt" for item in paid), "other" in causers,
        any(service.deductible(item) or item["decision"] and item["decision"]["outcome"] == "partial" for item in paid), bool(disputes.claims_contested(db, [claim["id"]])) or bool(proceedings.defended(db, [claim["id"]])),
        ancillary.limitation(claim["occurred_on"], [], today)["state"] == "expired")


def _demand(db, case, facts, share, customer_first, reason, actor, recorded):
    """Speichert Forderung und Wortlaut. Der Betrag folgt immer aus Zahlung und Anteil."""
    today, amount = clock.business_day(recorded), recourse.share_of(facts.paid, share)
    received = sum((Decimal(entry["amount"]) for entry in case["receipts"]), recourse.ZERO)
    if amount <= received:
        raise ValueError(f"Die Forderung von {amount} {CURRENCY} ist durch Eingänge schon ausgeglichen. Bitte den Rückgriff beenden oder den Anteil ändern.")
    customer, due = settlement.recipient(db, case["customer_id"]), RULES.due_on(today)
    letter = recourse.letter(case["number"], case, case["party"], f"{customer['first_name']} {customer['last_name']}", facts.paid, share, amount, CURRENCY, due, reason)
    journal.insert(db, "recourse_decisions", {"case_id": case["id"], "kind": "demand", "share": share, "paid": str(facts.paid), "amount": str(amount), "currency": CURRENCY, "due_on": due,
                                              "customer_first": int(customer_first), "reason": reason, "letter": letter, "ruleset": RULES.version}, actor, recorded)


def _examine_party(db, claim, party, facts, share, acting, recorded):
    """Ergebnis zu einem Beteiligten. Die Regel legt Fälle an, beendet unbegründete und fordert nur mit Freigabe."""
    finding = recourse.assess(party, facts, share)
    known = [case for case in journal.of_claim(db, claim["id"]) if case["party_id"] == party["root_id"]]
    live = next((case for case in known if case["state"] != "dropped"), None)
    if finding.outcome == "none":
        if live and live["state"] == "open":  # Eine gestellte Forderung ändert oder beendet eine Person.
            _stop(db, live, finding.reasons[0], recorded)
        return finding
    if live is None and any(case["decisions"][-1]["recorded_by"] != ACTOR for case in known):
        return finding  # Was eine Person verworfen hat, legt die Regel nicht erneut an.
    case_id = live["id"] if live else journal.create(db, claim["id"], party["root_id"], recorded)
    if finding.outcome == "demand" and acting and (live is None or live["state"] == "open"):
        reason = "Nach unserer Akte haften Sie neben unserem Kunden. Ohne abweichende Anhaltspunkte tragen alle Haftenden gleiche Teile." if share < 100 else \
            "Sie schulden unserem Kunden den Ersatz dieses Schadens. Wir haben ihn an Ihrer Stelle entschädigt."
        _demand(db, journal.find(db, case_id), facts, share, False, reason, ACTOR, recorded)
        made = journal.find(db, case_id)
        rule_journal.record(db, PROCESS, RULES.version, "recourse", case_id, "demanded", f"Rückgriff {made['number']}: {made['demand']['amount']} {CURRENCY} gefordert.",
                            {"claim_id": claim["id"], "party": party["root_id"], "paid": str(facts.paid), "share": share}, PROVISIONS, recorded, policy_id=claim["policy_id"], actor=ACTOR)
    return finding


def _examine(db, claim_id, recorded):
    claim = repository.get(db, claim_id)
    try:
        measures.require_unrestricted(db, claim["customer_id"])
    except ValueError:
        return False  # Bei eingeschränkter Verarbeitung ruht die Prüfung, sie bleibt fällig.
    facts, parties = _facts(db, claim, clock.business_day(recorded)), journal.parties(db, claim_id)
    share, acting = recourse.default_share(parties, facts.only_titles), oversight.may_run(db, PROCESS, RULES.version)
    findings = [(party, _examine_party(db, claim, party, facts, share, acting, recorded)) for party in parties]
    if findings:
        outcome = next(code for code in ("demand", "person", "none") if code == "none" or any(found.outcome == code for _, found in findings))
        reasons = [f"{party['name']}: {reason}" for party, found in findings for reason in found.reasons]
    elif facts.other_causer and facts.paid >= RULES.minimum:
        outcome, reasons = "missing", ["Nach den Antworten hat eine andere Person den Schaden verursacht. Sie ist noch nicht erfasst."]
    else:
        outcome, reasons = "none", ["Die Akte nennt keinen weiteren Beteiligten."]
    journal.record_check(db, claim_id, facts.paid, outcome, reasons, ACTOR, recorded)
    return outcome != "none"


def supervise(today=None, path=None):
    """Tageslauf: prüft jeden Schaden, zu dem seit der letzten Prüfung gezahlt, zurückgezahlt oder ein Beteiligter geändert wurde."""
    with closing(open_store(path)) as db:
        found = journal.due(db)
        changed = failed = 0
        for claim_id in found:
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    changed += _examine(db, claim_id, clock.utc_now())
            except Exception as error:  # Ein fehlerhafter Fall darf die übrigen nicht aufhalten.
                failed += 1
                print(f"Rückgriff zu Schaden {claim_id}: {type(error).__name__}, wird wiederholt.")
    return len(found), changed, failed


# Entscheidungen und Eingänge

def _act(case_id, action, path):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        case = journal.find(db, case_id)
        measures.require_unrestricted(db, case["customer_id"])
        action(db, case, clock.utc_now())
        return _details(db, case_id)


def _claimed(db, case):
    """Eine laufende Forderungssache zu diesem Rückgriff."""
    return f"recourse:{case['id']}" in recoveries.taken(db, case["policy_id"], case["claim_id"])


def demand(case_id, share, customer_first, reason, actor, path=None):
    """Eine sachkundige Person fordert den Dritten auf oder ändert die Forderung."""
    share, reason = recourse.read_share(share), models.text(reason, "Eine Begründung", models.MAX_ITEM, required=True)
    if type(customer_first) is not bool:
        raise ValueError("Bitte angeben, ob der Vorrang des Kunden geprüft ist.")

    def action(db, case, recorded):
        party, facts = case["party"], _facts(db, repository.get(db, case["claim_id"]), clock.business_day(recorded))
        if case["state"] == "dropped":
            raise ValueError("Dieser Rückgriff ist beendet.")
        if party["relation"] != "none" or party["liable"] == "no":
            raise ValueError("Gegen diesen Beteiligten ist kein Rückgriff möglich. Haushalt, Mitversicherung und Mithaftung müssen geklärt sein (§ 86 Abs. 3 VVG).")
        if party["street"] is None:
            raise ValueError("Bitte zuerst die Anschrift des Beteiligten ergänzen.")
        if facts.customer_part and not customer_first:
            raise ValueError("Der Kunde trägt einen Teil seines Schadens selbst. Bitte bestätigen, dass seine Ansprüche vorgehen (§ 86 Abs. 1 VVG).")
        if _claimed(db, case):
            raise ValueError("Diese Forderung wird bereits gerichtlich geltend gemacht.")
        _demand(db, case, facts, share, customer_first, reason, actor, recorded)
    return _act(case_id, action, path)


def drop(case_id, reason, actor, path=None):
    """Der Rückgriff wird nicht weiterverfolgt. Bezahlte Beträge bleiben gespeichert."""
    reason = models.text(reason, "Eine Begründung", models.MAX_ITEM, required=True)

    def action(db, case, recorded):
        if case["state"] in ("settled", "dropped") and not case["changed"]:
            raise ValueError("Dieser Rückgriff ist schon abgeschlossen.")
        if _claimed(db, case):
            raise ValueError("Diese Forderung wird gerichtlich geltend gemacht. Bitte zuerst die Forderungssache zurückziehen oder das Verfahren beenden.")
        journal.insert(db, "recourse_decisions", {"case_id": case_id, "kind": "drop", "paid": _last_paid(db, case), "currency": CURRENCY, "reason": reason, "ruleset": RULES.version}, actor, recorded)
    return _act(case_id, action, path)


def _require_demanded(case):
    if case["state"] not in ("demanded", "disputed"):
        raise ValueError(f"Dazu braucht es eine offene Forderung, der Stand ist: {case['state_label']}.")


def answer(case_id, outcome, content, received_on, actor, path=None):
    """Was der Dritte geantwortet hat. Eine bestrittene Forderung prüft eine Person."""
    if outcome not in tuple(recourse.ANSWERS):
        raise ValueError("Bitte „Anerkannt“ oder „Bestritten“ wählen.")
    content, received_on = models.text(content, "Der Inhalt der Antwort", models.MAX_DESCRIPTION, required=True), clock.effective_date(received_on)

    def action(db, case, recorded):
        _require_demanded(case)
        if not case["demand"]["effective_at"] <= received_on <= clock.business_day(recorded):
            raise ValueError("Der Eingang liegt zwischen der Forderung und heute.")
        journal.insert(db, "recourse_answers", {"case_id": case_id, "outcome": outcome, "content": content, "received_on": received_on}, actor, recorded)
    return _act(case_id, action, path)


def receive(case_id, kind, amount, reason, actor, path=None):
    """Eingang oder Verzicht, höchstens bis zum offenen Betrag."""
    if kind not in tuple(recourse.RECEIPTS):
        raise ValueError("Bitte Zahlung oder Verzicht wählen.")
    value, reason = positive_amount(amount), models.text(reason, "Ein Beleg oder Grund", models.MAX_ITEM, required=True)

    def action(db, case, recorded):
        _require_demanded(case)
        if value > Decimal(case["remaining"]):
            raise ValueError(f"Offen sind nur {case['remaining']} {CURRENCY}.")
        if kind == "waiver" and _claimed(db, case):
            raise ValueError("Diese Forderung wird gerichtlich geltend gemacht. Ein Verzicht folgt dort aus dem Ergebnis.")
        journal.receive(db, case_id, kind, str(value), CURRENCY, reason, actor, recorded)
    return _act(case_id, action, path)


# Ansichten

def _limitation(db, case, today):
    return recovery_statement.limitation(db, {"recourse_id": case["id"], "claim_item_id": None, "installment_id": None, "invoice_id": None, "due_date": case["occurred_on"]}, today)


def _summary(db, case, today):
    shown = ("id", "number", "claim_id", "claim_number", "policy_id", "state", "state_label", "remaining", "changed", "recorded_at")
    demand = case["demand"] or {}
    return {**{key: case[key] for key in shown}, "party_name": case["party"]["name"], "party_kind": case["party"]["kind_label"], "amount": demand.get("amount"), "due_on": demand.get("due_on"),
            "currency": CURRENCY, "limitation": _limitation(db, case, today), "claimed": _claimed(db, case)}


def _details(db, case_id):
    today, case = clock.today(), journal.find(db, case_id)
    facts, parties = _facts(db, repository.get(db, case["claim_id"]), today), journal.parties(db, case["claim_id"])
    share = recourse.default_share(parties, facts.only_titles)
    checks = journal.checks(db, case["claim_id"])
    return {**_summary(db, case, today), "occurred_on": case["occurred_on"], "party": case["party"], "decisions": case["decisions"], "answers": case["answers"], "receipts": case["receipts"],
            "paid": str(facts.paid), "proposal": {"share": share, "amount": str(recourse.share_of(facts.paid, share)), "customer_part": facts.customer_part, "contested": facts.contested},
            "reasons": checks[-1]["reasons"] if checks else [], "answer_outcomes": recourse.ANSWERS, "receipt_kinds": recourse.RECEIPTS}


def details(case_id, path=None):
    with closing(open_store(path)) as db:
        return _details(db, case_id)


def overview(path=None):
    """Laufende Fälle und die zuletzt angelegten abgeschlossenen."""
    with closing(open_store(path)) as db:
        today = clock.today()
        running, (recent, total) = journal.live(db), journal.recent(db, SHOWN)
        known = {case["id"] for case in running}
        return {"running": [_summary(db, case, today) for case in running], "finished": [_summary(db, case, today) for case in recent if case["id"] not in known], "total": total,
                "missing": journal.missing(db), "ruleset": RULES.version}


def problems(db, today):
    """Fälle für eine Person: Art, Schlüssel, Titel, Grund, Frist, Grundlage und Verweis."""
    for item in journal.missing(db):
        yield f"party-{item['claim_id']}", f"Schaden {item['number']}", "Ein anderer hat den Schaden verursacht. Bitte den Beteiligten erfassen.", None, False, f"#/claims/{item['claim_id']}"
    for case in journal.live(db):
        if _claimed(db, case):
            continue  # Vor Gericht führt die Forderungssache den Fall.
        demand, limitation = case["demand"], _limitation(db, case, today)
        reason = ("Eine sachkundige Person prüft, ob der Dritte haftet." if case["state"] == "open" else
                  "Seit der Forderung haben sich die Zahlungen geändert. Bitte den Betrag neu festlegen." if case["changed"] else
                  "Der Dritte bestreitet die Forderung." if case["state"] == "disputed" else
                  "Der Dritte hat nicht rechtzeitig gezahlt." if demand["due_on"] < today else None)
        if reason or limitation["warn"]:
            near = limitation["warn"]
            yield (str(case["id"]), f"{case['number']}: {case['party']['name']}", reason or "Der Anspruch verjährt bald.",
                   limitation["on"] if near else str(date.fromisoformat(clock.business_day(case["recorded_at"])) + timedelta(days=RULES.due_days)) if case["state"] == "open" else None,
                   near, f"#/recourse/{case['id']}")
