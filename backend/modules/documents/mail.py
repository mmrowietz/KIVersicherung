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

CODE_TEMPLATE = "mail-code-text-v1"
CODE_SUBJECT = "Code zur Bestätigung Ihrer E-Mail-Adresse"
CODE_TEXT = """Guten Tag,

mit diesem Code bestätigen Sie Ihre E-Mail-Adresse:

{code}

Geben Sie ihn im Kundenportal unter „Meine Daten“ ein. Er gilt {hours} Stunden.

Sie haben keinen Code angefordert? Dann löschen Sie diese E-Mail bitte. Ohne den Code ändert sich nichts.
Diese E-Mail enthält keinen Link. Geben Sie den Code an niemanden weiter, auch nicht an uns.
"""


def compose(notice_id, address, subject=SUBJECT, text=TEXT):
    """Bewusst ohne Name, Vertrag und Art der Post: Eine falsche Adresse soll nichts verraten."""
    message = EmailMessage(policy=SMTPUTF8)
    message["Subject"], message["From"], message["To"] = subject, SENDER, address
    message["Message-ID"] = f"<{notice_id}@versicherung.invalid>"
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(text)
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


def send_code(code_id, address, code, hours):
    SENDERS["mail"](code_id, compose(code_id, address, CODE_SUBJECT, CODE_TEXT.format(code=code, hours=hours)))


def stored():
    return sorted(path.stem for path in _folder().glob("*.eml")) if _folder().is_dir() else []


def discard(notice_id):
    _file(notice_id).unlink(missing_ok=True)
