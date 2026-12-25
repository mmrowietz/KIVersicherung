"""Text der Hinweise und ihr Versandweg. Lokal entsteht je E-Mail eine Datei, es geht nichts hinaus.

Zielsystem ist ein Mailserver, siehe ``docs/email-hinweise.md``. Ein Versandweg erhält die Kennung als Schlüssel gegen doppelte
Annahme und die fertige E-Mail. Er meldet Fehler als Ausnahme.
"""
import os
from email.message import EmailMessage
from email.policy import SMTPUTF8

from ...database.paths import data_dir

TEMPLATE = "mail-hint-text-v1"
SENDER = "KI Versicherung (Demo) <keine-antwort@versicherung.invalid>"
SUBJECT = "Neue Post in Ihrem Kundenportal"
TEXT = """Guten Tag,

in Ihrem Kundenportal liegt neue Post für Sie. Bitte melden Sie sich dort wie gewohnt an und lesen Sie sie bald. Manche Schreiben enthalten Fristen.

Zu Ihrem Schutz nennt diese E-Mail keine Einzelheiten und enthält keinen Link. Wir fragen Sie nie per E-Mail nach Ihrem Passwort.

Möchten Sie diese Hinweise nicht mehr erhalten? Im Kundenportal schalten Sie sie unter „Meine Daten“ ab. Wichtige Schreiben erhalten Sie dann per Post.

Bitte antworten Sie nicht auf diese E-Mail. Schreiben Sie uns über das Postfach im Kundenportal.
"""


def compose(notice_id, address):
    """Bewusst ohne Name, Vertrag und Art der Post: Eine falsche Adresse soll nichts verraten."""
    message = EmailMessage(policy=SMTPUTF8)
    message["Subject"], message["From"], message["To"] = SUBJECT, SENDER, address
    message["Message-ID"] = f"<{notice_id}@versicherung.invalid>"
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(TEXT)
    return message


def _folder():
    return data_dir() / "mailausgang"


def _file(notice_id):
    return _folder() / f"{notice_id}.eml"


def _local(notice_id, message):
    target = _file(notice_id)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with open(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(message.as_bytes())


SENDERS = {"mail": _local}


def send(notice_id, address):
    SENDERS["mail"](notice_id, compose(notice_id, address))


def stored():
    return sorted(path.stem for path in _folder().glob("*.eml")) if _folder().is_dir() else []


def discard(notice_id):
    _file(notice_id).unlink(missing_ok=True)
