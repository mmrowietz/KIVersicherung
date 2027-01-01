"""Schreiben an einen Kunden ohne Bezug zu einem Vertrag. Ein Code steht nur in der Postablage, die Datenbank hält den Text ohne ihn."""
from uuid import uuid4

from . import outbox
from .application_letters import WITHOUT_CODE
from .service import NOTICE, _name_and_address
from ...database.clock import business_day


def _store(db, letter_id, kind, title, recipient, lines, recorded, code=None):
    def render(shown):
        return "\n".join([title, "", *_name_and_address(recipient), "", *(line.replace("{code}", shown) for line in lines), "", NOTICE]) + "\n"
    content = render(WITHOUT_CODE)
    db.execute("INSERT INTO customer_letters (id, customer_id, kind, title, content, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
               (letter_id, recipient["id"], kind, title, content, recorded, business_day(recorded)))
    if code:
        outbox.post(letter_id, render(code))
    return {"title": title, "content": content}


def confirmation_code(db, code_id, code, days, recipient, recorded):
    return _store(db, code_id, "confirmation_code", "Ihr Code für das Kundenportal", recipient, [
        "Mit diesem Code bestätigen Sie im Kundenportal, dass Sie es sind:", "Code: {code}",
        f"Er gilt {days} Tage und nur einmal. Melden Sie sich an und geben Sie ihn ein, wenn das Portal danach fragt.",
        "Haben Sie keinen Code angefordert, ändern Sie bitte Ihr Passwort und schreiben Sie uns.",
        "Geben Sie den Code nicht weiter. Wir fragen Sie nie danach."], recorded, code)


def erasure_accepted(db, erasable_from, recipient, recorded):
    return _store(db, str(uuid4()), "erasure", "Bestätigung Ihres Löschersuchens", recipient, [
        "Wir haben Ihr Löschersuchen erhalten und angenommen.",
        "Gesetzliche Pflichten zur Aufbewahrung gehen vor. Bis dahin verarbeiten wir Ihre Daten nur noch eingeschränkt.",
        f"Wir löschen Ihre Daten ab dem {erasable_from}." if erasable_from else "Wir löschen Ihre Daten nach Ablauf der Fristen.",
        "Ihr Zugang zum Kundenportal ist ab sofort gesperrt.",
        "War das nicht gewollt oder sind Sie nicht einverstanden? Schreiben Sie uns, dann prüft eine Person Ihren Fall. "
        "Sie können sich auch bei einer Datenschutzaufsichtsbehörde beschweren."], recorded)


def restriction_placed(db, recipient, recorded):
    return _store(db, str(uuid4()), "restriction", "Bestätigung der eingeschränkten Verarbeitung", recipient, [
        "Wir haben die Verarbeitung Ihrer Daten auf Ihren Wunsch eingeschränkt. Wir speichern sie, nutzen sie aber nicht weiter.",
        "Ihr Zugang zum Kundenportal ist ab sofort gesperrt.",
        "Bevor wir die Einschränkung aufheben, unterrichten wir Sie.",
        "Möchten Sie die Einschränkung beenden? Schreiben Sie uns, dann hebt eine Person sie auf."], recorded)


def death_reported(db, recipient, recorded):
    return _store(db, str(uuid4()), "death_report", "Meldung über einen Todesfall", recipient, [
        "Uns wurde Ihr Tod gemeldet. Wenn Sie dieses Schreiben lesen, melden Sie sich bitte sofort bei uns.",
        "Bis zur Prüfung mahnen wir nicht und ziehen keine Beiträge ein. Ihr Vertrag besteht unverändert weiter."], recorded)


def death_report_dismissed(db, recipient, recorded):
    return _store(db, str(uuid4()), "death_report", "Meldung über einen Todesfall ist erledigt", recipient, [
        "Wir haben die Meldung geprüft. Sie hat keine Folgen für Ihren Vertrag.",
        "Mahnungen und Lastschriften laufen wieder wie zuvor."], recorded)


def transfer_notice(db, recipient, title, lines, recorded):
    return _store(db, str(uuid4()), "transfer", title, recipient, lines, recorded)


def incident_notice(db, recipient, lines, recorded):
    return _store(db, str(uuid4()), "incident", "Information über einen Vorfall", recipient, [
        "Bei uns gab es einen Vorfall, der Sie betreffen kann.", *lines,
        "Fragen beantwortet unsere Stelle für den Datenschutz. Schreiben Sie dazu an die Adresse auf Ihren Unterlagen."], recorded)


def of_customer(db, members):
    marks = ", ".join("?" for _ in members)
    return [dict(row) for row in db.execute(
        f"SELECT id, kind, title, content, recorded_at FROM customer_letters WHERE customer_id IN ({marks}) ORDER BY recorded_at DESC, id", tuple(members))]
