"""Transaktionen zur Einordnung der Post durch eine KI und zu Antworten auf einfache Fragen. Während das Modell antwortet, ist keine offen."""
from contextlib import closing

from . import clock, conversation_store, payment_store, policy_store
from .store import open_store
from ..modules.readings import journal as reading_journal
from ..modules.claims import repository as claims
from ..modules.customers import conversations, identity, message_journal, triage
from ..modules.customers.privacy import measures
from ..modules.followups import journal as rule_journal
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import MESSAGE_ANSWERS

PROVISIONS = "Art. 50 KI-VO, § 6 VVG"
ERASED = "Die Texte wurden gelöscht."
DONE = "Das Anliegen ist schon bearbeitet."


def _waiting_messages(db, item):
    return [entry for entry in conversations.entries(db, item["id"], conversations.SHOWN)
            if entry["sender"] == "customer" and item["waiting_id"] and entry["id"] >= item["waiting_id"]]


def _reviewed(db, item):
    """Ob eine Person das wartende Anliegen schon eingeordnet hat."""
    return any(review["entry_id"] >= (item["waiting_id"] or 0) for review in message_journal.reviews(db, item["id"]))


def _input(db, item):
    """Eingabe für das Modell, letzter Eintrag und der Grund, aus dem kein Modell sie liest."""
    waiting = _waiting_messages(db, item)
    messages = [entry for entry in waiting if entry["kind"] == "message"]
    if item["state"] != "waiting" or _reviewed(db, item):
        return None, None, DONE
    if not messages:
        return None, None, "Es wartet keine Nachricht mit Text. Dateien liest die KI nicht."
    first = conversations.entries(db, item["id"], ("message",))[0]["id"]
    subject = item["subject"] if messages[0]["id"] == first else ""
    if triage.health_hint((item["subject"], *(entry["content"] for entry in messages))):
        return None, None, "Der Text kann Angaben zur Gesundheit enthalten. Diese liest keine KI."
    person = identity.version_at(db, identity.canonical(db, item["customer_id"])) or {}
    return triage.build(subject, messages, person), waiting[-1]["id"], ""


def start(conversation_id, invented, actor, model, path=None):
    """Merkt eine Einordnung vor."""
    if invented is not True:
        raise ValueError("Die KI liest nur erfundene Nachrichten. Bitte bestätigen, dass die Angaben erfunden sind.")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        item = conversations.find(db, conversation_id)
        measures.require_unrestricted(db, identity.canonical(db, item["customer_id"]))
        data, last, reason = _input(db, item)
        if reason:
            raise ValueError(reason)
        checksum = triage.checksum(data)
        reading_journal.require_new(reading_journal.runs(db, "conversation_id", conversation_id), checksum, triage.AI_RULESET, model, triage.MAX_RUNS)
        return reading_journal.add_run(db, triage.APPLICATION, {"conversation_id": conversation_id, "entry_id": last}, triage.AI_RULESET, data, checksum, actor, clock.utc_now())


def _problem(db, run):
    """Warum ein Lauf nicht mehr gelten darf, sonst leer. Eine neue Nachricht braucht einen neuen Lauf."""
    if reading_journal.content(run) is None:
        return ERASED
    item = conversations.find(db, run["conversation_id"])
    if measures.active(db, identity.canonical(db, item["customer_id"]), "restriction"):
        return "Die Verarbeitung der Daten ist eingeschränkt."
    if item["state"] != "waiting" or _reviewed(db, item):
        return DONE
    return "Der Kunde hat inzwischen mehr geschrieben." if _waiting_messages(db, item)[-1]["id"] != run["entry_id"] else ""


def next_run(path=None):
    """Ältester wartender Lauf. ``problem`` nennt, warum ihn kein Modell mehr lesen darf."""
    with closing(open_store(path)) as db:
        run = next(iter(reading_journal.waiting(db, triage.APPLICATION)), None)
        return run and {"id": run["id"], "input": reading_journal.content(run), "problem": _problem(db, run)}


def finish(run_id, outcome, model, milliseconds, detail="", found=None, path=None):
    """Speichert das Ergebnis, die Hinweise und eine Antwort auf einfache Fragen. Je Lauf genau einmal."""
    questions = [item["question"] for item in (found or {}).get("questions", ())]
    facts = _facts(run_id, questions, path) if questions else {}
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        run, recorded = reading_journal.find(db, run_id), clock.utc_now()
        if run["outcome"]:
            return False
        problem = _problem(db, run)
        if problem and outcome != "failed":  # Während der Antwort gelöscht oder bearbeitet: Das Ergebnis gilt nicht mehr.
            outcome, detail, found = "failed", problem, None
        reading_journal.add_result(db, run_id, outcome, model, milliseconds, detail, "system", recorded)
        if found:
            marked = {item["matter"] for item in message_journal.marks(db, run["conversation_id"], _first_waiting(db, run)) if item["origin"] == "rule"}
            message_journal.add_model_marks(db, run, found, {source["code"]: source for source in reading_journal.content(run)["sources"]}, recorded)
            if questions:
                _answer(db, run, found, questions, facts, marked, recorded)
        return True


def _first_waiting(db, run):
    return conversations.find(db, run["conversation_id"])["waiting_id"]


