"""Bestätigung der Forderung durch den Kunden und die Regel für kleine Schäden, siehe docs/schaden/kleine-schaeden.md.

Ohne Freigabe rechnet die Regel nur mit. Mit Freigabe entstehen Prüfung, Entscheidung, Zahlung und Schreiben in einer Transaktion.
"""
from contextlib import closing

from . import clock, sanctions_store
from .claim_store import apply_event, claim_details, claim_file, decide, propose_with_decision, require_contract, require_current_cover, write_claim
from .store import open_store
from ..modules.claims import demands, models, payments, repository, small_claim_journal, small_claims
from ..modules.claims.small_claims import ACTOR, RULES
from ..modules.customers import identity
from ..modules.customers.privacy import measures
from ..modules.documents import attachments
from ..modules.followups import journal as rule_journal
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import SMALL_CLAIMS as PROCESS

PROVISIONS = "§ 37 Abs. 1 Nr. 1 BDSG; §§ 14, 100 VVG; Entscheidungen E37 und E38"


def _files(db, claim_id):
    """Zustand der Dateien, die der Kunde zu diesem Schaden hochgeladen hat."""
    return {item["id"]: item["state"] for item in attachments.listed(db, "claim_id", claim_id) if item["sender"] == "customer"}


def confirm_demand(claim_id, values, actor, *, customer_id, path=None):
    """Der Kunde bestätigt Hergang, Verantwortung und Forderung. Danach prüft die Regel den Schaden."""
    demand = demands.Demand.read(values)

    def action(db, claim, members, recorded):
        if not small_claims.offered(claim):
            raise ValueError("Zu diesem Schaden ist gerade keine Bestätigung nötig. Ergänzen Sie Ihre Angaben bitte als Text.")
        demands.check(demand, claim, _files(db, claim_id))
        apply_event(db, "claim_demand", claim, recorded, {"claim": claim, "demand": demand, "actor": actor}, "customer")
    write_claim(claim_id, action, customer_id, path)
    try:
        examine(claim_id, path)
    except Exception as error:  # Die Bestätigung ist gespeichert, der Tageslauf wiederholt die Prüfung.
        print(f"Kleine Schäden {claim_id}: {type(error).__name__}, wird wiederholt.")
    return claim_details(claim_id, customer_id=customer_id, path=path)


def _case(db, claim, acting, recorded):
    """Trägt alle Tatsachen zusammen und hält neue Auffälligkeiten fest."""
    known, members = demands.of_claim(db, claim["id"]), identity.members(db, claim["customer_id"])
    demand = known[-1]
    small_claim_journal.record_hints(db, claim["id"], small_claim_journal.find_hints(db, claim, demand, members), recorded)
    found = tuple(dict.fromkeys(hint["kind"] for hint in small_claim_journal.hints(db, claim["id"])))
    return small_claims.Case(claim, demand, tuple(known[:-1]), _files(db, claim["id"]), found, small_claim_journal.granted_on(db, clock.business_day(recorded)),
                             small_claim_journal.changed_since(db, claim["id"], demand["recorded_at"]), small_claim_journal.in_contact(db, claim["id"]), acting)


def _record(db, case, result, recorded):
    return small_claim_journal.record_check(db, case.claim["id"], case.demand, small_claims.DECISION if case.acting else small_claims.COMPARISON,
                                            result, case.granted_today, recorded)


