"""Postfach zwischen Kunde und Versicherer. Jeder Eintrag ist unveränderlich, Zuständigkeit und Frist folgen einer Regel."""
from contextlib import closing

from . import clock, settlement, triage_store
from .store import open_store
from ..auth import service as auth
from ..modules.claims import models
from ..modules.claims import repository as claims
from ..modules.customers import conversations, identity, message_journal, triage
from ..modules.customers.privacy import erasure_journal, measures
from ..modules.documents import attachments
from ..modules.policies import holders

RULES = conversations.RULES
SHOWN_CONVERSATIONS = 100
ACTOR = "Regel"
UNREACHABLE = "Der Kunde hat keinen nutzbaren Zugang zum Kundenportal. Bitte per Post antworten und das Anliegen mit Begründung abschließen."


def _owner(db, customer_id):
    if not isinstance(customer_id, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
        raise ValueError("Kunde nicht gefunden.")
    owner = identity.canonical(db, customer_id)
    measures.require_unrestricted(db, owner)
    return owner


def require_reachable(db, customer_id):
    """Eine Nachricht, die niemand lesen kann, soll nicht als beantwortet gelten."""
    if measures.portal_locked(db, customer_id) or not auth.has_customer_access(identity.members(db, customer_id)):
        raise ValueError(UNREACHABLE)


def require_kept(db, item, owner):
    """``item`` ist ein Anliegen oder ein Schaden. Nach der Löschung des Vertrags kommen keine neuen Angaben hinzu."""
    claim_id = item.get("claim_id")
    policy_id = claims.get(db, claim_id)["policy_id"] if claim_id else item["policy_id"]
    if policy_id and erasure_journal.contract_erased(db, policy_id, identity.members(db, owner)):
        raise ValueError("Die Daten dieses Vertrags wurden gelöscht.")


def _topics(db, customer_id, today):
    """Worauf sich eine Nachricht beziehen kann. Es zählen nur Verträge, Schäden und Rechnungen dieses Kunden."""
    members = identity.members(db, customer_id)
    policies = settlement.own_policies(db, customer_id, today)
    result = {"general": ({"topic": "general"}, conversations.TOPICS["general"])}
    for policy in policies:
        result[f"contract:{policy}"] = {"topic": "contract", "policy_id": policy}, f"Vertrag {policy}"
    for claim in claims.of_customer(db, members):
        if erasure_journal.contract_erased(db, claim["policy_id"], members):
            continue
        result[f"claim:{claim['id']}"] = {"topic": "claim", "policy_id": claim["policy_id"], "claim_id": claim["id"]}, f"Schaden {claim['number']}"
    for policy in policies:
        for row in db.execute("SELECT id, number, customer_id FROM invoices WHERE policy_id = ? ORDER BY recorded_at DESC, number DESC", (policy,)):
            if row["customer_id"] in members:
                result[f"invoice:{row['id']}"] = {"topic": "invoice", "policy_id": policy, "invoice_id": row["id"]}, f"Rechnung {row['number']}"
    return result


def _choices(topics):
    return [{"id": key, "label": label} for key, (_, label) in topics.items()]


def own(db, conversation_id, customer_id):
    item = conversations.find(db, conversation_id)
    if customer_id is not None and not holders.same(db, item["customer_id"], customer_id):
        raise conversations.UnknownConversation("Anliegen nicht gefunden.")
    return item


_SUMMARY = ("id", "topic", "topic_label", "subject", "state", "state_label", "recorded_at", "last_at", "due_on", "unread")
_INTERNAL = ("customer_id", "assignee", "policy_id", "claim_id", "invoice_id", "urgent", "unclassified")


def _summary(db, item, internal):
    result = {key: item[key] for key in _SUMMARY}
    if internal:
        person = identity.version_at(db, identity.canonical(db, item["customer_id"])) or {}
        result |= {key: item[key] for key in _INTERNAL}
        result["customer_name"] = " ".join(person.get(name, "") for name in ("first_name", "last_name")).strip()
        result["overdue"] = bool(item["due_on"] and item["due_on"] < clock.today())
    return result


def _details(db, conversation_id, customer_id):
    internal = customer_id is None
    files = {item["id"]: attachments.view(item, internal) for item in attachments.listed(db, "conversation_id", conversation_id)}
    entries = conversations.entries(db, conversation_id, None if internal else conversations.SHOWN)
    shown = ("id", "kind", "sender", "content", "recorded_at") + (("assignee", "recorded_by") if internal else ())
    item, automatic = own(db, conversation_id, customer_id), message_journal.automatic(db, conversation_id)
    return dict(_summary(db, item, internal),
                entries=[dict({key: entry[key] for key in shown}, file=files.get(entry["attachment_id"]), automatic=entry["id"] in automatic) for entry in entries],
                **({"reads": conversations.reads(db, conversation_id), "staff": auth.staff_names(), **triage_store.view(db, item, entries)} if internal else {}))


def assign_by_rule(db, conversation_id, recorded, instead_of=None):
    """Bestimmt die zuständige Person für ein wartendes Anliegen.

    Sie bleibt, solange ihr Konto nutzbar ist. Sonst übernimmt, wer den Schaden prüft, danach wer die wenigsten offenen Anliegen hat.
    ``instead_of`` gibt nach einer versäumten Frist an eine andere Person ab, falls es eine gibt.
    """
    item, staff = conversations.find(db, conversation_id), auth.staff_names()
    if item["state"] != "waiting" or item["assignee"] in staff and instead_of is None:
        return None
    reviewer = claims.get(db, item["claim_id"])["reviewer"] if item["claim_id"] and instead_of is None else None
    chosen = reviewer if reviewer in staff else conversations.least_busy(db, staff, instead_of)
    if chosen:
        conversations.add(db, conversation_id, "assignment", "rule", ACTOR, recorded, assignee=chosen)
    return chosen


def _message(db, conversation_id, content, actor, sender, recorded):
    last = conversations.last_message(db, conversation_id)
    if last and (last["sender"], last["content"]) == (sender, content):
        raise ValueError("Diese Nachricht ist bereits gespeichert.")
    entry_id = conversations.add(db, conversation_id, "message", sender, actor, recorded, content=content)
    if sender == "customer":
        item = conversations.find(db, conversation_id)
        message_journal.mark(db, conversation_id, {"id": entry_id, "content": content}, None if last else item["subject"], recorded)
        assign_by_rule(db, conversation_id, recorded)
    return entry_id


def _require_classified(item):
    """Eine mögliche Erklärung soll nicht hinter einer gewöhnlichen Antwort verschwinden."""
    if item["unclassified"]:
        raise ValueError("Hier kann eine Kündigung, ein Widerruf, ein Einspruch oder etwas anderes Eiliges stehen. Bitte zuerst das Anliegen einordnen.")


def _sender(db, owner, customer_id, today):
    """Prüft, ob diese Seite heute schreiben darf."""
    if customer_id is None:
        require_reachable(db, owner)
        return "insurer"
    conversations.require_quota(db, identity.members(db, owner), today)
    return "customer"


def _require_new(db, owner, topic, subject, content, sender):
    """Schützt vor doppeltem Absenden."""
    for item in conversations.of_customer(db, identity.members(db, owner)):
        if item["state"] != "closed" and item["subject"] == subject and all(item[key] == value for key, value in topic.items()):
            last = conversations.last_message(db, item["id"])
            if last and (last["sender"], last["content"]) == (sender, content):
                raise ValueError("Diese Nachricht ist bereits gespeichert.")


def start_conversation(customer_id, topic, subject, content, actor, *, by_customer=False, path=None):
    """Neues Anliegen mit seiner ersten Nachricht."""
    subject = models.text(subject, "Der Betreff", conversations.MAX_SUBJECT, required=True)
    content = models.text(content, "Die Nachricht", conversations.MAX_CONTENT, required=True)
    viewer = customer_id if by_customer else None
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        conversation_id = _open(db, customer_id, viewer, topic, subject, content, actor, clock.utc_now())
        return _details(db, conversation_id, viewer)


def _open(db, customer_id, viewer, topic, subject, content, actor, recorded):
    owner = _owner(db, customer_id)
    today = clock.business_day(recorded)
    sender = _sender(db, owner, viewer, today)
    chosen = _topics(db, owner, today).get(topic) if isinstance(topic, str) else None
    if chosen is None:
        raise ValueError("Bitte wählen Sie aus, worum es geht.")
    _require_new(db, owner, chosen[0], subject, content, sender)
    conversation_id = conversations.create(db, owner, chosen[0], subject, actor, recorded)
    _message(db, conversation_id, content, actor, sender, recorded)
    return conversation_id


def open_in(db, customer_id, topic, subject, content, actor, recorded):
    """Anliegen des Kunden innerhalb eines anderen Vorgangs, etwa wenn eine Regel an eine Person abgibt."""
    return _open(db, customer_id, customer_id, topic, subject, content, actor, recorded)


def ask_in(db, customer_id, subject, content, actor, recorded):
    """Frage des Versicherers an einen Kunden innerhalb eines anderen Vorgangs. Ohne nutzbares Portal folgt ein Fehler."""
    return _open(db, customer_id, None, "general", subject, content, actor, recorded)


def _write(conversation_id, action, customer_id, path):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        item = own(db, conversation_id, customer_id)
        recorded = clock.utc_now()
        owner = _owner(db, item["customer_id"])
        require_kept(db, item, owner)
        action(db, item, owner, recorded)
        return _details(db, conversation_id, customer_id)


def send_message(conversation_id, content, actor, *, customer_id=None, path=None):
    content = models.text(content, "Die Nachricht", conversations.MAX_CONTENT, required=True)

    def action(db, item, owner, recorded):
        sender = _sender(db, owner, customer_id, clock.business_day(recorded))
        if sender == "insurer":
            _require_classified(item)
        _message(db, conversation_id, content, actor, sender, recorded)
    return _write(conversation_id, action, customer_id, path)


def note_conversation(conversation_id, content, actor, path=None):
    """Interne Notiz. Kunden sehen sie nicht."""
    content = models.text(content, "Eine Notiz", conversations.MAX_CONTENT, required=True)
    return _write(conversation_id, lambda db, item, owner, recorded: conversations.add(
        db, conversation_id, "note", "insurer", actor, recorded, content=content), None, path)


def assign_conversation(conversation_id, assignee, actor, path=None):
    def action(db, item, owner, recorded):
        if assignee not in auth.staff_names():
            raise ValueError("Zuständig sein kann nur ein aktives Konto der internen Steuerung.")
        if item["assignee"] == assignee:
            raise ValueError(f"{assignee} ist bereits zuständig.")
        conversations.add(db, conversation_id, "assignment", "insurer", actor, recorded, assignee=assignee)
    return _write(conversation_id, action, None, path)


def close_conversation(conversation_id, reason, actor, path=None):
    """Abschluss ohne Nachricht im Portal, etwa nach einem Anruf. Eine neue Nachricht des Kunden öffnet das Anliegen wieder."""
    reason = models.text(reason, "Eine Begründung", models.MAX_DESCRIPTION, required=True)

    def action(db, item, owner, recorded):
        if item["state"] == "closed":
            raise ValueError("Das Anliegen ist bereits abgeschlossen.")
        _require_classified(item)
        conversations.add(db, conversation_id, "closure", "insurer", actor, recorded, content=reason)
    return _write(conversation_id, action, None, path)


def review_message(conversation_id, matters, reason, actor, path=None):
    """Eine Person ordnet das wartende Anliegen ein. Das gilt für alle Nachrichten bis heute und geht jedem Hinweis vor."""
    def action(db, item, owner, recorded):
        if item["state"] != "waiting":
            raise ValueError("Auf dieses Anliegen wartet keine Antwort.")
        marked = {entry["matter"] for entry in message_journal.marks(db, conversation_id, item["waiting_id"])}
        chosen, why = triage.check_review(matters, reason, marked)
        last = max(entry["id"] for entry in conversations.entries(db, conversation_id, conversations.SHOWN) if entry["sender"] == "customer")
        former = next(iter(message_journal.reviews(db, conversation_id)[-1:]), None)
        if former and (former["entry_id"], former["matters"], former["reason"]) == (last, chosen, why):
            raise ValueError("Diese Einordnung ist bereits gespeichert.")
        message_journal.add_review(db, conversation_id, last, chosen, why, actor, recorded)
    return _write(conversation_id, action, None, path)


def read_conversation(conversation_id, actor, customer_id, path=None):
    """Der Kunde hat das Anliegen geöffnet. Der Lesestand gehört zum Nachweis des Zugangs."""
    return _write(conversation_id, lambda db, item, owner, recorded: conversations.mark_read(db, conversation_id, actor, recorded),
                  customer_id, path)


def conversation_details(conversation_id, *, customer_id=None, path=None):
    with closing(open_store(path)) as db:
        return _details(db, conversation_id, customer_id)


def own_conversations(customer_id, path=None):
    with closing(open_store(path)) as db:
        items = conversations.of_customer(db, identity.members(db, customer_id))
        return {"conversations": [_summary(db, item, False) for item in items], "unread": sum(item["unread"] for item in items),
                "topics": _choices(_topics(db, identity.canonical(db, customer_id), clock.today()))}


def list_conversations(path=None):
    """Wartende Anliegen vollständig nach Frist, danach die neuesten übrigen."""
    with closing(open_store(path)) as db:
        rest, total = conversations.answered(db, SHOWN_CONVERSATIONS)
        return {"waiting": [_summary(db, item, True) for item in conversations.waiting(db)],
                "others": [_summary(db, item, True) for item in rest], "total": total}


def conversation_topics(customer_id, path=None):
    with closing(open_store(path)) as db:
        return _choices(_topics(db, _owner(db, customer_id), clock.today()))


def supervise(today=None, path=None):
    """Tageslauf: Zuständigkeit sichern und überfällige Anliegen einmal melden und abgeben.

    Liefert die Zahl der geprüften und geänderten Anliegen und der Fehler.
    """
    changed = failed = 0
    with closing(open_store(path)) as db:
        open_items = [item["id"] for item in conversations.waiting(db)]
        for conversation_id in open_items:
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    changed += _supervise_one(db, conversation_id, today or clock.today())
            except Exception as error:
                failed += 1
                print(f"Anliegen {conversation_id}: {type(error).__name__}, wird wiederholt.")
    return len(open_items), changed, failed


def _supervise_one(db, conversation_id, today):
    item, recorded = conversations.find(db, conversation_id), clock.utc_now()
    if item["state"] != "waiting" or measures.active(db, item["customer_id"], "restriction"):
        return False
    marked = _mark_waiting(db, item, recorded)
    item = conversations.find(db, conversation_id)
    if item["due_on"] < today and item["escalated_id"] is None:
        conversations.add(db, conversation_id, "escalation", "rule", ACTOR, recorded)
        assign_by_rule(db, conversation_id, recorded, instead_of=item["assignee"] or "")
        return True
    return assign_by_rule(db, conversation_id, recorded) is not None or marked


def _mark_waiting(db, item, recorded):
    """Holt Hinweise nach, etwa für Nachrichten aus der Zeit vor der Regel oder nach einer neuen Regelversion. Eingeordnete bleiben."""
    reviewed = max((review["entry_id"] for review in message_journal.reviews(db, item["id"])), default=0)
    messages = [entry for entry in conversations.entries(db, item["id"], ("message",)) if entry["sender"] == "customer"]
    first = conversations.entries(db, item["id"], ("message",))[:1]
    return sum(message_journal.mark(db, item["id"], entry, item["subject"] if entry in first else None, recorded)
               for entry in messages if entry["id"] >= item["waiting_id"] and entry["id"] > reviewed) > 0
