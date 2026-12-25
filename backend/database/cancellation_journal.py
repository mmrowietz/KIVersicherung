"""Vertragsende im Änderungsjournal: aktueller Stand und Rücknahme."""
import json

from . import events, projections
from .rules_store import _reference_calculation
from .store import encode
from ..modules.policies import endorsements


def current_cancellation(db, policy_id):
    """Zuletzt erfasstes Vertragsende, sofern es nicht zurückgenommen wurde."""
    row = db.execute("""
        SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = 'cancellation'
        ORDER BY recorded_at DESC, id DESC LIMIT 1
    """, (policy_id,)).fetchone()
    return row if row and row["operation"] == "upsert" else None


def cancelled_by(row):
    return json.loads(row["snapshot"]).get("cancelled_by") if row is not None else None


def replaced_cancellation(db, policy_id):
    """Kündigung des Kunden, die der Versicherer mit seiner ersetzt hat."""
    for row in db.execute("""
        SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = 'cancellation' ORDER BY recorded_at DESC, id DESC
    """, (policy_id,)):
        if row["operation"] != "upsert":
            return None
        if cancelled_by(row) != "insurer":
            return row if cancelled_by(row) == "customer" else None
    return None


def refresh(db, policy_id, recorded, change_code):
    """Leitet spätere Änderungen und Zeiträume nach einem geänderten Vertragsende neu ab."""
    if db.execute("SELECT 1 FROM policy_changes WHERE policy_id = ?", (policy_id,)).fetchone():
        endorsements.rebuild(db, policy_id, recorded, change_code)
    projections.refresh_intervals(db, policy_id)


def withdraw(db, policy_id, cancellation, recorded, restored=None, change_code="cancellation_withdrawal"):
    """Nimmt ein Vertragsende zurück. ``restored`` ist ein früheres, das dadurch wieder gilt."""
    source = restored or cancellation
    snapshot = dict(_reference_calculation(db, json.loads(source["snapshot"])), recorded_at=recorded)
    if restored is None:
        snapshot["withdrawn"] = True
    version_id = db.execute("""
        INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot, operation, change_code)
        VALUES (?, 'cancellation', ?, ?, ?, ?, ?)
    """, (policy_id, recorded, source["effective_at"], encode(snapshot),
          "withdraw" if restored is None else "upsert", change_code)).lastrowid
    refresh(db, policy_id, recorded, change_code)
    events.record(db, policy_id, version_id, snapshot,
                  "PolicyCancellationWithdrawn" if restored is None else "PolicyCancelled", "correction", recorded)
    return dict(snapshot, version_id=version_id)
