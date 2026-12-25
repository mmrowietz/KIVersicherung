"""Protokoll der Löschläufe: Vorschau mit Einträgen, Entscheidung und Ergebnis je Eintrag. Nur Kennungen, keine Inhalte."""
from .. import identity
from ....database.clock import business_day

_ERASED = "EXISTS (SELECT 1 FROM erasure_results r WHERE r.item_id = i.id AND r.outcome = 'erased')"
ITEM_FIELDS = ("kind", "customer_id", "policy_id", "application_id", "file_name", "expected", "trigger_at", "erasable_from")


def _insert(db, table, values):
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
                      tuple(values.values())).lastrowid


def _erased(db, kind, column, values):
    values = tuple(values)
    return db.execute(f"SELECT 1 FROM erasure_items i WHERE kind = ? AND {column} IN ({', '.join('?' for _ in values)}) AND {_ERASED}",
                      (kind, *values)).fetchone() is not None


def customer_erased(db, customer_id):
    return _erased(db, "customer", "customer_id", identity.members(db, customer_id))


def application_erased(db, application_id):
    return _erased(db, "application", "application_id", (application_id,))


def _contract(db, policy_id, members):
    return db.execute(f"""
        SELECT erasable_from FROM erasure_items i WHERE kind = 'contract' AND policy_id = ?
          AND customer_id IN ({', '.join('?' for _ in members)}) AND {_ERASED} ORDER BY id DESC LIMIT 1
    """, (policy_id, *members)).fetchone()


def contract_erased(db, policy_id, members):
    return _contract(db, policy_id, members) is not None


def contract_due(db, policy_id, members):
    return _contract(db, policy_id, members)[0]


def erased_customers(db):
    """Führende Kennungen gelöschter Kunden."""
    return {row[0] for row in db.execute(f"SELECT customer_id FROM erasure_items i WHERE kind = 'customer' AND {_ERASED}")}


def create(db, ruleset, items, actor, recorded, today):
    run_id = _insert(db, "erasure_runs", {"ruleset": ruleset, "recorded_by": actor, "recorded_at": recorded, "effective_at": today})
    for item in items:
        _insert(db, "erasure_items", {**{key: item.get(key) for key in ITEM_FIELDS}, "run_id": run_id,
                                      "recorded_at": recorded, "effective_at": today})
    return run_id


def decision(db, run_id):
    return db.execute("SELECT * FROM erasure_run_decisions WHERE run_id = ?", (run_id,)).fetchone()


def decide(db, run_id, outcome, reason, actor, recorded):
    """Nur die neueste Vorschau ist entscheidbar. Ältere geben den Stand nicht mehr wieder."""
    if type(run_id) is not int or not db.execute("SELECT 1 FROM erasure_runs WHERE id = ?", (run_id,)).fetchone():
        raise ValueError("Löschlauf nicht gefunden.")
    if decision(db, run_id):
        raise ValueError("Über diesen Löschlauf wurde bereits entschieden.")
    if db.execute("SELECT MAX(id) FROM erasure_runs").fetchone()[0] != run_id:
        raise ValueError("Es gibt eine neuere Vorschau. Bitte diese verwenden.")
    _insert(db, "erasure_run_decisions", {"run_id": run_id, "outcome": outcome, "reason": reason, "recorded_by": actor,
                                          "recorded_at": recorded, "effective_at": business_day(recorded)})


def pending(db, run_id):
    return [dict(row) for row in db.execute("""
        SELECT * FROM erasure_items i WHERE run_id = ? AND NOT EXISTS (SELECT 1 FROM erasure_results r WHERE r.item_id = i.id)
        ORDER BY id
    """, (run_id,))]


def finish(db, item_id, outcome, reason, affected, recorded):
    _insert(db, "erasure_results", {"item_id": item_id, "outcome": outcome, "reason": reason, "affected": affected,
                                    "recorded_at": recorded, "effective_at": business_day(recorded)})


def runs(db, limit=20):
    result = []
    for run in db.execute("SELECT id, ruleset, recorded_by, recorded_at FROM erasure_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall():
        decided = decision(db, run["id"])
        items = [dict(row) for row in db.execute("""
            SELECT i.id, i.kind, i.customer_id, i.policy_id, i.application_id, i.file_name, i.expected, i.trigger_at,
                   i.erasable_from, r.outcome, r.reason, r.affected
            FROM erasure_items i LEFT JOIN erasure_results r ON r.item_id = i.id WHERE i.run_id = ? ORDER BY i.id
        """, (run["id"],))]
        result.append(dict(run, items=items, decision={key: decided[key] for key in (
            "outcome", "reason", "recorded_by", "recorded_at")} if decided else None))
    return result
