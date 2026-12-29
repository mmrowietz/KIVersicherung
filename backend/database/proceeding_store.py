"""Verfahren außerhalb des Hauses: aufnehmen, Fristen führen, Ergebnisse umsetzen. Jeder Vorgang läuft in einer Transaktion."""
from contextlib import closing

from . import claim_store, clock, defence_store, dispute_decisions, dispute_remedies, dispute_store, proceeding_opening, recovery_result, recovery_view
from .store import encode, open_store
from ..modules.billing.payments import positive_amount
from ..modules.claims import models, payments, repository as claims
from ..modules.customers import identity
from ..modules.customers.privacy import erasure_journal, measures
from ..modules.disputes import journal, proceedings
from ..modules.followups import journal as rule_journal
from ..modules.followups.rules import JUDGMENTS as JUDGMENT_RULESET
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import JUDGMENT_PAYMENTS as JUDGMENTS

RULES = proceedings.RULES
NO_REMEDY = {"kind": "none"}  # Ausdrückliche Wahl, wenn keine ausführbare Abhilfe zum Ergebnis passt
ACTOR = proceeding_opening.ACTOR
MAX_NAME = 200


def _name(value, label, required=True):
    return models.text(value, label, MAX_NAME, required=required)


def _content(value, label):
    return models.text(value, label, journal.MAX_CONTENT, required=True)


def _choice(value, allowed, label):
    if not isinstance(value, str) or value not in allowed:
        raise ValueError(f"{label} fehlt oder ist ungültig.")
    return value


def _day(value, label, today=None, earliest=None):
    value = clock.effective_date(value)
    if today and value > today:
        raise ValueError(f"{label} darf nicht in der Zukunft liegen.")
    if earliest and value < earliest:
        raise ValueError(f"{label} kann nicht vor dem {earliest} liegen.")
    return value


