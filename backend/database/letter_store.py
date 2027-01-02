"""Transaktionen zu Schreiben in einem Verfahren: eintragen, Fristen prüfen und durch eine KI benennen lassen."""
from contextlib import closing

from . import clock, proceeding_store
from .store import open_store
from ..modules.readings import journal as reading_journal
from ..modules.ai.masking import PERSON
from ..modules.claims import models, recourse_journal, repository as claims
from ..modules.customers import identity
from ..modules.customers.privacy import measures
from ..modules.disputes import letter_journal, letters, proceedings

ERASED = "Der Text wurde gelöscht."
DONE = "Das Schreiben ist schon geprüft."


def add_letter(proceeding_id, sender, received_on, served_on, content, actor, path=None):
    """Nimmt den Text eines Schreibens auf. Die feste Regel findet dabei jede Stelle, die eine Frist sein kann."""
    sender = models.text(sender, "Der Absender", proceeding_store.MAX_NAME, required=True)
    content = models.text(content, "Der Text des Schreibens", letters.MAX_TEXT, required=True)

    def action(db, item, recorded, today):
        received = proceeding_store._day(received_on, "Der Eingang", today)
        served = proceeding_store._day(served_on, "Die Zustellung", received)
        if any((letter["served_on"], letter["content"]) == (served, content) for letter in letter_journal.of_proceeding(db, proceeding_id)):
            raise ValueError("Dieses Schreiben ist bereits gespeichert.")
        letter_journal.add(db, proceeding_id, sender, received, served, content, actor, recorded)
    return proceeding_store._act(proceeding_id, action, path)


def _on_letter(letter_id, action, path):
    """Führt ``action`` zu einem noch offenen Schreiben aus und liefert die Akte."""
    with closing(open_store(path)) as db:
        proceeding_id = letter_journal.find(db, letter_id)["proceeding_id"]

    def run(db, item, recorded, today):
        letter = letter_journal.find(db, letter_id)
        if letter_journal.closed(db, letter_id):
            raise ValueError(DONE)
        action(db, item, letter, recorded, today)
    return proceeding_store._act(proceeding_id, run, path)


def _open_finding(db, letter, finding_id):
    found = next((item for item in letter_journal.findings(db, letter) if type(finding_id) is int and item["id"] == finding_id), None)
    if found is None:
        raise ValueError("Diese Stelle gibt es nicht. Bitte die Akte neu öffnen.")
    if found["check"]:
        raise ValueError("Diese Stelle ist schon geprüft.")
    return found


def adopt_finding(letter_id, finding_id, label, due_on, actor, path=None):
    """Trägt zu einer Stelle eine Frist ein, mit dem Tag, den die Person am Original festgestellt hat. Eine zweite Person muss sie bestätigen (E41)."""
    label = models.text(label, "Die Bezeichnung der Frist", proceeding_store.MAX_NAME, required=True)
    due_on = clock.effective_date(due_on)

    def action(db, item, letter, recorded, today):
        found = _open_finding(db, letter, finding_id)
        if due_on < letter["served_on"]:
            raise ValueError("Die Frist kann nicht vor der Zustellung enden.")
        same = next((entry for entry in proceedings.deadlines(db, item["id"], today) if (entry["label"], entry["due_on"]) == (label, due_on) and entry["state"] in proceedings.PENDING), None)
        quote = letter["content"][found["start"]:found["start"] + found["length"]]
        deadline_id = same["id"] if same else proceedings.add_deadline(
            db, item["id"], label, due_on, f"Schreiben von {letter['sender']}, zugestellt am {letter['served_on']}: „{quote}“", actor, recorded)
        letter_journal.add_check(db, letter_id, "deadline", actor, recorded, finding_id, deadline_id)
    return _on_letter(letter_id, action, path)


def dismiss_finding(letter_id, finding_id, reason, actor, path=None):
    """Hält mit Grund fest, dass eine Stelle keine Frist des Versicherers ist."""
    reason = models.text(reason, "Die Begründung", models.MAX_DESCRIPTION, required=True)

    def action(db, item, letter, recorded, today):
        letter_journal.add_check(db, letter_id, "dismissed", actor, recorded, _open_finding(db, letter, finding_id)["id"], reason=reason)
    return _on_letter(letter_id, action, path)


