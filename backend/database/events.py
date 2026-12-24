"""Vertragsereignisse und Outbox innerhalb der laufenden Transaktion."""
from uuid import uuid4

from .store import encode


def record(db, policy_id, version_id, snapshot, kind, origin, recorded):
    snapshot_id = db.execute(
        "INSERT INTO policy_snapshots (policy_id, recorded_at, snapshot) VALUES (?, ?, ?)",
        (policy_id, recorded, encode(dict(snapshot, version_id=version_id))),
    ).lastrowid
    event_id = str(uuid4())
    db.execute("INSERT INTO domain_events (id, snapshot_id, policy_id, kind, origin, occurred_at, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
               (event_id, snapshot_id, policy_id, kind, origin, snapshot["effective_at"], recorded))
    db.execute("INSERT INTO event_outbox (event_id) VALUES (?)", (event_id,))
