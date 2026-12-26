"""Regeln und Protokoll der Einsprüche. Stand, Frist, zuständige Person und Schutzwirkung werden aus den Einträgen abgeleitet."""
import json
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import uuid4

from ...database.clock import business_day, day_start


@dataclass(frozen=True)
class DisputeRules:
    version: str
    answer_days: int  # Kalendertage vom Eingang bis zur Antwort
    near_end_days: int  # Endet ein gekündigter Vertrag so bald, geht der Einspruch vor
    daily_entries: int  # Einsprüche und Ergänzungen eines Kunden am Tag
    extension_days: int = 60  # So weit in der Zukunft darf der neue Termin eines Zwischenbescheids höchstens liegen

    def __post_init__(self):
        if not self.version or min(self.answer_days, self.near_end_days, self.daily_entries, self.extension_days) < 1:
            raise ValueError("Regelversion und positive Fristen und Grenzen werden benötigt.")

    def due_on(self, received):
        return str(date.fromisoformat(received) + timedelta(days=self.answer_days))

    def extended_to(self, day, due_on, today):
        """Prüft den neuen Termin eines Zwischenbescheids."""
        latest = str(date.fromisoformat(today) + timedelta(days=self.extension_days))
        if not max(due_on, today) < day <= latest:
            raise ValueError(f"Der neue Termin muss nach dem {max(due_on, today)} und spätestens am {latest} liegen.")
        return day

    def is_urgent(self, contract_end, today):
        """Der Schutz endet bald. Nach dem Ende bleibt nur die gewöhnliche Frist."""
        return bool(contract_end) and today < contract_end <= str(date.fromisoformat(today) + timedelta(days=self.near_end_days))


RULES = DisputeRules("dispute-demo-v2", answer_days=14, near_end_days=30, daily_entries=20)
MAX_CONTENT = 4000
CHANNELS = {"letter": "Brief", "email": "E-Mail", "phone": "Telefon", "mailbox": "Postfach"}  # Eingangswege, die Mitarbeitende erfassen
PORTAL = "portal"
OUTCOMES = {"granted": "Abgeholfen", "partly_granted": "Teilweise abgeholfen", "rejected": "Zurückgewiesen", "settled": "Verglichen"}
ACTIVE = ("open", "waiting")  # In diesen Zuständen gelten alle Sperren.
STATES = {"open": "In Bearbeitung", "waiting": "Wartet auf Angaben des Kunden", "withdrawn": "Zurückgenommen", **OUTCOMES}
KINDS = {
    "claim_decision": "Entscheidung zu einem Schaden", "claim_cover": "Fehlender Versicherungsschutz für einen Schaden",
    "insurer_cancellation": "Kündigung durch den Versicherer", "request_refusal": "Abgelehnter Wunsch zum Vertrag",
    "premium_adjustment": "Beitragsanpassung", "invoice": "Rechnung", "dunning_notice": "Mahnung",
    "application_refusal": "Ablehnung eines Antrags", "complaint": "Beschwerde ohne Entscheidung"}


class UnknownDispute(ValueError):
    pass


def _insert(db, table, values):
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
                      tuple(values.values())).lastrowid


def _next_number(db, year):
    count = db.execute("SELECT COUNT(*) FROM disputes WHERE number LIKE ?", (f"EIN-{year}-%",)).fetchone()[0]
    return f"EIN-{year}-{count + 1:06d}"