def close_letter(letter_id, actor, path=None):
    """Schließt die Prüfung ab. Vorher muss jede mögliche Frist eingetragen oder verworfen sein."""
    def action(db, item, letter, recorded, today):
        if left := len(letter_journal.pending(db, letter)):
            raise ValueError(f"Bitte zuerst alle möglichen Fristen prüfen, offen: {left}.")
        letter_journal.add_check(db, letter_id, "done", actor, recorded)
    return _on_letter(letter_id, action, path)


def _known(db, item):
    """Angaben der Beteiligten, die das Modell nicht sieht."""
    claim = claims.get(db, item["claim_id"]) if item["claim_id"] else None
    table, key = ("disputes", item["dispute_id"]) if item["dispute_id"] else ("recoveries", item["recovery_id"])
    customer_id = claim["customer_id"] if claim else db.execute(f"SELECT customer_id FROM {table} WHERE id = ?", (key,)).fetchone()[0]
    person = customer_id and identity.version_at(db, identity.canonical(db, customer_id)) or {}
    row = item["recovery_id"] and db.execute("SELECT recourse_id FROM recoveries WHERE id = ?", (item["recovery_id"],)).fetchone()
    third = recourse_journal.find(db, row[0])["party"] if row and row[0] else {}
    return customer_id, [third.get(name) for name in ("name", "street", "postal_code", "city")] + [person.get(name) for name in PERSON] + [entry["claimant"] for entry in (claim or {}).get("items", ())]


def _input(db, item, letter):
    """Eingabe für das Modell, der Kunde und der Grund, aus dem kein Modell das Schreiben liest."""
    customer_id, known = _known(db, item)
    if letter_journal.closed(db, letter["id"]):
        return None, customer_id, DONE
    if letters.health_hint(letter["content"]):
        return None, customer_id, "Der Text kann Angaben zur Gesundheit enthalten. Diese liest keine KI."
    return letters.build(letter["content"], letter["served_on"], known), customer_id, ""


def start(letter_id, invented, actor, model, path=None):
    """Merkt das Auslesen eines Schreibens vor und liefert die Akte."""
    if invented is not True:
        raise ValueError("Die KI liest nur erfundene Schreiben. Bitte bestätigen, dass die Angaben erfunden sind.")

    def action(db, item, letter, recorded, today):
        data, customer_id, reason = _input(db, item, letter)
        if reason:
            raise ValueError(reason)
        if customer_id:
            measures.require_unrestricted(db, identity.canonical(db, customer_id))
        checksum = letters.checksum(data)
        reading_journal.require_new(reading_journal.runs(db, "letter_id", letter_id), checksum, letters.AI_RULESET, model, letters.MAX_RUNS)
        reading_journal.add_run(db, letters.APPLICATION, {"letter_id": letter_id}, letters.AI_RULESET, data, checksum, actor, recorded)
    return _on_letter(letter_id, action, path)


def _problem(db, run):
    if reading_journal.content(run) is None:
        return ERASED
    if letter_journal.closed(db, run["letter_id"]):
        return DONE
    customer_id, _ = _known(db, proceedings.find(db, letter_journal.find(db, run["letter_id"])["proceeding_id"]))
    return "Die Verarbeitung der Daten ist eingeschränkt." if customer_id and measures.active(db, identity.canonical(db, customer_id), "restriction") else ""


def next_run(path=None):
    """Ältester wartender Lauf. ``problem`` nennt, warum ihn kein Modell mehr lesen darf."""
    with closing(open_store(path)) as db:
        run = next(iter(reading_journal.waiting(db, letters.APPLICATION)), None)
        return run and {"id": run["id"], "input": reading_journal.content(run), "problem": _problem(db, run)}


def finish(run_id, outcome, model, milliseconds, detail="", found=None, path=None):
    """Speichert Ergebnis und Vorschläge, je Lauf genau einmal."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        run, recorded = reading_journal.find(db, run_id), clock.utc_now()
        if run["outcome"]:
            return False
        problem = _problem(db, run)
        if problem and outcome != "failed":
            outcome, detail, found = "failed", problem, None
        reading_journal.add_result(db, run_id, outcome, model, milliseconds, detail, "system", recorded)
        letter_journal.add_proposals(db, run, found or (), recorded)
        return True
