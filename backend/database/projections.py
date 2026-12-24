"""Neuaufbau der bitemporalen Vertragsintervalle."""
from .intervals import project_intervals


def refresh_intervals(db, policy_id):
    rows = db.execute("""
        SELECT * FROM policy_versions WHERE policy_id = ? ORDER BY recorded_at, id
    """, (policy_id,)).fetchall()
    intervals = project_intervals(rows)
    db.execute("DELETE FROM policy_time_intervals WHERE policy_id = ?", (policy_id,))
    db.executemany("""
        INSERT INTO policy_time_intervals
        (policy_id, version_id, technical_valid_from, technical_valid_to, business_valid_from, business_valid_to)
        VALUES (?, ?, ?, ?, ?, ?)
    """, [(policy_id, i["version_id"], i["technical_valid_from"], i["technical_valid_to"],
           i["business_valid_from"], i["business_valid_to"]) for i in intervals])