def _facts(run_id, questions, path):
    """Gespeicherte Angaben zu den Fragen. ``missing`` nennt, warum sich eine nicht eindeutig beantworten lässt."""
    with closing(open_store(path)) as db:
        item = conversations.find(db, reading_journal.find(db, run_id)["conversation_id"])
        customer_id = identity.canonical(db, item["customer_id"])
        reported = [claim for claim in claims.of_customer(db, identity.members(db, customer_id)) if item["claim_id"] in (None, claim["id"])]
    needs, facts = {triage.NEEDS.get(code) for code in questions}, {}
    if "contract" in needs:
        policies = [policy for policy in policy_store.list_policies(customer_id, path=path) if policy["status"] == "active" and item["policy_id"] in (None, policy["id"])]
        if len(policies) != 1:
            return {"missing": "Der Kunde hat nicht genau einen laufenden Vertrag, auf den die Frage passt."}
        policy = policies[0]
        facts |= {"policy_id": policy["id"], "premium": policy["quote"]["premium"], "begins_on": policy["effective_at"], "ends_on": policy["cancelled_to"] or policy["effective_until"]}
        account = payment_store.policy_account(policy["id"], path=path, customer_id=customer_id)
        facts |= {"open": account["balance"], "invoices": [{"number": entry["number"], "due_on": entry["due_date"], "open": entry["open"]}
                                                           for entry in account["invoices"] if float(entry["open"]) > 0]}
    if "claim" in needs:
        if len(reported) != 1:
            return {"missing": "Der Kunde hat nicht genau einen Schaden, auf den die Frage passt."}
        claim = reported[0]
        facts["claim"] = {"number": claim["number"], "occurred_on": claim["occurred_on"], "status": claims.STATUS[claim["status"]]}
    return facts


def _answer(db, run, found, questions, facts, marked, recorded):
    """Beantwortet nur bekannte einfache Fragen. Sonst bleibt höchstens ein Entwurf für die zuständige Person."""
    item = conversations.find(db, run["conversation_id"])
    before = any(entry["entry_id"] for entry in message_journal.answers(db, item["id"]))
    refusal = triage.refusal(found, marked, False, before, any(entry["kind"] == "file" for entry in _waiting_messages(db, item))) or facts.get("missing", "")
    known = "missing" not in facts and "other" not in questions
    content = triage.compose(questions, facts, clock.business_day(recorded)) if known else ""
    if not refusal and not oversight.may_run(db, MESSAGE_ANSWERS, triage.ANSWER_RULESET):
        refusal = "Der Ablauf „Einfache Fragen beantworten“ ist angehalten oder noch nicht freigegeben."
    if not refusal:
        try:
            conversation_store.require_reachable(db, identity.canonical(db, item["customer_id"]))
            conversation_store.require_kept(db, item, identity.canonical(db, item["customer_id"]))
        except ValueError as error:
            refusal = str(error)
    entry_id = None if refusal else conversations.add(db, item["id"], "message", "insurer", triage.ANSWERED_BY, recorded, content=content)
    message_journal.add_answer(db, run, questions, facts, content, refusal, entry_id, recorded)
    names = ", ".join(triage.QUESTIONS[code] for code in questions)
    rule_journal.record(db, MESSAGE_ANSWERS, triage.ANSWER_RULESET, "conversation", item["id"], "answered" if entry_id else "referred", refusal or f"Beantwortet: {names}.",
                        {"run_id": run["id"], "questions": questions}, PROVISIONS, recorded, customer_id=identity.canonical(db, item["customer_id"]))


def view(db, item, entries):
    """Interne Angaben zur Einordnung: Hinweise mit Textstelle, letzte Prüfung, Lauf der KI und Entwurf."""
    texts = {entry["id"]: entry["content"] or "" for entry in entries}
    marks = [{"matter": mark["matter"], "label": triage.MATTERS[mark["matter"]].label, "urgent": triage.MATTERS[mark["matter"]].urgent, "origin": mark["origin"], "entry_id": mark["entry_id"],
              "confidence": mark["confidence"] and triage.CONFIDENCE[mark["confidence"]],
              "quote": (item["subject"] if mark["part"] == "subject" else texts.get(mark["entry_id"], ""))[mark["start"]:mark["start"] + mark["length"]]}
             for mark in message_journal.marks(db, item["id"], item["waiting_id"] or 0) if item["waiting_id"]]
    reviews, runs = message_journal.reviews(db, item["id"]), reading_journal.runs(db, "conversation_id", item["id"])
    review = reviews[-1] if reviews else None
    answer = next(iter(message_journal.answers(db, item["id"])[-1:]), None)
    waiting = _waiting_messages(db, item)
    last = next((run for run in runs if run["outcome"]), None)
    return {"triage": {
        "marks": marks, "files": any(entry["kind"] == "file" for entry in waiting), "reason_needed": sorted({mark["matter"] for mark in marks if mark["urgent"]}),
        "choices": [{"code": code, "label": matter.label, "urgent": matter.urgent} for code, matter in triage.MATTERS.items()],
        "review": review and {"matters": [{"code": code, "label": triage.MATTERS[code].label, "step": triage.MATTERS[code].step} for code in review["matters"]], "reason": review["reason"],
                              "recorded_by": review["recorded_by"], "recorded_at": review["recorded_at"], "current": bool(waiting) and review["entry_id"] >= waiting[-1]["id"]},
        "received_on": clock.business_day(item["waiting_since"]) if item["waiting_since"] else None,
        "obstacle": _input(db, item)[2], "reading": any(run["outcome"] is None for run in runs),
        "run": last and {"outcome": last["outcome"], "outcome_label": reading_journal.OUTCOMES[last["outcome"]], "model": last["model"], "detail": last["detail"], "finished_at": last["finished_at"]},
        "answer": answer and {"content": answer["content"], "refusal": answer["refusal"], "sent": bool(answer["entry_id"]), "current": bool(waiting) and last and answer["run_id"] == last["id"]}}}
