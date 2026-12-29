"""Einsprüche gegen Entscheidungen des Versicherers. Akte, Bestätigung und Schutzwirkung entstehen gemeinsam oder gar nicht."""
from contextlib import closing

from . import clock, dispute_decisions, dispute_evidence, dispute_remedies, proceeding_opening, settlement
from .store import open_store
from ..auth import service as auth
from ..modules.claims import models
from ..modules.customers import identity
from ..modules.customers.privacy import erasure_journal, measures
from ..modules.disputes import assessments, checkpoints, journal, proceedings
from ..modules.documents import application_letters as letters
from ..modules.documents import service as documents
from ..modules.policies import holders, renewals

RULES = journal.RULES
SHOWN_DISPUTES = 100
ACTOR = "Regel"
_SUMMARY = ("id", "number", "kind_label", "state", "state_label", "received_on", "due_on", "recorded_at", "last_at")
_INTERNAL = ("decision_kind", "customer_id", "policy_id", "application_id", "claim_id", "assignee")


def _customer(db, customer_id):
    """Auch bei eingeschränkter Verarbeitung oder nach einem Todesfall: Rechtsansprüche bleiben möglich (Art. 18 Abs. 2 DSGVO)."""
    if not isinstance(customer_id, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
        raise ValueError("Kunde nicht gefunden.")
    owner = identity.canonical(db, customer_id)
    measures.require_not_erased(db, owner)
    return owner


def _name(db, item):
    person = (identity.version_at(db, identity.canonical(db, item["customer_id"])) if item["customer_id"]
              else identity.request_details(db, item["application_id"])["submitted"]) or {}
    return " ".join(person.get(name) or "" for name in ("first_name", "last_name")).strip()


def _urgent(db, item, today):
    """Bei einer bestrittenen Beendigung zählt, wie bald der Schutz endet."""
    if item["state"] not in journal.ACTIVE or item["decision_kind"] not in ("insurer_cancellation", "request_refusal"):
        return False
    return RULES.is_urgent(renewals.cover_end(db, item["policy_id"]), today)


def _choice(decision):
    return {"id": decision.key, "kind_label": journal.KINDS[decision.kind], "label": decision.label, "day": decision.day}


def _summary(db, item, internal, alerts=None):
    decision = dispute_decisions.describe(db, item["decision_kind"], item["decision_id"])
    result = dict({key: item[key] for key in _SUMMARY}, decision={"label": decision.label, "day": decision.day}, in_proceeding=bool(item["in_proceeding"]))
    if internal:
        today = clock.today()
        if alerts is None:
            alerts = proceedings.alerts(db, proceedings.of_dispute(db, item["id"]), today) if item["in_proceeding"] else {}
        result |= {key: item[key] for key in _INTERNAL}
        result |= {"customer_name": _name(db, item), "urgent": _urgent(db, item, today), "overdue": bool(item["due_on"] and item["due_on"] < today),
                   "deadline_alerts": alerts.get(item["id"], [])}
    return result


def _own(db, dispute_id, customer_id):
    item = journal.find(db, dispute_id)
    if customer_id is not None and not (item["customer_id"] and holders.same(db, item["customer_id"], customer_id)):
        raise journal.UnknownDispute("Einspruch nicht gefunden.")
    return item


def _review(db, item):
    """Bewertungen, Entscheidung und mögliche Abhilfen. Nur für Mitarbeitende."""
    decision, today = assessments.decision_of(db, item["id"]), clock.today()
    result = {"staff": sorted(eligible(db, item)), "assessments": assessments.of_dispute(db, item["id"]),
              "decision_taken": decision and {
                  "outcome": decision["outcome"], "outcome_label": decision["outcome_label"], "remedy": decision["remedy"],
                  "remedy_label": dispute_remedies.TITLES.get(decision["remedy"]), "assessment_id": decision["assessment_id"],
                  "agreed_on": decision["agreed_on"], "agreed_channel": decision["agreed_channel"], "recorded_by": decision["recorded_by"]}}
    if item["state"] in journal.ACTIVE:
        day = dispute_decisions.describe(db, item["decision_kind"], item["decision_id"]).day or item["received_on"]
        result |= {"checklist": dispute_evidence.checklist(db, item, day, today), "remedies": dispute_remedies.options(db, item, today),
                   "results": checkpoints.RESULTS, "outcomes": journal.OUTCOMES, "prospects": assessments.PROSPECTS}
    return result


def _proceedings(db, item, internal):
    """Verfahren außerhalb des Hauses. Der Kunde sieht nur, was er ohnehin weiß."""
    found, today = proceedings.of_dispute(db, item["id"]), clock.today()
    if not internal:
        return {"proceedings": [proceedings.for_customer(entry) for entry in found]}
    shown = [proceedings.for_staff(db, entry, today) for entry in found]
    remedies = dispute_remedies.options(db, item, today) if any(entry["can_implement"] for entry in shown) else []
    return {"proceedings": shown, "proceeding_staff": proceeding_opening.eligible(db, {"dispute_id": item["id"], "claim_id": None}),
            "proceeding_remedies": remedies, "proceeding_labels": proceedings.labels(proceedings.DISPUTED)}


def details(db, dispute_id, customer_id):
    internal = customer_id is None
    item = _own(db, dispute_id, customer_id)
    shown = ("id", "kind", "content", "received_on", "due_on", "recorded_at") + (("sender", "channel", "assignee", "recorded_by") if internal else ())
    entries = journal.entries(db, dispute_id, None if internal else ["statement", "withdrawal", "question", "interim", "decision"])
    return dict(_summary(db, item, internal), entries=[{key: entry[key] for key in shown} for entry in entries],
                **_proceedings(db, item, internal), **(_review(db, item) if internal else {}))


def eligible(db, item):
    """Wer den Fall bearbeiten darf: nie, wer entschieden oder freigegeben hat oder den Kunden zum selben Schaden verteidigt."""
    names = auth.staff_names(*(("legal",) if item["decision_kind"] in dispute_decisions.LEGAL_KINDS else ()))
    excluded = dispute_decisions.deciders(db, item["decision_kind"], item["decision_id"]) | proceedings.defenders(db, item["claim_id"])
    return [name for name in names if name not in excluded]


def assign_by_rule(db, dispute_id, recorded, instead_of=None):
    """Bestimmt die unbeteiligte Person mit den wenigsten offenen Einsprüchen. Ohne passende Person bleibt der Fall sichtbar offen."""
    item = journal.find(db, dispute_id)
    staff = eligible(db, item)
    if item["state"] not in journal.ACTIVE or item["assignee"] in staff and instead_of is None:
        return None
    chosen = journal.least_busy(db, staff, instead_of)
    if chosen:
        journal.add(db, dispute_id, "assignment", "rule", ACTOR, recorded, assignee=chosen)
    return chosen


def letter(db, item, write, recorded, **contents):
    """Nach einer Todesfallmeldung geht das Schreiben an die gemeldete Kontaktperson und bleibt im Portal unsichtbar."""
    if item["customer_id"]:
        recipient, contact = settlement.reachable(db, item["customer_id"])
    else:
        recipient, contact = identity.request_details(db, item["application_id"])["submitted"], False
    decision = dispute_decisions.describe(db, item["decision_kind"], item["decision_id"])
    if item["application_id"]:
        letters.dispute(db, item, decision, recipient, recorded, write, **contents)
    else:
        documents.create_dispute_document(db, item, decision, recipient, recorded, write, internal=contact, **contents)


def _received(received_on, today, earliest=None):
    received_on = clock.effective_date(received_on) if received_on is not None else today
    if received_on > today:
        raise ValueError("Der Eingang darf nicht in der Zukunft liegen.")
    if earliest and received_on < earliest:
        raise ValueError(f"Der Eingang kann nicht vor dem {earliest} liegen.")
    return received_on


def _way(customer_id, channel):
    if customer_id is not None:
        return journal.PORTAL
    if channel not in journal.CHANNELS:
        raise ValueError("Bitte den Eingangsweg angeben.")
    return channel


def _choices(db, customer_id, application_id, today):
    if (customer_id is None) == (application_id is None):
        raise ValueError("Ein Einspruch gehört zu einem Kunden oder zu einem Antrag ohne Kunden.")
    if application_id is not None:
        return dispute_decisions.of_application(db, application_id) if isinstance(application_id, str) else []
    return dispute_decisions.of_customer(db, _customer(db, customer_id), today)


def file_dispute(decision, content, actor, *, customer_id=None, application_id=None, by_customer=False, channel=None, received_on=None, path=None):
    """Nimmt einen Einspruch auf. ``decision`` ist die Kennung aus ``disputable_decisions``."""
    content = models.text(content, "Eine Begründung oder Ihr Anliegen", journal.MAX_CONTENT, required=True)
    viewer = customer_id if by_customer else None
    channel = _way(viewer, channel)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        chosen = next((item for item in _choices(db, customer_id, application_id, today) if item.key == decision), None)
        if chosen is None:
            raise ValueError("Bitte wählen Sie aus, wogegen sich der Einspruch richtet.")
        running = journal.open_about(db, chosen.kind, chosen.id)
        if running:
            raise ValueError(f"Dazu ist {running['number']} bereits offen. Weitere Angaben ergänzen diesen Fall.")
        if by_customer:
            journal.require_quota(db, identity.members(db, customer_id), today)
        received_on = _received(received_on, today, chosen.day)
        dispute_id = journal.create(db, chosen, received_on, actor, recorded)
        journal.add(db, dispute_id, "statement", "customer", actor, recorded, content=content, channel=channel, received_on=received_on)
        assign_by_rule(db, dispute_id, recorded)
        letter(db, journal.find(db, dispute_id), "receipt", recorded)
        from . import dispute_rule_store  # Lädt dieses Modul für das Antwortschreiben
        db.execute("SAVEPOINT remedy_rule")
        try:
            dispute_rule_store.settle(db, dispute_id, recorded)
        except Exception as error:  # Die Regel darf die Annahme des Einspruchs nie verhindern.
            db.execute("ROLLBACK TO remedy_rule")
            print(f"Einspruch {dispute_id}: {type(error).__name__}, eine Person entscheidet.")
        db.execute("RELEASE remedy_rule")
        return details(db, dispute_id, viewer)


def write(dispute_id, action, customer_id, path):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        item = _own(db, dispute_id, customer_id)
        if item["state"] not in journal.ACTIVE:
            raise ValueError("Dieser Fall ist bereits beendet. Mit neuen Angaben ist ein weiterer Einspruch möglich.")
        recorded = clock.utc_now()
        action(db, item, recorded)
        return details(db, dispute_id, customer_id)


def supplement_dispute(dispute_id, content, actor, *, customer_id=None, channel=None, received_on=None, path=None):
    content = models.text(content, "Die Ergänzung", journal.MAX_CONTENT, required=True)
    channel = _way(customer_id, channel)

    def action(db, item, recorded):
        today = clock.business_day(recorded)
        if any(entry["content"] == content for entry in journal.entries(db, dispute_id, ["statement"])):
            raise ValueError("Diese Angaben sind bereits gespeichert.")
        if customer_id is not None:
            journal.require_quota(db, identity.members(db, customer_id), today)
        journal.add(db, dispute_id, "statement", "customer", actor, recorded, content=content, channel=channel,
                    received_on=_received(received_on, today, item["received_on"]))
    return write(dispute_id, action, customer_id, path)


def withdraw_dispute(dispute_id, actor, *, customer_id=None, channel=None, received_on=None, path=None):
    """Rücknahme durch den Kunden. Die Schutzwirkung endet, der Kunde erhält eine Bestätigung."""
    channel = _way(customer_id, channel)

    def action(db, item, recorded):
        journal.add(db, dispute_id, "withdrawal", "customer", actor, recorded, channel=channel,
                    received_on=_received(received_on, clock.business_day(recorded), item["received_on"]))
        letter(db, item, "withdrawal", recorded)
    return write(dispute_id, action, customer_id, path)


def assign_dispute(dispute_id, assignee, actor, path=None):
    def action(db, item, recorded):
        if assignee not in eligible(db, item):
            raise ValueError("Zuständig sein kann nur ein aktives internes Konto, das an der Entscheidung nicht beteiligt war."
                             + (" Bei Kündigungen ist zusätzlich die Rolle „legal“ nötig." if item["decision_kind"] in dispute_decisions.LEGAL_KINDS else ""))
        if item["assignee"] == assignee:
            raise ValueError(f"{assignee} ist bereits zuständig.")
        journal.add(db, dispute_id, "assignment", "insurer", actor, recorded, assignee=assignee)
    return write(dispute_id, action, None, path)


def dispute_details(dispute_id, *, customer_id=None, path=None):
    with closing(open_store(path)) as db:
        return details(db, dispute_id, customer_id)


def _selectable(db, choices):
    return [_choice(item) for item in choices if not dispute_decisions.is_open(db, item)]


def own_disputes(customer_id, path=None):
    with closing(open_store(path)) as db:
        return {"disputes": [_summary(db, item, False) for item in journal.of_customer(db, identity.members(db, customer_id))],
                "decisions": _selectable(db, dispute_decisions.of_customer(db, identity.canonical(db, customer_id), clock.today()))}


def list_disputes(path=None):
    """Offene Fälle: gerichtliche Fristen und überfällige zuerst, dann solche mit nahem Vertragsende, danach nach Frist.

    Beendete Einsprüche mit laufendem Verfahren stehen getrennt, die übrigen folgen nach ihrem Ende.
    """
    with closing(open_store(path)) as db:
        rest, total = journal.finished(db, SHOWN_DISPUTES)
        alerts = proceedings.alerts(db, proceedings.running(db), clock.today())
        waiting = [_summary(db, item, True, alerts) for item in journal.open_ones(db)]
        outside = [_summary(db, item, True, alerts) for item in journal.in_proceeding(db)]
        return {"open": sorted(waiting, key=lambda item: (not item["deadline_alerts"], not item["overdue"], not item["urgent"], item["due_on"], item["number"])),
                "in_proceeding": sorted(outside, key=lambda item: (item["deadline_alerts"][0]["due_on"] if item["deadline_alerts"] else "9999", item["number"])),
                "finished": [_summary(db, item, True, alerts) for item in rest], "total": total}


def disputable_decisions(customer_id=None, application_id=None, path=None):
    with closing(open_store(path)) as db:
        return {"decisions": _selectable(db, _choices(db, customer_id, application_id, clock.today())),
                "channels": [{"id": key, "label": label} for key, label in journal.CHANNELS.items()]}


def supervise(today=None, path=None):
    """Tageslauf: Zuständigkeit sichern und überfällige Fälle einmal melden und abgeben.

    Liefert die Zahl der geprüften und geänderten Fälle und der Fehler.
    """
    changed = failed = 0
    with closing(open_store(path)) as db:
        open_items = [item["id"] for item in journal.open_ones(db)]
        for dispute_id in open_items:
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    changed += _supervise_one(db, dispute_id, today or clock.today())
            except Exception as error:
                failed += 1
                print(f"Einspruch {dispute_id}: {type(error).__name__}, wird wiederholt.")
    return len(open_items), changed, failed


def _supervise_one(db, dispute_id, today):
    item, recorded = journal.find(db, dispute_id), clock.utc_now()
    if item["state"] not in journal.ACTIVE:
        return False
    if item["due_on"] < today and item["escalated_id"] is None:
        journal.add(db, dispute_id, "escalation", "rule", ACTOR, recorded)
        assign_by_rule(db, dispute_id, recorded, instead_of=item["assignee"] or "")
        return True
    return assign_by_rule(db, dispute_id, recorded) is not None
