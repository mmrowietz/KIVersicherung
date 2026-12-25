"""Schreiben zu Anträgen, zu denen noch kein Vertrag besteht."""
from uuid import uuid4

from . import outbox, remedies
from .service import NOTICE, _name_and_address
from ...database.clock import business_day

WITHOUT_CODE = "(Code nur im versendeten Schreiben)"
_PAGE = "auf unserer öffentlichen Seite unter „Antrag bestätigen“"


def _store(db, application_id, kind, title, recipient, lines, recorded, inquiry_id=None, code=None):
    """``recipient`` enthält die Anschrift und bei Bestandskunden ``id``."""
    render = lambda shown: "\n".join([title, "", *_name_and_address(recipient), "", *(line.replace("{code}", shown) for line in lines),
                                      "", NOTICE]) + "\n"
    letter_id = str(uuid4())
    db.execute("""
        INSERT INTO application_letters (id, application_id, inquiry_id, customer_id, kind, title, content, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (letter_id, application_id, inquiry_id, recipient.get("id"), kind, title, render(WITHOUT_CODE), recorded, business_day(recorded)))
    if code:
        outbox.post(letter_id, render(code))
    return letter_id


def identity_code(db, application_id, inquiry_id, deadline, code, recipient, recorded):
    """Nennt keine Angaben aus dem Antrag. Der Empfänger muss ihn nicht gestellt haben."""
    _store(db, application_id, "identity_code", "Bestätigen Sie Ihren Antrag", recipient, [
        "Uns liegt ein Versicherungsantrag vor, der von Ihnen stammen könnte.",
        f"Haben Sie ihn gestellt? Dann geben Sie bis einschließlich {deadline} {_PAGE} Ihre Antragsnummer und diesen Code ein: {{code}}",
        "Ihre Antragsnummer haben Sie nach dem Absenden des Antrags erhalten.",
        "Haben Sie keinen Antrag gestellt, müssen Sie nichts tun. Geben Sie den Code nicht weiter."], recorded, inquiry_id, code)


def start_code(db, application_id, inquiry_id, deadline, code, recipient, recorded):
    _store(db, application_id, "start_code", "Bitte bestätigen Sie den Beginn Ihres Vertrags", recipient, [
        f"Ihr Antrag {application_id} ist angenommen. Der Vertrag beginnt erst, wenn Sie den Beginn bestätigen.",
        f"Geben Sie dafür bis einschließlich {deadline} {_PAGE} Ihre Antragsnummer und diesen Code ein: {{code}}",
        "Dort sehen Sie Beginn und Beitrag, bevor Sie zustimmen.",
        "Ohne Ihre Bestätigung endet der Antrag. Es besteht dann kein Versicherungsschutz."], recorded, inquiry_id, code)


def refusal(db, application_id, reason, recipient, recorded):
    _store(db, application_id, "refusal", "Ihr Antrag " + application_id, recipient, [
        "Wir können zu Ihrem Antrag keinen Vertrag schließen. Es besteht kein Versicherungsschutz.",
        f"Grund: {reason}",
        "Eine Regel hat automatisch entschieden. Möchten Sie, dass ein Mensch die Entscheidung prüft, antworten Sie bitte auf dieses Schreiben.",
        *remedies.notice("mit einem Schreiben an uns" if recipient.get("id") is None else "im Kundenportal unter „Einsprüche“ oder mit einem Schreiben an uns")],
        recorded)


def dispute(db, item, decision, recipient, recorded, write, **contents):
    _store(db, item["application_id"], "dispute", remedies.title(item, write), recipient,
           remedies.lines(item, decision, write, business_day(recorded), **contents), recorded)


def has_refusal(db, application_id):
    return bool(db.execute("SELECT 1 FROM application_letters WHERE application_id = ? AND kind = 'refusal'", (application_id,)).fetchone())


def of_application(db, application_id):
    return [dict(row) for row in db.execute(
        "SELECT id, kind, title, content, recorded_at FROM application_letters WHERE application_id = ? ORDER BY recorded_at, id", (application_id,))]


def discard_codes(db, inquiry_id):
    """Ein erledigter Code soll nicht in der Postablage liegen bleiben."""
    for row in db.execute("SELECT id FROM application_letters WHERE inquiry_id = ?", (inquiry_id,)).fetchall():
        outbox.discard(row["id"])
