"""Verfahren außerhalb des Hauses: aufnehmen, Fristen führen, Ergebnisse umsetzen. Jeder Vorgang läuft in einer Transaktion."""
from contextlib import closing

from . import clock, dispute_decisions, dispute_remedies, dispute_store
from .store import encode, open_store
from ..auth import service as auth
from ..modules.billing.payments import positive_amount
from ..modules.claims import models
from ..modules.customers import identity
from ..modules.customers.privacy import erasure_journal, measures
from ..modules.disputes import journal, proceedings

RULES = proceedings.RULES
NO_REMEDY = {"kind": "none"}  # Ausdrückliche Wahl, wenn keine ausführbare Abhilfe zum Ergebnis passt
ACTOR = "Regel"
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


def _responsible_staff():
    return auth.staff_names("legal")


def _assign_by_rule(db, proceeding_id, recorded):
    """Person mit der Rolle ``legal`` und den wenigsten laufenden Verfahren. Ohne eine bleibt der Fall sichtbar offen."""
    staff = _responsible_staff()
    if proceedings.find(db, proceeding_id)["assignee"] in staff:
        return False
    chosen = proceedings.least_busy(db, staff)
    if chosen:
        proceedings.add(db, proceeding_id, "assignment", ACTOR, recorded, assignee=chosen)
    return bool(chosen)


