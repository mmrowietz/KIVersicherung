"""Protokoll der Schäden: Angaben des Kunden, Zuordnungen des Versicherers und interne Notizen."""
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
    """Legt den Schaden mit den unveränderten Angaben der Meldung an."""
    claim_id = str(uuid4())
    _insert(db, "claims", {"id": claim_id, "number": _next_number(db, recorded[:4]), "customer_id": customer_id,
                           "channel": channel, **_entry(actor, recorded, report.occurred_on)})
    _insert(db, "claim_statements", {
        "claim_id": claim_id, "kind": "report", "channel": channel, "occurred_on": report.occurred_on,
        "damage_kind": report.damage_kind, "description": report.description, "location": report.location,
        "claimant": report.claimant, "estimated_amount": report.estimated_amount,
        **_entry(actor, recorded, report.occurred_on)})
    return claim_id


def supplement(db, claim_id, description, channel, actor, recorded):
    return _insert(db, "claim_statements", {"claim_id": claim_id, "kind": "supplement", "channel": channel,
                                            "description": description, **_entry(actor, recorded, recorded[:10])})


def note(db, claim_id, content, actor, recorded):
    return _insert(db, "claim_notes", {"claim_id": claim_id, "content": content, **_entry(actor, recorded, recorded[:10])})


def assign(db, claim_id, policy_id, day, damage_kind, assessment, reason, actor, recorded):
    return _insert(db, "claim_assignments", {"claim_id": claim_id, "policy_id": policy_id, "damage_kind": damage_kind,
                                             **assessment, "reason": reason, **_entry(actor, recorded, day)})


def duplicate(db, members, policy_id, report):
    """Schadennummer einer gleichen Meldung oder ``None``."""
    marks = ", ".join("?" for _ in members)
    row = db.execute(f"""
        SELECT c.number FROM claims c JOIN claim_statements s ON s.claim_id = c.id AND s.kind = 'report'
        WHERE c.customer_id IN ({marks}) AND s.occurred_on = ? AND s.damage_kind = ? AND s.description = ?
          AND ? IN (SELECT policy_id FROM claim_assignments WHERE claim_id = c.id)
    """, (*members, report.occurred_on, report.damage_kind, report.description, policy_id)).fetchone()
    return row["number"] if row else None


def _rows(db, condition, params, limit=-1):
    return [dict(row, status="reported") for row in db.execute(f"""
        SELECT c.id, c.number, c.customer_id, c.channel, c.recorded_at, a.policy_id, a.effective_at AS occurred_on,
               a.damage_kind, a.outcome, a.decision_reason, a.product_id, a.product_version, a.coverage_id, a.coverage_limit,
               a.currency, a.ruleset
        {_CURRENT} WHERE {condition} ORDER BY c.recorded_at DESC, c.number DESC LIMIT ?
    """, (*params, limit))]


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
        SELECT id, kind, channel, occurred_on, damage_kind, description, location, claimant, estimated_amount, recorded_at
        FROM claim_statements WHERE claim_id = ? ORDER BY id
    """, (claim_id,))]


def assignments(db, claim_id):
    return [dict(row) for row in db.execute("""
        SELECT id, policy_id, effective_at AS occurred_on, damage_kind, outcome, decision_reason, product_version,
               coverage_limit, currency, ruleset, reason, recorded_by, recorded_at
        FROM claim_assignments WHERE claim_id = ? ORDER BY id
    """, (claim_id,))]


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
    return _on_policy(db, policy_id, members, """MAX(substr(MAX(a.recorded_at,
        COALESCE((SELECT MAX(recorded_at) FROM claim_statements WHERE claim_id = c.id), ''),
        COALESCE((SELECT MAX(recorded_at) FROM claim_notes WHERE claim_id = c.id), '')), 1, 10))""") or ""
