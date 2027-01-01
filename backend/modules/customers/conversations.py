"""Regeln und Protokoll des Postfachs. Stand, Frist und zuständige Person werden aus den Einträgen abgeleitet."""
import json
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import uuid4

from . import message_journal
from ..policies.periods import next_working_day
from ...database.clock import business_day, day_start


@dataclass(frozen=True)
class MailboxRules:
    version: str
    answer_days: int  # Werktage bis zur Antwort des Versicherers
    daily_entries: int  # Nachrichten und Dateien eines Kunden am Tag
    urgent_days: int = 1  # Werktage bei einer möglichen Kündigung, einem Widerruf, Einspruch, Gerichtsschreiben oder einer Beschwerde

    def __post_init__(self):
        if not self.version or min(self.answer_days, self.daily_entries, self.urgent_days) < 1:
            raise ValueError("Regelversion und positive Grenzen werden benötigt.")

    def due_on(self, received, urgent=False):
        day = date.fromisoformat(received)
        for _ in range(self.urgent_days if urgent else self.answer_days):
            day = next_working_day(day + timedelta(days=1))
        return str(day)


RULES = MailboxRules("mailbox-demo-v2", answer_days=3, daily_entries=30)
MAX_SUBJECT, MAX_CONTENT = 120, 4000
TOPICS = {"general": "Allgemein", "contract": "Vertrag", "claim": "Schaden", "invoice": "Rechnung"}
STATES = {"waiting": "Wartet auf Antwort des Versicherers", "replied": "Beantwortet", "closed": "Abgeschlossen"}
# Ein Kunde sieht nur Nachrichten und Dateien, alles andere ist intern.
SHOWN = ("message", "file")


class UnknownConversation(ValueError):
    pass


def _insert(db, table, values):
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
                      tuple(values.values())).lastrowid


