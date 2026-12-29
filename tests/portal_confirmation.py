"""Zweiter Faktor in Tests: Code wie im Portal anfordern, aus E-Mail oder Brief lesen und eingeben."""
from unittest.mock import patch

from api_client import request
from backend.modules.documents import mail, outbox

MARK = "bestätigen Sie im Kundenportal, dass Sie es sind:"


def requested_code(channel="mail", **caller):
    """Fordert einen Code an. ``caller`` ist ``user`` oder ``headers`` wie bei ``request``."""
    sent, send, post = [], mail.SENDERS["mail"], outbox.post

    def keep(text):
        sent.append(text.split(MARK)[1].replace("Code:", "").split()[0])

    def keep_mail(key, message):
        send(key, message)
        keep(message.get_content())

    def keep_letter(key, content):
        post(key, content)
        keep(content)
    with patch.dict(mail.SENDERS, mail=keep_mail), patch.object(outbox, "post", keep_letter):
        answer = request("/api/customer/confirmation/code", {"channel": channel}, **caller)
    assert answer.status == 200, answer.json()
    return sent[0]


def enter(code, **caller):
    return request("/api/customer/confirmation", {"code": code}, **caller)


def confirm(channel="mail", **caller):
    answer = enter(requested_code(channel, **caller), **caller)
    assert answer.status == 200 and answer.json()["confirmation"]["confirmed"], answer.json()
