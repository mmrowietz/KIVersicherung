"""Versandaufträge: Jedes neue Dokument erhält genau einen. Der Stand folgt aus Versuchen und Entscheidungen."""
import hashlib

from . import channels
from ...database.clock import business_day

RULESET = "delivery-demo-v3"  # v3: Wichtiges geht nur bei bestätigter E-Mail-Adresse ins Portal, siehe ``delivery_store``
HINTED = ("delivery-demo-v2", RULESET)  # Regeln, nach denen zu jedem Schreiben im Portal ein Hinweis gehört
MAX_ATTEMPTS = 3
INFORMATIVE_KINDS = ("refund", "payment_terms", "mandate")
STATES = {"pending": "Versand steht aus", "held": "Ruht, Empfänger gesperrt", "failed": "Fehlgeschlagen",
          "delivered": "Zugestellt", "closed": "Ohne Zustellung geschlossen"}
FAILURES = {"checksum": "Text passt nicht zur Prüfsumme", "channel": "Versandweg meldet einen Fehler"}
ERASED = "gelöscht"  # Inhalt gelöschter Dokumente, siehe Personenbezugskatalog

# ``attempts`` zählt die Versuche seit der letzten erneuten Freigabe.
_OPEN = f"""
    SELECT o.*, o.tried - o.base AS attempts,
           CASE WHEN o.tried - o.base >= {MAX_ATTEMPTS} THEN 'failed' ELSE 'pending' END AS state
    FROM (SELECT v.id, d.id AS document_id, d.policy_id, d.customer_id, d.kind, d.title, d.content, d.sha256, d.recorded_at,
                 (SELECT COUNT(*) FROM document_delivery_attempts WHERE delivery_id = v.id) AS tried,
                 COALESCE((SELECT attempts FROM document_delivery_decisions WHERE delivery_id = v.id ORDER BY id DESC LIMIT 1), 0) AS base
          FROM document_deliveries v JOIN documents d ON d.id = v.document_id
          WHERE v.finished_at IS NULL AND d.content <> '{ERASED}' {{more}}) o
"""


def order(db, document_id, recorded):
    db.execute("INSERT INTO document_deliveries (document_id, recorded_at, effective_at) VALUES (?, ?, ?)",
               (document_id, recorded, business_day(recorded)))


def _due(more=""):
    """Aufträge ohne Versuch am heutigen Tag, deren Versuche nicht ausgeschöpft sind."""
    return f"""FROM ({_OPEN.format(more=more)}) x WHERE x.state = 'pending' AND NOT EXISTS (
        SELECT 1 FROM document_delivery_attempts a WHERE a.delivery_id = x.id AND a.number > x.base AND a.effective_at >= ?)"""


def due(db, today, policy_id):
    return [dict(row) for row in db.execute(f"SELECT x.* {_due('AND d.policy_id = ?')} ORDER BY x.id", (policy_id, today))]


def policies_due(db, today):
    return list(dict.fromkeys([*(row[0] for row in db.execute(f"SELECT x.policy_id {_due()} GROUP BY x.policy_id ORDER BY MIN(x.id)", (today,))),
                               *(item["policy_id"] for item in to_post(db, today))]))


# Der Hinweis zu einem wichtigen Schreiben kam zurück, und es ging noch nicht per Post hinaus.
_UNPOSTED = f"""
    FROM mail_returns r JOIN document_delivery_attempts a ON a.notice_id = r.notice_id AND a.outcome = 'delivered'
    JOIN document_deliveries v ON v.id = a.delivery_id JOIN documents d ON d.id = v.document_id
    WHERE d.content <> '{ERASED}' AND d.kind NOT IN ({', '.join(f"'{kind}'" for kind in INFORMATIVE_KINDS)})
      AND NOT EXISTS (SELECT 1 FROM document_postal_attempts WHERE attempt_id = a.id AND outcome = 'delivered')"""


def to_post(db, today, policy_id=None):
    """Schreiben, die heute noch ein Versuch per Post braucht."""
    more, params = ("AND d.policy_id = ?", (policy_id,)) if policy_id is not None else ("", ())
    return [dict(row) for row in db.execute(f"""
        SELECT v.id, a.id AS attempt_id, r.id AS return_id, d.id AS document_id, d.policy_id, d.customer_id, d.kind, d.title, d.content, d.sha256 {_UNPOSTED}
          AND NOT EXISTS (SELECT 1 FROM document_postal_attempts WHERE attempt_id = a.id AND effective_at >= ?) {more} ORDER BY a.id
    """, (today, *params))]