def _act(proceeding_id, action, path, *, responsible=None, ended=False):
    """Führt ``action`` aus und liefert die Akte. ``responsible`` ist ein Benutzer, der zuständig sein muss."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        item, recorded = proceedings.find(db, proceeding_id), clock.utc_now()
        if item["state"] == "ended" and not ended:
            raise ValueError("Dieses Verfahren ist beendet.")
        if responsible is not None and (item["assignee"] != responsible or responsible not in _responsible_staff()):
            raise ValueError("Das kann nur die zuständige Person mit der Rolle „legal“.")
        action(db, item, recorded, clock.business_day(recorded))
        proceedings.update_reserve(db, proceeding_id, recorded)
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


def _start(db, dispute, kind, body, reference, subject, received_on, opened_by, actor, recorded, previous=None):
    if any(item["state"] != "ended" and (item["kind"], item["body"], item["reference"]) == (kind, body, reference)
           for item in proceedings.of_dispute(db, dispute["id"])):
        raise ValueError("Dieses Verfahren ist bereits gespeichert.")
    proceeding_id = proceedings.create(db, dispute["id"], kind, {"body": body, "reference": reference, "subject": subject, "received_on": received_on,
                                                                 "opened_by": opened_by}, actor, recorded, previous)
    _assign_by_rule(db, proceeding_id, recorded)
    proceedings.update_reserve(db, proceeding_id, recorded)


def open_proceeding(dispute_id, kind, body, subject, received_on, actor, reference=None, path=None):
    """Nimmt ein Verfahren zu einer Akte auf, auch nach dem Ende des Einspruchs. Das kann jedes interne Konto."""
    _choice(kind, proceedings.KINDS, "Die Art des Verfahrens")
    body, reference = _name(body, "Die Stelle"), _name(reference, "Das Aktenzeichen", False)
    subject = _content(subject, "Der Gegenstand des Verfahrens")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        dispute, recorded = journal.find(db, dispute_id), clock.utc_now()
        _require_stored(db, dispute)
        decided_on = dispute_decisions.describe(db, dispute["decision_kind"], dispute["decision_id"]).day
        received_on = _day(received_on, "Der Eingang", clock.business_day(recorded), decided_on)
        _start(db, dispute, kind, body, reference, subject, received_on, "customer", actor, recorded)
        return dispute_store.details(db, dispute_id, None)


def appeal_proceeding(proceeding_id, party, body, subject, received_on, actor, reference=None, path=None):
    """Rechtsmittel einer Seite: beendet diese Instanz und eröffnet die nächste."""
    _choice(party, proceedings.PARTIES, "Wer das Rechtsmittel einlegt")
    body, reference = _name(body, "Das Gericht"), _name(reference, "Das Aktenzeichen", False)
    subject = _content(subject, "Der Gegenstand des Rechtsmittels")

    def action(db, item, recorded, today):
        if not proceedings.can_appeal(item):
            raise ValueError("Ein Rechtsmittel ist nur gegen ein Urteil möglich, das noch nicht rechtskräftig ist.")
        day = _day(received_on, "Der Tag des Rechtsmittels", today, item["decided_on"])
        _end_allowed(db, item, today)
        proceedings.add(db, proceeding_id, "appeal", actor, recorded, ends=True, content=f"Rechtsmittel: {proceedings.PARTIES[party]}, {body}")
        _start(db, journal.find(db, item["dispute_id"]), item["kind"], body, reference, subject, day, party, actor, recorded, item)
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
        if assignee not in _responsible_staff():
            raise ValueError("Zuständig sein kann nur ein aktives internes Konto mit der Rolle „legal“.")
        if item["assignee"] == assignee:
            raise ValueError(f"{assignee} ist bereits zuständig.")
        proceedings.add(db, proceeding_id, "assignment", actor, recorded, assignee=assignee)
    return _act(proceeding_id, action, path)


def _end_allowed(db, item, today):
    pending = [entry["label"] for entry in proceedings.deadlines(db, item["id"], today) if entry["state"] in proceedings.PENDING]
    if pending:
        raise ValueError(f"Bitte zuerst diese Fristen erledigen oder aufheben: {', '.join(pending)}.")


def _letter(db, item, outcome, recorded, content=None, remedy=(), provisional=False):
    """Schreiben an den Kunden zur Umsetzung oder zum Ende. Es nennt, ob der Schutz endet."""
    dispute = journal.find(db, item["dispute_id"])
    dispute_store.letter(db, dispute, "proceeding", recorded, content=content, remedy=remedy, proceeding=dict(
        item, kind_label=proceedings.told_kind(item), outcome_label=proceedings.TOLD[outcome], provisional=provisional, protected=journal.is_protected(db, dispute["id"])))


def record_proceeding_result(proceeding_id, outcome, content, decided_on, actor, path=None):
    """Ergebnis der Stelle. Es ändert am Vertrag noch nichts. Bis zur Wirksamkeit lässt es sich durch ein neues ersetzen."""
    content = _content(content, "Der Inhalt des Ergebnisses")

    def action(db, item, recorded, today):
        if item["state"] not in ("running", "decided"):
            raise ValueError("Das Ergebnis ist bereits wirksam.")
        _choice(outcome, proceedings.RESULTS[item["kind"]], "Das Ergebnis")
        day, ends = _day(decided_on, "Der Tag des Ergebnisses", today, item["received_on"]), proceedings.ends_at_once(item["kind"], outcome)
        if ends:
            _end_allowed(db, item, today)
        proceedings.add(db, proceeding_id, "result", actor, recorded, ends=ends, outcome=outcome, content=content, occurred_on=day)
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
        ends = basis == "declined" or basis == "final" and (item["outcome"] == "rejected" or item["state"] == "provisional")
        if ends:
            _end_allowed(db, item, today)
        proceedings.add(db, proceeding_id, "effect", actor, recorded, ends=ends, basis=basis, content=content, occurred_on=day)
        if ends:
            _letter(db, item, item["outcome"], recorded)
    return _act(proceeding_id, action, path, responsible=actor)


def implement_proceeding(proceeding_id, content, actor, remedy=None, path=None):
    """Führt aus, was das Ergebnis verlangt, über dieselben Vorgänge wie eine Abhilfe. Scheitert das, wird nichts gespeichert."""
    content = _content(content, "Eine Erläuterung für den Kunden")

    def action(db, item, recorded, today):
        if item["state"] != "effective":
            raise ValueError("Umsetzen lässt sich nur ein wirksames Ergebnis.")
        dispute, provisional = journal.find(db, item["dispute_id"]), item["basis"] == "provisional"
        # Ohne Abhilfe nur, wenn keine möglich ist, die Stelle keine verlangt oder die Person das ausdrücklich wählt. Die Erläuterung nennt, was geschehen ist.
        needed = remedy is not None or item["outcome"] != "objection" and dispute_remedies.options(db, dispute, today)
        chosen = dispute_remedies.read(remedy, "partly_granted", dispute["decision_kind"]) if needed and remedy != NO_REMEDY else None
        done, lines = dispute_remedies.carry_out(db, dispute, "partly_granted", chosen, actor, recorded) if chosen else (None, [])
        if not provisional:
            _end_allowed(db, item, today)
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
    changed = _assign_by_rule(db, proceeding_id, recorded)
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
