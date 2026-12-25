"""Schreiben zum Portalzugang. Der Code steht nur in der Postablage, die Datenbank hält den Text ohne ihn."""
from uuid import uuid4

from . import outbox
from .application_letters import WITHOUT_CODE
from .service import NOTICE, _name_and_address
from ...database.clock import business_day


def _store(db, order_id, kind, title, recipient, lines, recorded, code=None):
    render = lambda shown: "\n".join([title, "", *_name_and_address(recipient), "", *(line.replace("{code}", shown) for line in lines),
                                      "", NOTICE]) + "\n"
    db.execute("""
        INSERT INTO portal_letters (id, order_id, customer_id, kind, title, content, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (str(uuid4()), order_id, recipient["id"], kind, title, render(WITHOUT_CODE), recorded, business_day(recorded)))
    if code:
        outbox.discard(order_id)  # Rest eines abgebrochenen Versands, dieser Code gilt nicht mehr.
        outbox.post(order_id, render(code))


def code_letter(db, order, code, expires_on, has_account, recipient, recorded):
    purpose = ("ein neues Passwort für Ihren Zugang zum Kundenportal wählen. Ihre bisherigen Anmeldungen enden dann." if has_account
               else "Ihren Zugang zum Kundenportal einrichten. Benutzername und Passwort wählen Sie dabei selbst.")
    _store(db, order["id"], "code", "Ihr Zugang zum Kundenportal", recipient, [
        f"Mit diesem Schreiben können Sie {purpose}",
        f"Vertragsnummer: {order['policy_id']}", "Code: {code}",
        f"Der Code gilt bis einschließlich {expires_on} und nur einmal. Frühere Codes gelten nicht mehr.",
        "Geben Sie beides auf unserer öffentlichen Seite unter „Zugang einrichten“ ein.",
        *([] if has_account else ["Nutzen Sie das Portal schon für einen anderen Vertrag? Dann melden Sie sich dort an und ordnen Sie "
                                  "diesen Vertrag unter „Meine Daten“ mit Nummer und Code zu."]),
        *([] if has_account else ["Liegt neue Post im Portal, weisen wir Sie per E-Mail darauf hin. Das können Sie dort jederzeit unter „Meine Daten“ abschalten."]),
        "Geben Sie den Code nicht weiter. Wir fragen Sie nie danach."], recorded, code)


def address_notice(db, order, recipient, recorded):
    """Geht an die bisherige Anschrift und nennt weder Code noch neue Anschrift."""
    _store(db, order["id"], "address_notice", "Hinweis zu Ihrem Kundenportal", recipient, [
        "Wir haben einen Code für den Zugang zum Kundenportal versendet. Er ging an die Anschrift, die seit Kurzem für Sie gespeichert ist.",
        "Haben Sie Ihre Anschrift nicht geändert oder keinen Zugang gewünscht, melden Sie sich bitte umgehend bei uns.",
        "Sonst müssen Sie nichts tun."], recorded)
