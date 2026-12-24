"""Protokoll der Schäden: Angaben des Kunden, Teilschäden, Zuordnungen des Versicherers und interne Notizen."""
import json
from uuid import uuid4

STATUS = {"reported": "Gemeldet"}  # Weitere Stände folgen mit Prüfung und Entscheidung

# Die zuletzt erfasste Zuordnung gilt.
_CURRENT = """
    FROM claims c JOIN claim_assignments a ON a.id = (SELECT MAX(id) FROM claim_assignments WHERE claim_id = c.id)
"""


class UnknownClaim(ValueError):
    pass


def _insert(db, table, values):
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
                      tuple(values.values())).lastrowid


def _next_number(db, year):
    count = db.execute("SELECT COUNT(*) FROM claims WHERE number LIKE ?", (f"SCH-{year}-%",)).fetchone()[0]
    return f"SCH-{year}-{count + 1:06d}"


def _entry(actor, recorded, effective):
    return {"recorded_by": actor, "recorded_at": recorded, "effective_at": effective}


def create(db, customer_id, report, channel, actor, recorded):
    """Legt den Schaden mit den unveränderten Angaben der Meldung an, noch ohne Teilschäden."""
    claim_id = str(uuid4())
    entry = _entry(actor, recorded, report.occurred_on)
    _insert(db, "claims", {"id": claim_id, "number": _next_number(db, recorded[:4]), "customer_id": customer_id,
                           "channel": channel, **entry})
    _insert(db, "claim_statements", {"claim_id": claim_id, "kind": "report", "channel": channel, "occurred_on": report.occurred_on,
                                     "description": report.description, "location": report.location, **entry})
    return claim_id


def add_item(db, claim_id, item, channel, actor, recorded):
    position = db.execute("SELECT COUNT(*) FROM claim_items WHERE claim_id = ?", (claim_id,)).fetchone()[0] + 1
    return _insert(db, "claim_items", {
        "claim_id": claim_id, "position": position, "channel": channel, "damage_kind": item.damage_kind,
        "description": item.description, "claimant": item.claimant, "estimated_amount": item.estimated_amount,
        **_entry(actor, recorded, recorded[:10])})


def supplement(db, claim_id, description, channel, actor, recorded):
    return _insert(db, "claim_statements", {"claim_id": claim_id, "kind": "supplement", "channel": channel,
                                            "description": description, **_entry(actor, recorded, recorded[:10])})


def note(db, claim_id, content, actor, recorded):
    return _insert(db, "claim_notes", {"claim_id": claim_id, "content": content, **_entry(actor, recorded, recorded[:10])})


def assign(db, claim_id, policy_id, day, reason, actor, recorded):
    return _insert(db, "claim_assignments", {"claim_id": claim_id, "policy_id": policy_id, "reason": reason,
                                             **_entry(actor, recorded, day)})


def assess(db, item_id, assignment_id, day, damage_kind, assessment, actor, recorded):
    return _insert(db, "claim_item_assessments", {"item_id": item_id, "assignment_id": assignment_id, "damage_kind": damage_kind,
                                                  **assessment, **_entry(actor, recorded, day)})


def duplicate(db, members, policy_id, report):
    """Schadennummer einer gleichen Meldung oder ``None``."""
    marks = ", ".join("?" for _ in members)
    row = db.execute(f"""
        SELECT c.number FROM claims c JOIN claim_statements s ON s.claim_id = c.id AND s.kind = 'report'
        WHERE c.customer_id IN ({marks}) AND s.occurred_on = ? AND s.description = ?
          AND ? IN (SELECT policy_id FROM claim_assignments WHERE claim_id = c.id)
    """, (*members, report.occurred_on, report.description, policy_id)).fetchone()
    return row["number"] if row else None


def _items(db, claim_ids):
    """Teilschäden je Schaden mit der geltenden Deckungsprüfung. ``reported_kind`` ist die gemeldete Schadenart."""
    result = {claim_id: [] for claim_id in claim_ids}
    for row in db.execute("""
        SELECT i.claim_id, i.id, i.position, i.channel, i.damage_kind AS reported_kind, i.description, i.claimant,
               i.estimated_amount, i.recorded_at, s.damage_kind, s.outcome, s.decision_reason, s.product_id, s.product_version,
               s.coverage_id, s.coverage_limit, s.currency, s.ruleset
        FROM claim_items i JOIN claim_item_assessments s
            ON s.id = (SELECT MAX(id) FROM claim_item_assessments WHERE item_id = i.id)
        WHERE i.claim_id IN (SELECT value FROM json_each(?)) ORDER BY i.claim_id, i.position
    """, (json.dumps(claim_ids),)):
        result[row["claim_id"]].append({key: row[key] for key in row.keys() if key != "claim_id"})
    return result