def create(db, decision, received_on, actor, recorded):
    """``decision`` nennt Art, Kennung, Kunde sowie Vertrag, Antrag und Schaden, soweit vorhanden."""
    dispute_id = str(uuid4())
    _insert(db, "disputes", {
        "id": dispute_id, "number": _next_number(db, business_day(recorded)[:4]), "customer_id": decision.customer_id,
        "policy_id": decision.policy_id, "application_id": decision.application_id, "claim_id": decision.claim_id,
        "decision_kind": decision.kind, "decision_id": decision.id, "received_on": received_on, "ruleset": RULES.version,
        "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)})
    return dispute_id


def add(db, dispute_id, kind, sender, actor, recorded, **values):
    return _insert(db, "dispute_entries", {"dispute_id": dispute_id, "kind": kind, "sender": sender, **values, "ruleset": RULES.version,
                                           "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)})


# Ein Verfahren außerhalb des Hauses schützt wie ein offener Einspruch, auch wenn der Einspruch schon beendet ist.
_RUNNING = """EXISTS (SELECT 1 FROM proceedings p WHERE p.dispute_id = d.id AND NOT EXISTS (
    SELECT 1 FROM proceeding_entries x WHERE x.proceeding_id = p.id AND x.ends = 1))"""
_STATE = f"""
    SELECT * FROM (SELECT d.*, {_RUNNING} AS in_proceeding,
        (SELECT MAX(x.recorded_at) FROM proceeding_entries x JOIN proceedings p ON p.id = x.proceeding_id WHERE p.dispute_id = d.id AND x.ends = 1) AS left_at, e.kind AS ended_by, e.recorded_at AS ended_at, r.outcome,
        (SELECT assignee FROM dispute_entries e WHERE e.dispute_id = d.id AND e.kind = 'assignment' ORDER BY id DESC LIMIT 1) AS assignee,
        (SELECT due_on FROM dispute_entries e WHERE e.dispute_id = d.id AND e.kind = 'interim' ORDER BY id DESC LIMIT 1) AS extended_to,
        (SELECT kind FROM dispute_entries e WHERE e.dispute_id = d.id AND e.kind IN ('statement', 'question') ORDER BY id DESC LIMIT 1) AS last_word,
        (SELECT MAX(id) FROM dispute_entries e WHERE e.dispute_id = d.id AND e.kind = 'escalation' AND e.id > COALESCE(
            (SELECT MAX(id) FROM dispute_entries i WHERE i.dispute_id = d.id AND i.kind = 'interim'), 0)) AS escalated_id,
        (SELECT MAX(id) FROM dispute_entries e WHERE e.dispute_id = d.id AND e.kind = 'statement') AS statement_id,
        (SELECT MAX(recorded_at) FROM dispute_entries e WHERE e.dispute_id = d.id AND e.kind NOT IN ('assignment', 'escalation')) AS last_at
    FROM disputes d LEFT JOIN dispute_entries e ON e.dispute_id = d.id AND e.kind IN ('withdrawal', 'decision')
    LEFT JOIN dispute_decisions r ON r.dispute_id = d.id) d
"""
_PROTECTED = "(d.ended_at IS NULL OR d.in_proceeding)"


def _described(row):
    item = dict(row)
    state = ("withdrawn" if item["ended_by"] == "withdrawal" else item["outcome"] if item["ended_by"]
             else "waiting" if item["last_word"] == "question" else "open")
    return dict(item, state=state, state_label=STATES[state], kind_label=KINDS[item["decision_kind"]],
                due_on=(item["extended_to"] or RULES.due_on(item["received_on"])) if state in ACTIVE else None)


def find(db, dispute_id):
    row = db.execute(f"{_STATE} WHERE d.id = ?", (dispute_id,)).fetchone() if isinstance(dispute_id, str) else None
    if row is None:
        raise UnknownDispute("Einspruch nicht gefunden.")
    return _described(row)


def of_customer(db, members):
    return [_described(row) for row in db.execute(
        f"{_STATE} WHERE d.customer_id IN (SELECT value FROM json_each(?)) ORDER BY d.recorded_at DESC, d.id", (json.dumps(list(members)),))]


def open_ones(db):
    """Offene Einsprüche, der älteste Eingang zuerst."""
    return [_described(row) for row in db.execute(f"{_STATE} WHERE d.ended_at IS NULL ORDER BY d.received_on, d.recorded_at, d.id")]


def in_proceeding(db):
    """Beendete Einsprüche mit laufendem Verfahren."""
    return [_described(row) for row in db.execute(f"{_STATE} WHERE d.ended_at IS NOT NULL AND d.in_proceeding ORDER BY d.number")]


def finished(db, limit):
    rows = db.execute(f"{_STATE} WHERE d.ended_at IS NOT NULL AND NOT d.in_proceeding ORDER BY d.ended_at DESC, d.id LIMIT ?", (limit,)).fetchall()
    return [_described(row) for row in rows], db.execute("SELECT COUNT(*) FROM disputes").fetchone()[0]


def open_about(db, kind, decision_id):
    row = db.execute(f"{_STATE} WHERE d.decision_kind = ? AND d.decision_id = ? AND d.ended_at IS NULL", (kind, decision_id)).fetchone()
    return _described(row) if row else None


def entries(db, dispute_id, kinds=None):
    return [dict(row) for row in db.execute("""
        SELECT id, kind, sender, content, channel, received_on, assignee, due_on, recorded_by, recorded_at FROM dispute_entries
        WHERE dispute_id = ? AND (? IS NULL OR kind IN (SELECT value FROM json_each(?))) ORDER BY id
    """, (dispute_id, kinds and 1, json.dumps(kinds or [])))]


def require_quota(db, members, today):
    count = db.execute("""
        SELECT COUNT(*) FROM dispute_entries e JOIN disputes d ON d.id = e.dispute_id
        WHERE e.channel = ? AND e.recorded_at >= ? AND d.customer_id IN (SELECT value FROM json_each(?))
    """, (PORTAL, day_start(today), json.dumps(list(members)))).fetchone()[0]
    if count >= RULES.daily_entries:
        raise ValueError(f"Heute sind keine weiteren Einträge möglich, höchstens {RULES.daily_entries} am Tag.")


def least_busy(db, staff, but=None):
    """Person mit den wenigsten offenen Einsprüchen, bei Gleichstand nach dem Alphabet."""
    load = [item["assignee"] for item in open_ones(db)]
    return min((name for name in staff if name != but), key=lambda name: (load.count(name), name), default=None)


# Schutzwirkung eines offenen Einspruchs oder laufenden Verfahrens

def contested(db, policy_id, kinds):
    """Kennungen der Entscheidungen dieser Arten zu einem Vertrag mit Einspruch: geschützt ``None``, sonst der Tag des letzten Endes."""
    result = {}
    for row in db.execute(f"{_STATE} WHERE d.policy_id = ? AND d.decision_kind IN (SELECT value FROM json_each(?))", (policy_id, json.dumps(kinds))):
        key = (row["decision_kind"], row["decision_id"])
        ended = None if row["ended_at"] is None or row["in_proceeding"] else business_day(max(row["ended_at"], row["left_at"] or ""))
        result[key] = None if ended is None or key in result and result[key] is None else max(ended, result.get(key) or "")
    return result


def claims_contested(db, claim_ids):
    """Schäden mit offenem Einspruch oder laufendem Verfahren des Kunden gegen eine Entscheidung dazu."""
    return {row[0] for row in db.execute(f"SELECT d.claim_id FROM ({_STATE} WHERE {_PROTECTED} AND d.claim_id IN (SELECT value FROM json_each(?))) d",
                                         (json.dumps(list(claim_ids)),))}


def last_record(db, *, policy_id=None, application_id=None, members=()):
    """Tag des letzten Eintrags zu einem Vertrag dieses Kunden oder zu einem Antrag. Leer ohne Eintrag."""
    own = """SELECT id FROM disputes WHERE application_id = :application OR policy_id = :policy
        AND customer_id IN (SELECT value FROM json_each(:members))"""
    outside = f"SELECT id FROM proceedings WHERE dispute_id IN ({own})"
    last = db.execute(f"""
        SELECT MAX(recorded_at) FROM (
            SELECT recorded_at FROM dispute_entries WHERE dispute_id IN ({own}) UNION ALL SELECT recorded_at FROM proceedings WHERE dispute_id IN ({own})
            UNION ALL SELECT recorded_at FROM proceeding_entries WHERE proceeding_id IN ({outside})
            UNION ALL SELECT recorded_at FROM proceeding_costs WHERE proceeding_id IN ({outside}))
    """, {"application": application_id, "policy": policy_id, "members": json.dumps(list(members))}).fetchone()[0]
    return business_day(last) if last else ""


def is_open(db, *, policy_id=None, application_id=None, members=()):
    return db.execute(f"""
        SELECT 1 FROM ({_STATE} WHERE {_PROTECTED} AND (d.application_id = ? OR d.policy_id = ?
                       AND d.customer_id IN (SELECT value FROM json_each(?))))
    """, (application_id, policy_id, json.dumps(list(members)))).fetchone() is not None


def is_protected(db, dispute_id):
    return db.execute(f"SELECT 1 FROM ({_STATE} WHERE d.id = ? AND {_PROTECTED})", (dispute_id,)).fetchone() is not None