def create(db, customer_id, topic, subject, actor, recorded):
    """``topic`` enthält Art und die Kennungen von Vertrag, Schaden und Rechnung."""
    conversation_id = str(uuid4())
    _insert(db, "conversations", {"id": conversation_id, "customer_id": customer_id, **topic, "subject": subject, "ruleset": RULES.version,
                                  "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)})
    return conversation_id


def add(db, conversation_id, kind, sender, actor, recorded, **values):
    return _insert(db, "conversation_entries", {"conversation_id": conversation_id, "kind": kind, "sender": sender, **values,
                                                "ruleset": RULES.version, "recorded_by": actor, "recorded_at": recorded,
                                                "effective_at": business_day(recorded)})


# ``waiting_id`` ist der erste Eintrag des Kunden nach der letzten Antwort oder dem letzten Abschluss.
_STATE = f"""
    WITH answered AS (
        SELECT c.*, COALESCE((SELECT MAX(id) FROM conversation_entries e WHERE e.conversation_id = c.id AND e.sender = 'insurer'
                              AND e.kind IN ('message', 'closure')), 0) AS answered_id FROM conversations c
    ), waiting AS (
        SELECT a.*, (SELECT MIN(id) FROM conversation_entries e WHERE e.conversation_id = a.id AND e.sender = 'customer'
                     AND e.kind IN ('message', 'file') AND e.id > a.answered_id) AS waiting_id FROM answered a
    )
    SELECT w.*, (SELECT recorded_at FROM conversation_entries WHERE id = w.waiting_id) AS waiting_since,
        (SELECT kind FROM conversation_entries WHERE id = w.answered_id) AS answered_kind,
        (SELECT assignee FROM conversation_entries e WHERE e.conversation_id = w.id AND e.kind = 'assignment' ORDER BY id DESC LIMIT 1) AS assignee,
        (SELECT MAX(id) FROM conversation_entries e WHERE e.conversation_id = w.id AND e.kind = 'escalation' AND e.id > w.waiting_id) AS escalated_id,
        (SELECT MAX(recorded_at) FROM conversation_entries e WHERE e.conversation_id = w.id AND e.kind IN ('message', 'file')) AS last_at,
        (SELECT COUNT(*) FROM conversation_entries e WHERE e.conversation_id = w.id AND e.sender = 'insurer' AND e.kind IN ('message', 'file')
            AND e.id > COALESCE((SELECT MAX(entry_id) FROM conversation_reads r WHERE r.conversation_id = w.id), 0)) AS unread,
        (SELECT number FROM claims WHERE id = w.claim_id) AS claim_number, (SELECT number FROM invoices WHERE id = w.invoice_id) AS invoice_number,
        {message_journal.COLUMNS}
    FROM waiting w
"""


def _due_on(item, urgent, since):
    """Frist zur Antwort. Eine eilige Nachricht verkürzt sie, verlängert sie aber nie."""
    if not item["waiting_since"]:
        return None
    due = RULES.due_on(business_day(item["waiting_since"]))
    return min(due, RULES.due_on(business_day(since or item["waiting_since"]), urgent=True)) if urgent else due


def _described(row):
    item = dict(row)
    urgent, since = message_journal.urgency(item)
    state = "waiting" if item["waiting_id"] else "closed" if item["answered_kind"] == "closure" else "replied"
    reference = {"contract": item["policy_id"], "claim": item["claim_number"], "invoice": item["invoice_number"]}.get(item["topic"])
    return dict(item, state=state, state_label=STATES[state], reference=reference,
                topic_label=f"{TOPICS[item['topic']]} {reference}" if reference else TOPICS[item["topic"]],
                urgent=urgent, unclassified=bool(item["unclassified"]), due_on=_due_on(item, urgent, since))


def find(db, conversation_id):
    row = db.execute(f"{_STATE} WHERE w.id = ?", (conversation_id,)).fetchone() if isinstance(conversation_id, str) else None
    if row is None:
        raise UnknownConversation("Anliegen nicht gefunden.")
    return _described(row)


def of_customer(db, members):
    return [_described(row) for row in db.execute(
        f"{_STATE} WHERE w.customer_id IN (SELECT value FROM json_each(?)) ORDER BY last_at DESC, w.id", (json.dumps(list(members)),))]


def waiting(db):
    """Unbeantwortete Anliegen, eilige zuerst, danach das älteste."""
    found = [_described(row) for row in db.execute(f"{_STATE} WHERE w.waiting_id IS NOT NULL ORDER BY waiting_since, w.id")]
    return sorted(found, key=lambda item: not item["urgent"])


def answered(db, limit):
    """Neueste übrige Anliegen und ihre Gesamtzahl."""
    rows = db.execute(f"{_STATE} WHERE w.waiting_id IS NULL ORDER BY last_at DESC, w.id LIMIT ?", (limit,)).fetchall()
    return [_described(row) for row in rows], db.execute("SELECT COUNT(*) FROM conversations").fetchone()[0]


def entries(db, conversation_id, kinds=None):
    return [dict(row) for row in db.execute("""
        SELECT id, kind, sender, content, assignee, attachment_id, recorded_by, recorded_at FROM conversation_entries
        WHERE conversation_id = ? AND (? IS NULL OR kind IN (SELECT value FROM json_each(?))) ORDER BY id
    """, (conversation_id, kinds and 1, json.dumps(kinds or [])))]


def last_message(db, conversation_id):
    return db.execute("SELECT * FROM conversation_entries WHERE conversation_id = ? AND kind = 'message' ORDER BY id DESC LIMIT 1",
                      (conversation_id,)).fetchone()


def require_quota(db, members, today):
    """Begrenzt die Einträge eines Kunden am Tag, Dateien zu Schäden eingeschlossen."""
    ids, since = json.dumps(list(members)), day_start(today)
    count = db.execute("""
        SELECT (SELECT COUNT(*) FROM conversation_entries e JOIN conversations c ON c.id = e.conversation_id
                WHERE e.sender = 'customer' AND e.recorded_at >= ? AND c.customer_id IN (SELECT value FROM json_each(?)))
             + (SELECT COUNT(*) FROM attachments WHERE claim_id IS NOT NULL AND sender = 'customer' AND recorded_at >= ?
                AND customer_id IN (SELECT value FROM json_each(?)))
    """, (since, ids, since, ids)).fetchone()[0]
    if count >= RULES.daily_entries:
        raise ValueError(f"Heute sind keine weiteren Nachrichten oder Dateien möglich, höchstens {RULES.daily_entries} am Tag. "
                         "Kündigung, Widerruf und Einspruch können Sie weiter in den eigenen Formularen im Portal erklären.")


def mark_read(db, conversation_id, actor, recorded):
    """Hält fest, bis zu welchem Eintrag der Kunde gelesen hat. Wiederholtes Öffnen speichert nichts Neues."""
    last = db.execute("SELECT MAX(id) FROM conversation_entries WHERE conversation_id = ? AND sender = 'insurer' AND kind IN ('message', 'file')",
                      (conversation_id,)).fetchone()[0]
    if last:
        db.execute("""
            INSERT OR IGNORE INTO conversation_reads (conversation_id, entry_id, recorded_by, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?)
        """, (conversation_id, last, actor, recorded, business_day(recorded)))


def least_busy(db, staff, but=None):
    """Person mit den wenigsten unbeantworteten Anliegen, bei Gleichstand nach dem Alphabet."""
    load = [item["assignee"] for item in waiting(db)]
    return min((name for name in staff if name != but), key=lambda name: (load.count(name), name), default=None)


def reads(db, conversation_id):
    return [dict(row) for row in db.execute(
        "SELECT entry_id, recorded_at FROM conversation_reads WHERE conversation_id = ? ORDER BY id", (conversation_id,))]


_ON_POLICY = "(c.policy_id = ? AND c.topic <> 'claim' OR c.topic = 'claim' AND (SELECT policy_id FROM claim_assignments WHERE claim_id = c.claim_id ORDER BY id DESC LIMIT 1) = ?)"


def last_record(db, members, policy_id=None):
    """Tag des letzten Eintrags zu einem Vertrag samt seinen Schäden, ohne Vertrag zu allgemeinen Anliegen. Leer ohne Eintrag."""
    condition, params = (_ON_POLICY, (policy_id, policy_id)) if policy_id else ("c.topic = 'general'", ())
    last = db.execute(f"""
        SELECT MAX(e.recorded_at) FROM conversation_entries e JOIN conversations c ON c.id = e.conversation_id
        WHERE c.customer_id IN (SELECT value FROM json_each(?)) AND {condition}
    """, (json.dumps(list(members)), *params)).fetchone()[0]
    return business_day(last) if last else ""


def is_open(db, members, policy_id=None):
    """Wartet ein Anliegen zu diesem Vertrag oder ein allgemeines noch auf Antwort?"""
    condition, params = (_ON_POLICY.replace("c.", "w."), (policy_id, policy_id)) if policy_id else ("w.topic = 'general'", ())
    return db.execute(f"SELECT 1 FROM ({_STATE} WHERE w.waiting_id IS NOT NULL AND w.customer_id IN (SELECT value FROM json_each(?)) AND {condition})",
                      (json.dumps(list(members)), *params)).fetchone() is not None