def _prepare(claim_id, path):
    """Prüft den Schaden. Nur eine Zusage in Stufe 2 bleibt ungespeichert, sie entsteht mit der Zahlung."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded, claim = clock.utc_now(), claim_file(db, claim_id)
        try:
            measures.require_open(db, claim["customer_id"])
            require_contract(db, claim["policy_id"], identity.members(db, claim["customer_id"]))
        except ValueError:
            return None  # Eingeschränkt, gelöscht oder Todesfall: Die Regel rührt den Schaden nicht an.
        if not demands.of_claim(db, claim_id):
            return None
        case = _case(db, claim, oversight.may_run(db, PROCESS, RULES.version), recorded)
        result = small_claims.assess(case)
        if not (case.acting and result.granted):
            _record(db, case, result, recorded)
        return case, result


def _settle(db, claim, members, recorded):
    """Volle Zusage mit Zahlung in der Transaktion des Aufrufers. Alles wird mit dem Stand von jetzt noch einmal geprüft."""
    measures.require_open(db, claim["customer_id"])
    claim = claim_file(db, claim["id"])
    case = _case(db, claim, oversight.may_run(db, PROCESS, RULES.version), recorded)
    result = small_claims.assess(case)
    number = _record(db, case, result, recorded)
    if not (case.acting and result.granted):
        return False
    target = {key: case.demand[key] for key in ("recipient", "recipient_name")}
    apply_event(db, "claim_review", claim, recorded, {"actor": ACTOR})
    decide(db, repository.get(db, claim["id"]), small_claims.decisions_of(claim, case.demand), ACTOR, recorded, automatic=True)
    for item in claim["items"]:
        propose_with_decision(db, claim["id"], item["position"], target, ACTOR, recorded)
        current = repository.get(db, claim["id"])
        part = payments.item_at(current, item["position"])
        payment = next(entry for entry in part["payments"] if entry["state"] == "pending")
        require_current_cover(db, current, part)
        # Statt einer zweiten Person gelten die festen Grenzen der Regel (E37). Die Datenbank prüft sie unabhängig, siehe v056.
        apply_event(db, "claim_payment_approval", current, recorded, {"claim": current, "item": part, "payment": payment, "actor": ACTOR})
    rule_journal.record(db, PROCESS, RULES.version, "claim", claim["id"], "granted", f"Schaden {claim['number']}: {result.total} EUR voll zugesagt und gezahlt.",
                        {"check": number, "demand": case.demand["id"], "amount": str(result.total), "granted_today": str(case.granted_today),
                         "attachments": [entry["attachment_id"] for entry in case.demand["items"]]}, PROVISIONS, recorded, policy_id=claim["policy_id"], actor=ACTOR)
    return True


def examine(claim_id, path=None):
    """Prüft einen bestätigten Schaden nach Regel. Liefert, ob sie ihn zugesagt und gezahlt hat."""
    prepared = _prepare(claim_id, path)
    if prepared is None or not (prepared[0].acting and prepared[1].granted):
        return False
    done = []
    try:
        sanctions_store.guarded(path, lambda: write_claim(claim_id, lambda *context: done.append(_settle(*context)), path=path))
    except sanctions_store.Held:
        case, result = prepared
        with closing(open_store(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            _record(db, case, small_claims.held(result), clock.utc_now())
        return False
    return done[-1]


def _scan(claim_id, path):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        claim = repository.get(db, claim_id)
        members = identity.members(db, claim["customer_id"])
        try:
            measures.require_open(db, claim["customer_id"])
            require_contract(db, claim["policy_id"], members)
        except ValueError:
            return False  # Eingeschränkt, gelöscht oder Todesfall: Die Regel vergleicht nichts.
        known, before = demands.of_claim(db, claim_id), len(small_claim_journal.hints(db, claim_id))
        small_claim_journal.record_hints(db, claim_id, small_claim_journal.find_hints(db, claim, known[-1] if known else None, members), clock.utc_now())
        return len(small_claim_journal.hints(db, claim_id)) > before


def scan_hints(path=None):
    """Tageslauf: sucht die festen Tatsachen in allen Schäden mit offener Entscheidung, auch ohne bestätigte Forderung."""
    with closing(open_store(path)) as db:
        found = small_claim_journal.undecided(db)
    changed = failed = 0
    for claim_id in found:
        try:
            changed += _scan(claim_id, path)
        except Exception as error:  # Ein fehlerhafter Fall hält die übrigen nicht auf.
            failed += 1
            print(f"Auffälligkeiten {claim_id}: {type(error).__name__}, wird wiederholt.")
    return len(found), changed, failed


def supervise(path=None):
    """Tageslauf: prüft bestätigte Schäden erneut, über die noch niemand entscheidet. Liefert geprüfte, zugesagte und gescheiterte."""
    with closing(open_store(path)) as db:
        found = small_claim_journal.due(db)
    granted = failed = 0
    for claim_id in found:
        try:
            granted += examine(claim_id, path)
        except Exception as error:  # Ein fehlerhafter Fall bleibt bei der Person und hält die übrigen nicht auf.
            failed += 1
            print(f"Kleine Schäden {claim_id}: {type(error).__name__}, wird wiederholt.")
    return len(found), granted, failed


def forget_hints(path=None):
    """Löscht Auffälligkeiten nach Ablauf ihrer Frist."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return 0, small_claim_journal.forget_hints(db, clock.today()), 0


def review_claim_hint(claim_id, hint_id, outcome, reason, actor, hearing=None, path=None):
    """Die prüfende Person hält fest, ob eine Auffälligkeit zutrifft. Daraus folgt nichts von selbst.

    ``hearing`` fasst zusammen, was der Kunde dazu gesagt hat. Ohne Anhörung trifft ein Hinweis nie zu.
    """
    if not isinstance(outcome, str) or outcome not in small_claims.HINT_OUTCOMES:
        raise ValueError("Bitte „Trifft zu“ oder „Harmlos“ wählen.")
    reason = models.text(reason, "Eine Begründung", models.MAX_SHORT, required=True)
    hearing = models.text(hearing, "Die Anhörung des Kunden", models.MAX_ITEM)
    if outcome == "confirmed" and hearing is None:
        raise ValueError("Bitte den Kunden zuerst anhören und festhalten, was er dazu gesagt hat. Ohne Anhörung trifft ein Hinweis nicht zu.")

    def action(db, claim, members, recorded):
        if claim["reviewer"] != actor:
            raise ValueError("Bitte den Schaden zuerst selbst in Prüfung nehmen.")
        hint = next((hint for hint in small_claim_journal.hints(db, claim_id) if str(hint["id"]) == str(hint_id)), None)
        if hint is None:
            raise ValueError("Diesen Hinweis gibt es nicht oder nicht mehr.")
        if hint["outcome"]:
            raise ValueError("Dieser Hinweis ist bereits geprüft.")
        small_claim_journal.review_hint(db, hint, outcome, reason, hearing, actor, recorded)
    return write_claim(claim_id, action, path=path)


def hint_quality(path=None):
    """Wie oft jede Tatsache falsch lag, für alle Konten der internen Steuerung."""
    with closing(open_store(path)) as db:
        return {"facts": small_claim_journal.quality(db), "rules": {"count": RULES.alarm_count, "share": RULES.alarm_share}}


def switch_hint(kind, active, reason, actor, path=None):
    """Die Geschäftsleitung schaltet eine Tatsache ab, wieder ein oder lässt sie bewusst an. Die Regel lockert sich nie selbst (§ 23 VAG)."""
    if not isinstance(kind, str) or kind not in small_claims.HINTS or type(active) is not bool:
        raise ValueError("Bitte eine Tatsache und den neuen Zustand wählen.")
    reason = models.text(reason, "Eine Begründung", models.MAX_ITEM, required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        found = next(entry for entry in small_claim_journal.quality(db) if entry["kind"] == kind)
        if found["active"] == active and not found["alarm"]:
            raise ValueError("An dieser Tatsache ändert sich nichts.")
        small_claim_journal.switch(db, kind, active, reason, actor, clock.utc_now())
    return hint_quality(path)
