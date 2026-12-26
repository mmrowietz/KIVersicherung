"""Bestätigt eine E-Mail-Adresse wie im Portal: Code anfordern, aus der E-Mail lesen, eingeben."""
from email import message_from_bytes, policy

from backend.database import applications as store
from backend.database.paths import data_dir
from backend.modules.documents import mail


def mails(subject):
    found = [message_from_bytes(path.read_bytes(), policy=policy.default) for path in sorted((data_dir() / "mailausgang").glob("*.eml"))]
    return [item for item in found if item["Subject"] == subject]


def requested_code(customer_id, actor="ada"):
    """Fordert einen Code an und liefert ihn aus der E-Mail."""
    sent = {}
    original = mail.SENDERS["mail"]

    def keep(mail_id, message):
        original(mail_id, message)
        sent["code"] = message.get_content().split("bestätigen Sie Ihre E-Mail-Adresse:")[1].split()[0]
    mail.SENDERS["mail"] = keep
    try:
        store.request_mail_code(customer_id, actor)
    finally:
        mail.SENDERS["mail"] = original
    return sent["code"]


def confirm(customer_id, actor="ada"):
    return store.confirm_mail_address(customer_id, requested_code(customer_id, actor), actor)["confirmed"]
