"""Bitemporale Projektion eines Änderungsjournals."""
import json
from itertools import groupby

def project_intervals(rows):
    """Projiziert das Änderungsjournal auf halboffene bitemporale Intervalle."""
    changes, intervals, open_intervals = {}, [], {}
    for recorded, batch in groupby(rows, key=lambda row: row["recorded_at"]):
        for row in batch:
            changes[row["change_key"]] = row
            opened_by = row["id"]  # Alle Stände eines Zeitpunkts gehören zu derselben Bewegung.
        # Bei gleichem Wirksamkeitsdatum gewinnt die zuletzt erfasste Änderung. Eine Fortschreibung zählt nicht als
        # neue Erfassung: ``changes`` behält die Reihenfolge, in der die Änderungen erstmals auftraten.
        timeline = {}
        for row in changes.values():
            if row["operation"] == "upsert":
                timeline[row["effective_at"]] = row
        dates = sorted(timeline)
        current = {}
        for index, start in enumerate(dates):
            end = dates[index + 1] if index + 1 < len(dates) else None
            row = timeline[start]
            snapshot = json.loads(row["snapshot"])
            limit = snapshot.get("effective_until") if snapshot.get("status") == "active" else None
            if limit:
                end = min(end, limit) if end else limit
            if end is not None and end <= start:
                continue
            key = (row["id"], start, end)
            if key in open_intervals:
                current[key] = open_intervals[key]
            else:
                interval = {
                    "version_id": row["id"], "change_key": row["change_key"],
                    "source_recorded_at": row["recorded_at"],
                    "opened_by": opened_by,
                    "technical_valid_from": recorded, "technical_valid_to": None,
                    "business_valid_from": start, "business_valid_to": end,
                    "snapshot": snapshot,
                }
                intervals.append(interval)
                current[key] = interval
        for key, interval in open_intervals.items():
            if key not in current:
                interval["technical_valid_to"] = recorded
        open_intervals = current
    return intervals