def outcome(items):
    """Ergebnis über alle Teilschäden."""
    found = {item["outcome"] for item in items}
    return found.pop() if len(found) == 1 else "partly_insured"


def _rows(db, condition, params, limit=-1):
    rows = db.execute(f"""
        SELECT c.id, c.number, c.customer_id, c.channel, c.recorded_at, a.id AS assignment_id, a.policy_id,
               a.effective_at AS occurred_on
        {_CURRENT} WHERE {condition} ORDER BY c.recorded_at DESC, c.number DESC LIMIT ?
    """, (*params, limit)).fetchall()
    items = _items(db, [row["id"] for row in rows])
    return [dict(row, status="reported", items=items[row["id"]], outcome=outcome(items[row["id"]])) for row in rows]


def get(db, claim_id):
    rows = _rows(db, "c.id = ?", (claim_id,)) if isinstance(claim_id, str) else []
    if not rows:
        raise UnknownClaim("Schaden nicht gefunden.")
    return rows[0]


def of_customer(db, members):
    return _rows(db, f"c.customer_id IN ({', '.join('?' for _ in members)})", tuple(members))


def recent(db, search, limit):
    """Neueste Schäden und die Gesamtzahl aller Treffer."""
    condition, params = "1", ()
    if search:
        prefix = search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        condition, params = "(c.number LIKE ? ESCAPE '\\' OR a.policy_id LIKE ? ESCAPE '\\')", (prefix, prefix)
    return _rows(db, condition, params, limit), db.execute(f"SELECT COUNT(*) {_CURRENT} WHERE {condition}", params).fetchone()[0]


def statements(db, claim_id):
    return [dict(row) for row in db.execute("""
        SELECT id, kind, channel, occurred_on, description, location, recorded_at
        FROM claim_statements WHERE claim_id = ? ORDER BY id
    """, (claim_id,))]


def assignments(db, claim_id):
    """Alle Zuordnungen mit den Deckungsprüfungen, die darauf beruhen."""
    result = [dict(row, items=[]) for row in db.execute("""
        SELECT id, policy_id, effective_at AS occurred_on, reason, recorded_by, recorded_at
        FROM claim_assignments WHERE claim_id = ? ORDER BY id
    """, (claim_id,))]
    by_id = {item["id"]: item for item in result}
    for row in db.execute("""
        SELECT s.assignment_id, i.position, s.damage_kind, s.outcome, s.decision_reason, s.product_version, s.coverage_limit,
               s.currency, s.ruleset, s.recorded_by, s.recorded_at
        FROM claim_item_assessments s JOIN claim_items i ON i.id = s.item_id WHERE i.claim_id = ? ORDER BY s.id
    """, (claim_id,)):
        by_id[row["assignment_id"]]["items"].append(dict(row))
    return result


def notes(db, claim_id):
    return [dict(row) for row in db.execute(
        "SELECT id, content, recorded_by, recorded_at FROM claim_notes WHERE claim_id = ? ORDER BY id", (claim_id,))]


def _on_policy(db, policy_id, members, columns):
    return db.execute(f"SELECT {columns} {_CURRENT} WHERE a.policy_id = ? AND c.customer_id IN ({', '.join('?' for _ in members)})",
                      (policy_id, *members)).fetchone()[0]


def is_open(db, policy_id, members):
    """Offener Schaden dieser Kunden zum Vertrag? Bis es einen Abschluss gibt, ist jeder Schaden offen."""
    return bool(_on_policy(db, policy_id, members, "COUNT(*)"))


def last_record(db, policy_id, members):
    """Tag des letzten Eintrags zu Schäden dieser Kunden am Vertrag."""
    parts = " UNION ALL ".join(f"SELECT MAX(recorded_at) AS recorded_at FROM {table} WHERE claim_id = c.id" for table in (
        "claim_statements", "claim_items", "claim_assignments", "claim_notes"))
    return _on_policy(db, policy_id, members, f"MAX(substr((SELECT MAX(recorded_at) FROM ({parts})), 1, 10))") or ""
