"""Protokoll der Schreiben zu einem Verfahren: Text, mögliche Fristen und ihre Prüfung. Einträge kommen nur hinzu."""
from . import letters
from ..readings.journal import insert

ACTOR = "Regel"


def add(db, proceeding_id, sender, received_on, served_on, content, actor, recorded):
    """Speichert ein Schreiben und die Stellen, die nach der festen Regel eine Frist sein können."""
    letter_id = insert(db, "proceeding_letters", {"proceeding_id": proceeding_id, "sender": sender, "received_on": received_on, "served_on": served_on, "content": content,
                                                  "ruleset": letters.RULESET}, actor, recorded)
    for place in letters.places(content, served_on):
        insert(db, "proceeding_letter_findings", {"letter_id": letter_id, **place, "ruleset": letters.RULESET}, ACTOR, recorded)
    return letter_id


def add_proposals(db, run, found, recorded):
    for item in found:
        insert(db, "proceeding_letter_findings", {"letter_id": run["letter_id"], "run_id": run["id"], **item, "ruleset": run["ruleset"]}, "system", recorded)


def add_check(db, letter_id, outcome, actor, recorded, finding_id=None, deadline_id=None, reason=None):
    return insert(db, "proceeding_letter_checks", {"letter_id": letter_id, "finding_id": finding_id, "outcome": outcome, "deadline_id": deadline_id, "reason": reason}, actor, recorded)


def find(db, letter_id):
    row = db.execute("SELECT * FROM proceeding_letters WHERE id = ?", (letter_id,)).fetchone() if type(letter_id) is int else None
    if row is None:
        raise ValueError("Schreiben nicht gefunden.")
    return dict(row)


def findings(db, letter):
    """Stellen des Schreibens mit Vorschlag und Prüfung. Bearbeitet ist eine Stelle auch, wenn eine überlappende schon geprüft ist."""
    rows = [dict(row) for row in db.execute("SELECT * FROM proceeding_letter_findings WHERE letter_id = ? ORDER BY id", (letter["id"],))]
    checks = {row["finding_id"]: dict(row) for row in db.execute("SELECT * FROM proceeding_letter_checks WHERE letter_id = ?", (letter["id"],))}
    return [dict(item, check=checks.get(item["id"])) for item in letters.merged(rows, letter["served_on"])]


def reference(db, letter_id):
    """Neuester Vorschlag für das Aktenzeichen."""
    row = db.execute("SELECT * FROM proceeding_letter_findings WHERE letter_id = ? AND code = 'reference' ORDER BY id DESC LIMIT 1", (letter_id,)).fetchone()
    return row and dict(row)


def closed(db, letter_id):
    row = db.execute("SELECT recorded_by, recorded_at FROM proceeding_letter_checks WHERE letter_id = ? AND outcome = 'done' ORDER BY id LIMIT 1", (letter_id,)).fetchone()
    return row and dict(row)


def of_proceeding(db, proceeding_id):
    return [dict(row) for row in db.execute("SELECT * FROM proceeding_letters WHERE proceeding_id = ? ORDER BY id DESC", (proceeding_id,))]


def open_letters(db, proceeding_id):
    """Schreiben, die noch niemand zu Ende geprüft hat."""
    return [letter for letter in of_proceeding(db, proceeding_id) if not closed(db, letter["id"])]


def pending(db, letter):
    """Stellen, die eine Person noch eintragen oder verwerfen muss."""
    return [item for item in findings(db, letter) if item["needs_check"] and not item["check"]]