def _act(proceeding_id, action, path, *, actor=ACTOR, responsible=None, ended=False):
    """Führt ``action`` aus und liefert die Akte des Einspruchs, Schadens oder der Forderungssache. ``responsible`` ist ein Benutzer, der zuständig sein muss."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        item, recorded = proceedings.find(db, proceeding_id), clock.utc_now()
        if item["state"] == "ended" and not ended:
            raise ValueError("Dieses Verfahren ist beendet.")
        if responsible is not None and (item["assignee"] != responsible or responsible not in proceeding_opening.eligible(db, item)):
            raise ValueError("Das kann nur die zuständige Person mit der Rolle „legal“, die nicht für die Gegenseite tätig ist.")
        action(db, item, recorded, clock.business_day(recorded))
        proceedings.update_reserve(db, proceeding_id, recorded)
        if item["claim_id"]:
            defence_store.refresh_reserves(db, item, responsible or actor, recorded)
            return claim_store.claim_file(db, item["claim_id"])
        if item["recovery_id"]:
            return recovery_view.details(db, item["recovery_id"])
        return dispute_store.details(db, item["dispute_id"], None)


def _require_stored(db, dispute):
    if dispute["customer_id"]:
        members = identity.members(db, dispute["customer_id"])
        measures.require_not_erased(db, identity.canonical(db, dispute["customer_id"]))
        gone = dispute["policy_id"] and erasure_journal.contract_erased(db, dispute["policy_id"], members)
    else:
        gone = erasure_journal.application_erased(db, dispute["application_id"])
    if gone:
        raise ValueError("Die Angaben zu diesem Fall sind gelöscht.")


def open_proceeding(dispute_id, kind, body, subject, received_on, actor, reference=None, path=None):
    """Nimmt ein Verfahren zu einer Akte auf, auch nach dem Ende des Einspruchs. Das kann jedes interne Konto."""
    _choice(kind, proceedings.DISPUTED, "Die Art des Verfahrens")
    body, reference = _name(body, "Die Stelle"), _name(reference, "Das Aktenzeichen", False)
    subject = _content(subject, "Der Gegenstand des Verfahrens")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        dispute, recorded = journal.find(db, dispute_id), clock.utc_now()
        _require_stored(db, dispute)
        decided_on = dispute_decisions.describe(db, dispute["decision_kind"], dispute["decision_id"]).day
        received_on = _day(received_on, "Der Eingang", clock.business_day(recorded), decided_on)
        proceeding_opening.start(db, {"dispute_id": dispute_id}, kind, {"body": body, "reference": reference, "subject": subject, "received_on": received_on,
                                                                        "opened_by": "customer"}, actor, recorded)
        return dispute_store.details(db, dispute_id, None)


def appeal_proceeding(proceeding_id, party, body, subject, received_on, actor, reference=None, path=None):
    """Rechtsmittel einer Seite: beendet diese Instanz und eröffnet die nächste."""
    body, reference = _name(body, "Das Gericht"), _name(reference, "Das Aktenzeichen", False)
    subject = _content(subject, "Der Gegenstand des Rechtsmittels")

    def action(db, item, recorded, today):
        if not proceedings.can_appeal(item):
            raise ValueError("Ein Rechtsmittel ist nur gegen ein Urteil möglich, das noch nicht rechtskräftig ist.")
        sides = proceedings.parties(item["kind"])
        _choice(party, sides, "Wer das Rechtsmittel einlegt")
        day = _day(received_on, "Der Tag des Rechtsmittels", today, item["decided_on"])
        proceedings.require_ready_to_end(db, item["id"], today)
        proceedings.add(db, proceeding_id, "appeal", actor, recorded, ends=True, content=f"Rechtsmittel: {sides[party]}, {body}")
        owner = {key: item[key] for key in (("claim_id", "claimant", "claimed_amount") if item["claim_id"] else ("recovery_id", "claimed_amount", "venue", "residence")
                                            if item["recovery_id"] else ("dispute_id",))}
        kind = "recovery" if item["recovery_id"] else item["kind"]  # Aus einem Mahnbescheid wird eine Klage.
        proceeding_opening.start(db, owner, kind, {"body": body, "reference": reference, "subject": subject, "received_on": day, "opened_by": party},
                                 actor, recorded, item, proceedings.item_ids(db, proceeding_id), proceedings.filed_amounts(db, proceeding_id))
    return _act(proceeding_id, action, path, responsible=actor)


def note_proceeding(proceeding_id, topic, content, occurred_on, actor, path=None):
    """Schriftsatz, Mandat, Termin, Beweis, neues Aktenzeichen oder Sonstiges. Nur Termine dürfen in der Zukunft liegen."""
    _choice(topic, proceedings.NOTES, "Die Art des Eintrags")
    content = _name(content, "Das Aktenzeichen") if topic == "reference" else _content(content, "Ein Text")

    def action(db, item, recorded, today):
        day = _day(occurred_on, "Der Tag", None if topic == "hearing" else today)
        proceedings.add(db, proceeding_id, "note", actor, recorded, topic=topic, content=content, occurred_on=day)
    return _act(proceeding_id, action, path)


def assign_proceeding(proceeding_id, assignee, actor, path=None):
    def action(db, item, recorded, today):
        if assignee not in proceeding_opening.eligible(db, item):
            raise ValueError("Zuständig sein kann nur ein aktives internes Konto mit der Rolle „legal“, das nicht für die Gegenseite tätig ist.")
        if item["assignee"] == assignee:
            raise ValueError(f"{assignee} ist bereits zuständig.")
        proceedings.add(db, proceeding_id, "assignment", actor, recorded, assignee=assignee)
    return _act(proceeding_id, action, path)


def _letter(db, item, outcome, recorded, content=None, remedy=(), provisional=False):
    """Schreiben an den Kunden zur Umsetzung oder zum Ende. Es nennt, ob der Schutz endet."""
    if item["claim_id"]:
        defence_store.letter(db, item, outcome, recorded, content, remedy, provisional)
        return
    if item["recovery_id"]:
        recovery_result.letter(db, item, outcome, recorded, content, remedy)
        return
    dispute = journal.find(db, item["dispute_id"])
    dispute_store.letter(db, dispute, "proceeding", recorded, content=content, remedy=remedy, proceeding=dict(
        item, kind_label=proceedings.told_kind(item), outcome_label=proceedings.told(item["kind"], outcome), provisional=provisional, protected=journal.is_protected(db, dispute["id"])))


def _awarded(item, outcome, amount):
    """Bei einer Abwehr der Betrag, den die Teilschäden nach dem Ergebnis insgesamt kosten, mit Zinsen und schon Gezahltem, ohne Verfahrenskosten.

    In einem eigenen Verfahren der Teil der eingereichten Forderung, der dem Versicherer zusteht, ohne Zinsen und Kosten.
    """
    if item["recovery_id"]:
        return recovery_result.awarded(item, outcome, amount)
    paying = item["kind"] == "defence" and outcome in proceedings.PAYING
    if amount in (None, ""):
        if paying and outcome != "settled":
            raise ValueError("Zu diesem Ergebnis gehört der festgestellte Betrag.")
        return None
    if not paying:
        raise ValueError("Zu diesem Ergebnis gehört kein Betrag.")
    return str(positive_amount(amount))


def record_proceeding_result(proceeding_id, outcome, content, decided_on, actor, amount=None, path=None):
    """Ergebnis der Stelle. Es ändert noch nichts. Bis zur Wirksamkeit lässt es sich durch ein neues ersetzen."""
    content = _content(content, "Der Inhalt des Ergebnisses")

    def action(db, item, recorded, today):
        if item["state"] not in ("running", "decided"):
            raise ValueError("Das Ergebnis ist bereits wirksam.")
        _choice(outcome, proceedings.RESULTS[item["kind"]], "Das Ergebnis")
        day, ends = _day(decided_on, "Der Tag des Ergebnisses", today, item["received_on"]), proceedings.ends_at_once(item["kind"], outcome)
        if ends:
            proceedings.require_ready_to_end(db, item["id"], today)
        if outcome == "satisfied":
            recovery_result.require_settled(db, item, today)
        proceedings.add(db, proceeding_id, "result", actor, recorded, ends=ends, outcome=outcome, content=content, occurred_on=day,
                        amount=_awarded(item, outcome, amount))
        if ends:
            _letter(db, item, outcome, recorded)
    return _act(proceeding_id, action, path, responsible=actor)


def record_proceeding_effect(proceeding_id, basis, content, occurred_on, actor, path=None):
    """Hält mit Nachweis fest, dass ein Ergebnis angenommen, bindend, vorläufig vollstreckbar oder rechtskräftig ist."""
    content = _content(content, "Der Nachweis")

    def action(db, item, recorded, today):
        _choice(basis, proceedings.BASES, "Der Grund der Wirksamkeit")
        if not proceedings.may_take_effect(item, basis):
            raise ValueError("Dieser Eintrag passt nicht zum Stand des Verfahrens.")
        day = _day(occurred_on, "Der Tag der Wirksamkeit", today, item["decided_on"])
        ends = proceedings.ends_with(item, basis)
        if ends:
            proceedings.require_ready_to_end(db, item["id"], today)
        proceedings.add(db, proceeding_id, "effect", actor, recorded, ends=ends, basis=basis, content=content, occurred_on=day)
        if ends:
            _letter(db, item, item["outcome"], recorded)
        elif basis == "final":
            _rule_judgment(db, proceeding_id, actor, recorded, today)
    return _act(proceeding_id, action, path, responsible=actor)


def _rule_judgment(db, proceeding_id, actor, recorded, today):
    """Setzt ein rechtskräftiges Urteil mit festem Betrag zu genau einem Teilschaden um und schlägt die Zahlung vor (B21).

    Gelingt das nicht, bleibt das Urteil bei der zuständigen Person. ``actor`` hat die Rechtskraft festgehalten, die Zahlung gibt eine andere Person frei.
    """
    item, linked = proceedings.find(db, proceeding_id), proceedings.item_ids(db, proceeding_id)
    if not (item["claim_id"] and item["state"] == "effective" and item["outcome"] in ("upheld", "partly_upheld")
            and item["amount"] is not None and len(linked) == 1 and oversight.may_run(db, JUDGMENTS, JUDGMENT_RULESET)):
        return
    claim = claims.get(db, item["claim_id"])
    part = next(entry for entry in claim["items"] if entry["id"] == linked[0])
    name = item["claimant"] or part["claimant"]
    if part["outcome"] != "insured" or not name:
        return
    db.execute("SAVEPOINT judgment_rule")
    try:
        proceedings.require_ready_to_end(db, proceeding_id, today)
        _implement_defence(db, item, {str(part["position"]): item["amount"]}, "Das Urteil ist rechtskräftig. Wir setzen es wie festgestellt um.",
                           actor, recorded)
        claim_store.propose_with_decision(db, claim["id"], part["position"], payments.recipient("claimant", name), actor, recorded)
        rule_journal.record(db, JUDGMENTS, JUDGMENT_RULESET, "proceeding", proceeding_id, "implemented",
                            f"Urteil über {item['amount']} umgesetzt und Zahlung vorgeschlagen.",
                            {"claim_id": claim["id"], "position": part["position"], "amount": item["amount"], "recorded_by": actor},
                            "§ 106 VVG", recorded, policy_id=claim["policy_id"])
    except ValueError:  # Etwa eine überschrittene Leistungsgrenze oder eine offene Frist: Die Person setzt um.
        db.execute("ROLLBACK TO judgment_rule")
    db.execute("RELEASE judgment_rule")


def _implement_defence(db, item, amounts, content, actor, recorded):
    """Das Ergebnis wird zur Schadenentscheidung. Erst danach folgt die Zahlung mit zweiter Person."""
    decided, provisional = defence_store.plan(db, item, amounts), item["basis"] == "provisional"
    proceedings.add(db, item["id"], "implementation", actor, recorded, ends=not provisional, content=content, remedy="claim_decision" if decided else None,
                    remedy_details=encode({str(entry.position): entry.amount for entry in decided}) if decided else None)
    changes = defence_store.carry_out(db, item, decided, actor, recorded)
    _letter(db, item, item["outcome"], recorded, content, changes, provisional)


def _implement_recovery(db, item, amounts, content, actor, recorded):
    """Was dem Versicherer nicht zusteht, wird erlassen. Danach wird es weder gemahnt noch erneut geltend gemacht."""
    done, lines = recovery_result.carry_out(db, item, amounts, actor, recorded)
    proceedings.add(db, item["id"], "implementation", actor, recorded, ends=True, content=content, remedy="waiver", remedy_details=encode(done))
    _letter(db, item, item["outcome"], recorded, content, lines)


def implement_proceeding(proceeding_id, content, actor, remedy=None, amounts=None, path=None):
    """Führt aus, was das Ergebnis verlangt, über dieselben Vorgänge wie eine Abhilfe. Scheitert das, wird nichts gespeichert."""
    content = _content(content, "Eine Erläuterung für den Kunden")

    def action(db, item, recorded, today):
        if item["state"] != "effective":
            raise ValueError("Umsetzen lässt sich nur ein wirksames Ergebnis.")
        if (amounts if item["dispute_id"] else remedy) is not None:
            raise ValueError("Beträge gehören zu einer Klage gegen den Kunden oder des Versicherers, Abhilfen zu einem Einspruch.")
        if item["basis"] != "provisional":
            proceedings.require_ready_to_end(db, item["id"], today)
        if item["recovery_id"]:
            _implement_recovery(db, item, amounts, content, actor, recorded)
            return
        if item["claim_id"]:
            _implement_defence(db, item, amounts, content, actor, recorded)
            return
        dispute, provisional = journal.find(db, item["dispute_id"]), item["basis"] == "provisional"
        # Ohne Abhilfe nur, wenn keine möglich ist, die Stelle keine verlangt oder die Person das ausdrücklich wählt. Die Erläuterung nennt, was geschehen ist.
        needed = remedy is not None or item["outcome"] != "objection" and dispute_remedies.options(db, dispute, today)
        chosen = dispute_remedies.read(remedy, "partly_granted", dispute["decision_kind"]) if needed and remedy != NO_REMEDY else None
        done, lines = dispute_remedies.carry_out(db, dispute, "partly_granted", chosen, actor, recorded) if chosen else (None, [])
        proceedings.add(db, proceeding_id, "implementation", actor, recorded, ends=not provisional, content=content,
                        remedy=chosen and chosen["kind"], remedy_details=chosen and encode(done))
        _letter(db, item, item["outcome"], recorded, content, lines, provisional)
    return _act(proceeding_id, action, path, responsible=actor)


def record_proceeding_cost(proceeding_id, kind, amount, incurred_on, description, actor, path=None):
    """Kosten sind auch nach dem Ende möglich, weil Abrechnungen später kommen. Gebucht oder gezahlt wird hier nichts."""
    _choice(kind, proceedings.COSTS, "Die Kostenart")
    amount, description = str(positive_amount(amount)), _content(description, "Ein Beleg")

    def action(db, item, recorded, today):
        day = _day(incurred_on, "Der Tag", today)
        if any((cost["kind"], cost["amount"], cost["incurred_on"], cost["description"]) == (kind, amount, day, description)
               for cost in proceedings.costs(db, proceeding_id)):
            raise ValueError("Diese Kosten sind bereits gespeichert.")
        proceedings.add_cost(db, proceeding_id, kind, amount, day, description, actor, recorded)
    return _act(proceeding_id, action, path, ended=True)


def enter_deadline(proceeding_id, label, due_on, source, actor, path=None):
    """Trägt eine Frist aus einem Schreiben ein. Sie wird nicht berechnet und braucht eine Bestätigung."""
    label, source = _name(label, "Die Bezeichnung der Frist"), _content(source, "Die Quelle der Frist")
    due_on = clock.effective_date(due_on)

    def action(db, item, recorded, today):
        if any((entry["label"], entry["due_on"]) == (label, due_on) and entry["state"] in proceedings.PENDING
               for entry in proceedings.deadlines(db, proceeding_id, today)):
            raise ValueError("Diese Frist ist bereits gespeichert.")
        proceedings.add_deadline(db, proceeding_id, label, due_on, source, actor, recorded)
    return _act(proceeding_id, action, path)


def _change_deadline(deadline_id, states, change, path):
    with closing(open_store(path)) as db:
        proceeding_id = proceedings.find_deadline(db, deadline_id, clock.today())["proceeding_id"]

    def action(db, item, recorded, today):
        deadline = proceedings.find_deadline(db, deadline_id, today)
        if deadline["state"] not in states:
            raise ValueError(f"Das ist nicht möglich, die Frist ist: {deadline['state_label'].lower()}.")
        change(db, deadline, recorded, today)
    return _act(proceeding_id, action, path)


def confirm_deadline(deadline_id, due_on, actor, path=None):
    """Eine zweite Person gibt das Datum selbst ein. Weicht es ab, bleibt die Frist unbestätigt."""
    due_on = clock.effective_date(due_on)

    def change(db, deadline, recorded, today):
        if deadline["recorded_by"] == actor:
            raise ValueError("Die Frist muss eine zweite Person bestätigen.")
        if deadline["due_on"] != due_on:
            raise ValueError("Das Datum stimmt nicht mit dem ersten Eintrag überein. Bitte prüfen Sie das Schreiben gemeinsam, heben Sie eine falsche Frist auf und tragen Sie sie neu ein.")
        proceedings.add_deadline_entry(db, deadline_id, "confirmation", actor, recorded)
    return _change_deadline(deadline_id, ("unconfirmed",), change, path)


def complete_deadline(deadline_id, content, completed_on, actor, path=None):
    content = _content(content, "Der Nachweis")

    def change(db, deadline, recorded, today):
        proceedings.add_deadline_entry(db, deadline_id, "completion", actor, recorded, content=content,
                                       occurred_on=_day(completed_on, "Der Tag der Erledigung", today))
    return _change_deadline(deadline_id, ("confirmed", "missed"), change, path)


def cancel_deadline(deadline_id, content, actor, path=None):
    """Hebt eine falsche oder überholte Frist mit Grund auf. Eine versäumte bleibt bestehen, bis ihre Folgen geklärt sind."""
    content = _content(content, "Ein Grund")
    return _change_deadline(deadline_id, ("unconfirmed", "confirmed"), lambda db, deadline, recorded, today:
                            proceedings.add_deadline_entry(db, deadline_id, "cancellation", actor, recorded, content=content), path)


def supervise(today=None, path=None):
    """Tageslauf: Zuständigkeit sichern, an Fristen erinnern und versäumte festhalten."""
    changed = failed = 0
    with closing(open_store(path)) as db:
        found = [item["id"] for item in proceedings.running(db)]
        for proceeding_id in found:
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    changed += _supervise_one(db, proceeding_id, today or clock.today())
            except Exception as error:  # Ein fehlerhafter Fall darf die übrigen Fristen nicht verdecken.
                failed += 1
                print(f"Verfahren {proceeding_id}: {type(error).__name__}, wird wiederholt.")
    return len(found), changed, failed


def _supervise_one(db, proceeding_id, today):
    if proceedings.find(db, proceeding_id)["state"] == "ended":
        return False
    recorded = clock.utc_now()
    changed = proceeding_opening.assign_by_rule(db, proceeding_id, recorded)
    for deadline in proceedings.deadlines(db, proceeding_id, today):
        if deadline["state"] not in ("unconfirmed", "confirmed"):
            continue
        step = RULES.reminder(deadline["due_on"], today)
        if deadline["overdue"]:
            proceedings.add_deadline_entry(db, deadline["id"], "missed", ACTOR, recorded)
        elif step is not None and step not in {entry["days"] for entry in deadline["entries"]}:
            proceedings.add_deadline_entry(db, deadline["id"], "reminder", ACTOR, recorded, days=step)
        else:
            continue
        changed = True
    return changed
