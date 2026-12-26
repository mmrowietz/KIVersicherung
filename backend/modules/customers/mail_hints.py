"""Hinweise per E-Mail auf neue Post im Portal: Regel, Einstellung des Kunden und Protokoll der Versuche."""
import json
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import uuid4

from ...database.clock import business_day


@dataclass(frozen=True)
class HintRules:
    version: str
    default_on: bool  # Einstellung, solange der Kunde keine gewählt hat
    attempts: int     # Tage mit einem Versuch je Neuigkeit
    fresh_days: int   # So lange gilt etwas Ungelesenes als neu
    keep_days: int    # Aufbewahrung in der lokalen Ablage

    def __post_init__(self):
        if not self.version or min(self.attempts, self.fresh_days, self.keep_days) < 1:
            raise ValueError("Regelversion und positive Grenzen werden benötigt.")


RULES = HintRules("mail-hint-demo-v1", default_on=True, attempts=3, fresh_days=30, keep_days=30)
_MEMBERS = "customer_id IN (SELECT value FROM json_each(?))"


def _ids(members):
    return json.dumps(list(members))


def _insert(db, table, values):
    db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))


def preferences(db, members):
    """Gewählte Einstellungen, die neueste zuerst. Nach einer Zusammenführung zählt die letzte Wahl aller Datensätze."""
    return [dict(row, enabled=bool(row["enabled"])) for row in db.execute(
        f"SELECT enabled, channel, reason, recorded_by, recorded_at FROM mail_preferences WHERE {_MEMBERS} ORDER BY id DESC", (_ids(members),))]


def enabled(db, members):
    row = db.execute(f"SELECT enabled FROM mail_preferences WHERE {_MEMBERS} ORDER BY id DESC LIMIT 1", (_ids(members),)).fetchone()
    return bool(row[0]) if row else RULES.default_on


def choose(db, customer_id, value, channel, reason, actor, recorded):
    _insert(db, "mail_preferences", {
        "customer_id": customer_id, "enabled": int(value), "channel": channel, "reason": reason, "ruleset": RULES.version,
        "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)})


def last_sent(db, members):
    """Letzter übergebener Hinweis, der nicht zurückkam. Er deckt alles ab, was vor ihm im Portal lag."""
    return db.execute(f"SELECT id, recorded_at FROM mail_notices WHERE {_MEMBERS} AND outcome = 'sent' AND id NOT IN (SELECT notice_id FROM mail_returns WHERE notice_id IS NOT NULL) ORDER BY recorded_at DESC LIMIT 1",
                      (_ids(members),)).fetchone()


def may_try(db, members, news_at, today):
    """Nach einem Fehlversuch erst am nächsten Tag wieder, und je Neuigkeit nur begrenzt oft."""
    failed = [row[0] for row in db.execute(
        f"SELECT effective_at FROM mail_notices WHERE {_MEMBERS} AND outcome = 'failed' AND (recorded_at >= ? OR effective_at >= ?)",
        (_ids(members), news_at, today))]
    return len(failed) < RULES.attempts and all(day < today for day in failed)


def new_id():
    return str(uuid4())


def record(db, notice_id, customer_id, version_id, occasion, outcome, template, today, recorded):
    _insert(db, "mail_notices", {
        "id": notice_id, "customer_id": customer_id, "version_id": version_id, "occasion": occasion, "outcome": outcome,
        "template": template, "ruleset": RULES.version, "recorded_at": recorded, "effective_at": today})


def notices(db, members, limit=20):
    return [dict(row) for row in db.execute(
        f"""SELECT id, occasion, outcome, recorded_at, EXISTS (SELECT 1 FROM mail_returns WHERE notice_id = mail_notices.id) AS returned
            FROM mail_notices WHERE {_MEMBERS} ORDER BY recorded_at DESC, id LIMIT ?""", (_ids(members), limit))]


def news(db, today, delivery_rulesets):
    """Zeitpunkt der neuesten Neuigkeit je Datensatz: ungelesene Nachrichten und im Portal zugestellte Schreiben ohne Hinweis.

    Ob ein späterer Hinweis sie schon abdeckt, prüft der Aufrufer. Zustellungen nach älteren Regeln zählen nicht.
    """
    since = str(date.fromisoformat(today) - timedelta(days=RULES.fresh_days))
    result = {}
    for row in db.execute("""
        SELECT c.customer_id, MAX(e.recorded_at) AS news_at, 'message' AS occasion
        FROM conversation_entries e JOIN conversations c ON c.id = e.conversation_id
        WHERE e.sender = 'insurer' AND e.kind IN ('message', 'file') AND e.effective_at >= ?
          AND e.id > COALESCE((SELECT MAX(entry_id) FROM conversation_reads WHERE conversation_id = c.id), 0) GROUP BY c.customer_id
        UNION ALL
        SELECT d.customer_id, MAX(d.recorded_at), 'document'
        FROM document_delivery_attempts a JOIN document_deliveries v ON v.id = a.delivery_id JOIN documents d ON d.id = v.document_id
        WHERE a.outcome = 'delivered' AND a.channel = 'portal' AND a.notice_id IS NULL AND a.ruleset IN (SELECT value FROM json_each(?)) AND a.effective_at >= ?
        GROUP BY d.customer_id
    """, (since, json.dumps(delivery_rulesets), since)):
        known = result.get(row["customer_id"])
        if known is None or known[0] < row["news_at"]:
            result[row["customer_id"]] = (row["news_at"], row["occasion"])
    return result


def notice_ids(db, members):
    return [row[0] for row in db.execute(f"SELECT id FROM mail_notices WHERE {_MEMBERS}", (_ids(members),))]


def outdated(db, notice_ids, today):
    """Kennungen, deren Aufbewahrung vorbei ist oder zu denen kein Versuch gespeichert ist."""
    cutoff = str(date.fromisoformat(today) - timedelta(days=RULES.keep_days))
    kept = {row[0] for row in db.execute(
        "SELECT id FROM mail_notices WHERE effective_at >= ? AND id IN (SELECT value FROM json_each(?))", (cutoff, json.dumps(notice_ids)))}
    return [notice_id for notice_id in notice_ids if notice_id not in kept]