def post(db, delivery, today, recorded):
    """Versendet ein Schreiben zusätzlich per Post, weil der Hinweis dazu zurückkam."""
    failure = _hand_over(delivery, "post")
    db.execute("INSERT INTO document_postal_attempts (attempt_id, return_id, outcome, ruleset, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?, ?)",
               (delivery["attempt_id"], delivery["return_id"], "failed" if failure else "delivered", RULESET, recorded, today))
    return failure


def _hand_over(delivery, channel):
    if hashlib.sha256(delivery["content"].encode()).hexdigest() != delivery["sha256"]:
        return "checksum"
    try:
        channels.SENDERS[channel](delivery["id"], delivery)
    except Exception:  # Jeder Fehler eines Weges ist ein Fehlversuch und hält andere Dokumente nicht auf.
        return "channel"
    return None


def attempt(db, delivery, channel, today, recorded, notice_id=None):
    """Ein Zustellversuch. ``notice_id`` ist der Hinweis per E-Mail dazu. Liefert den Grund des Fehlschlags oder ``None``."""
    failure = _hand_over(delivery, channel)
    db.execute("""
        INSERT INTO document_delivery_attempts (delivery_id, number, channel, outcome, failure, ruleset, recorded_at, effective_at, notice_id)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (delivery["id"], delivery["tried"] + 1, channel, "failed" if failure else "delivered", failure, RULESET, recorded, today, notice_id))
    return failure


def open_orders(db, delivery_id=None):
    """Offene Aufträge mit dem Grund des letzten Fehlschlags."""
    more, params = ("AND v.id = ?", (delivery_id,)) if delivery_id is not None else ("", ())
    return [dict(row) for row in db.execute(f"""
        SELECT x.*, (SELECT failure FROM document_delivery_attempts WHERE delivery_id = x.id ORDER BY number DESC LIMIT 1) AS failure
        FROM ({_OPEN.format(more=more)}) x ORDER BY x.id
    """, params)]


def decide(db, delivery, action, reason, actor, recorded):
    db.execute("""
        INSERT INTO document_delivery_decisions (delivery_id, action, attempts, reason, recorded_by, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (delivery["id"], action, delivery["tried"], reason, actor, recorded, business_day(recorded)))


def finished_counts(db):
    counts = {channel: 0 for channel in channels.LABELS}
    counts.update((row[0], row[1]) for row in db.execute(
        "SELECT channel, COUNT(*) FROM document_delivery_attempts WHERE outcome = 'delivered' GROUP BY channel"))
    return {"delivered": counts, "closed": db.execute(
        "SELECT COUNT(DISTINCT delivery_id) FROM document_delivery_decisions WHERE action = 'close'").fetchone()[0]}


def by_policy(db, policy_id):
    """Stand je Dokument. Dokumente ohne Auftrag fehlen. Kam der Hinweis zu einem wichtigen Schreiben zurück, zählt erst der Versand per Post."""
    result, posted = {}, {row["document_id"]: row["posted_on"] for row in db.execute("""
        SELECT v.document_id, p.effective_at AS posted_on FROM document_postal_attempts p JOIN document_delivery_attempts a ON a.id = p.attempt_id
        JOIN document_deliveries v ON v.id = a.delivery_id JOIN documents d ON d.id = v.document_id WHERE p.outcome = 'delivered' AND d.policy_id = ?""", (policy_id,))}
    unposted = {row[0] for row in db.execute(f"SELECT d.id {_UNPOSTED} AND d.policy_id = ?", (policy_id,))}
    for row in db.execute("""
        SELECT v.document_id, v.finished_at IS NOT NULL OR d.content = ? AS finished, a.channel, a.effective_at,
               (SELECT COUNT(*) FROM document_delivery_attempts WHERE delivery_id = v.id)
               - COALESCE((SELECT attempts FROM document_delivery_decisions WHERE delivery_id = v.id ORDER BY id DESC LIMIT 1), 0) AS attempts
        FROM document_deliveries v JOIN documents d ON d.id = v.document_id
        LEFT JOIN document_delivery_attempts a ON a.delivery_id = v.id AND a.outcome = 'delivered' WHERE d.policy_id = ?
    """, (ERASED, policy_id)):
        state = ("delivered" if row["channel"] else "closed" if row["finished"] else
                 "failed" if row["attempts"] >= MAX_ATTEMPTS else "pending")
        channel, day = row["channel"], row["effective_at"]
        if row["document_id"] in unposted:
            state, channel, day = "pending", None, None
        elif row["document_id"] in posted:
            channel, day = "post", posted[row["document_id"]]
        result[row["document_id"]] = {"state": state, "state_label": STATES[state], "channel": channel,
                                      "channel_label": channels.LABELS.get(channel), "delivered_on": day}
    return result
