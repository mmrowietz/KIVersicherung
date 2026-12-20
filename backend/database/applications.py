"""Lokale, append-only Vertragsstände mit Erfassungs- und Wirksamkeitszeit."""
import json
from datetime import date, datetime, timezone
from itertools import groupby
from uuid import uuid4

from ..automation.store import DEFAULT_PATH, connect
from .temporal import ensure_temporal


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def effective_date(value):
    try:
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError
    except ValueError:
        raise ValueError("Ein Datum im Format JJJJ-MM-TT wird benötigt.") from None
    return value


def recorded_cutoff(value):
    if value is None:
        return utc_now()
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise ValueError
        return stamp.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, TypeError):
        raise ValueError("Der Kenntniszeitpunkt benötigt eine Zeitzone.") from None


def open_store(path=DEFAULT_PATH):
    db = connect(path)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS applications (
            id TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            inputs TEXT NOT NULL, quote TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS issued_policies (
            id TEXT PRIMARY KEY, application_id TEXT NOT NULL UNIQUE REFERENCES applications(id)
        );
        CREATE TABLE IF NOT EXISTS policy_versions (
            id INTEGER PRIMARY KEY, policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            change_key TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            snapshot TEXT NOT NULL, operation TEXT NOT NULL DEFAULT 'upsert'
        );
        CREATE INDEX IF NOT EXISTS policy_versions_history
        ON policy_versions(policy_id, change_key, recorded_at, id);
        CREATE TABLE IF NOT EXISTS policy_time_intervals (
            id INTEGER PRIMARY KEY,
            policy_id TEXT NOT NULL REFERENCES issued_policies(id),
            version_id INTEGER NOT NULL REFERENCES policy_versions(id),
            technical_valid_from TEXT NOT NULL, technical_valid_to TEXT,
            business_valid_from TEXT NOT NULL, business_valid_to TEXT
        );
        CREATE INDEX IF NOT EXISTS policy_time_intervals_lookup
        ON policy_time_intervals(policy_id, technical_valid_from, business_valid_from);
    """)
    # Bestehende lokale Datenbanken enthalten ausschließlich Änderungen ohne Rücknahme.
    if "operation" not in {row["name"] for row in db.execute("PRAGMA table_info(policy_versions)")}:
        with db:
            db.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(policy_versions)")}
            if "operation" not in columns:
                db.execute("ALTER TABLE policy_versions ADD COLUMN operation TEXT NOT NULL DEFAULT 'upsert'")
    ensure_temporal(db, ("applications", "issued_policies", "policy_versions"))
    db.commit()
    # Projektionen für vor der Erweiterung gespeicherte Verträge nachziehen.
    missing = db.execute("""
        SELECT DISTINCT v.policy_id FROM policy_versions v
        WHERE NOT EXISTS (SELECT 1 FROM policy_time_intervals i WHERE i.policy_id = v.policy_id)
    """).fetchall()
    if missing:
        with db:
            db.execute("BEGIN IMMEDIATE")
            for row in missing:
                _refresh_intervals(db, row["policy_id"])
    return db


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def submit(inputs, quote, start, path=DEFAULT_PATH):
    start = effective_date(start)
    application = {"id": str(uuid4()), "recorded_at": utc_now(), "effective_at": start,
                   "inputs": inputs, "quote": quote}
    with open_store(path) as db:
        db.execute("INSERT INTO applications (id, recorded_at, effective_at, inputs, quote) VALUES (?, ?, ?, ?, ?)",
                   (application["id"], application["recorded_at"], start, encode(inputs), encode(quote)))
    return application


def _application(row):
    return {"id": row["id"], "recorded_at": row["recorded_at"], "effective_at": row["effective_at"],
            "inputs": json.loads(row["inputs"]), "quote": json.loads(row["quote"])}


def list_applications(path=DEFAULT_PATH):
    with open_store(path) as db:
        rows = db.execute("""
            SELECT a.*, p.id AS policy_id FROM applications a
            LEFT JOIN issued_policies p ON p.application_id = a.id
            ORDER BY a.recorded_at DESC, a.id
        """).fetchall()
        return [dict(_application(row), policy_id=row["policy_id"]) for row in rows]


def _event(db, policy_id, version_id, snapshot, kind, origin, recorded):
    snapshot_id = db.execute(
        "INSERT INTO policy_snapshots (policy_id, recorded_at, snapshot) VALUES (?, ?, ?)",
        (policy_id, recorded, encode(dict(snapshot, version_id=version_id))),
    ).lastrowid
    event_id = str(uuid4())
    db.execute("INSERT INTO domain_events (id, snapshot_id, policy_id, kind, origin, occurred_at, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
               (event_id, snapshot_id, policy_id, kind, origin, snapshot["effective_at"], recorded))
    db.execute("INSERT INTO event_outbox (event_id) VALUES (?)", (event_id,))


def issue(application_id, path=DEFAULT_PATH):
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
        if row is None:
            raise ValueError("Antrag nicht gefunden.")
        if db.execute("SELECT 1 FROM issued_policies WHERE application_id = ?", (application_id,)).fetchone():
            raise ValueError("Für diesen Antrag wurde bereits eine Police erstellt.")
        application = _application(row)
        policy_id, recorded = str(uuid4()), utc_now()
        db.execute("""
            INSERT INTO issued_policies (id, application_id, technical_valid_from, business_valid_from)
            VALUES (?, ?, ?, ?)
        """, (policy_id, application_id, recorded, application["effective_at"]))
        snapshot = {"policy_id": policy_id, "application_id": application_id, "status": "active",
                    "effective_at": application["effective_at"], "recorded_at": recorded,
                    "inputs": application["inputs"], "quote": application["quote"]}
        version_id = db.execute(
            "INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot) VALUES (?, ?, ?, ?, ?)",
            (policy_id, "issue", recorded, snapshot["effective_at"], encode(snapshot)),
        ).lastrowid
        _event(db, policy_id, version_id, snapshot, "PolicyIssued", "regular", recorded)
        _refresh_intervals(db, policy_id)
        return dict(snapshot, version_id=version_id)


def cancel(policy_id, effective, path=DEFAULT_PATH):
    effective = effective_date(effective)
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        issue_row = db.execute(
            "SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'", (policy_id,)
        ).fetchone()
        if issue_row is None:
            raise ValueError("Police nicht gefunden.")
        if effective < issue_row["effective_at"]:
            raise ValueError("Das Stornodatum darf nicht vor dem Versicherungsbeginn liegen.")
        previous = db.execute(
            "SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'cancellation'", (policy_id,)
        ).fetchone()
        recorded = utc_now()
        snapshot = dict(json.loads(issue_row["snapshot"]), status="cancelled",
                        effective_at=effective, recorded_at=recorded)
        version_id = db.execute(
            "INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot) VALUES (?, ?, ?, ?, ?)",
            (policy_id, "cancellation", recorded, effective, encode(snapshot)),
        ).lastrowid
        _event(db, policy_id, version_id, snapshot, "PolicyCancelled",
               "correction" if previous else "regular", recorded)
        _refresh_intervals(db, policy_id)
        return dict(snapshot, version_id=version_id)


def withdraw_cancellation(policy_id, path=DEFAULT_PATH):
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute("""
            SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = 'cancellation'
            ORDER BY recorded_at DESC, id DESC LIMIT 1
        """, (policy_id,)).fetchone()
        if previous is None or previous["operation"] == "withdraw":
            raise ValueError("Keine zurücknehmbare Stornoänderung vorhanden.")
        recorded = utc_now()
        snapshot = dict(json.loads(previous["snapshot"]), recorded_at=recorded, withdrawn=True)
        version_id = db.execute("""
            INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot, operation)
            VALUES (?, 'cancellation', ?, ?, ?, 'withdraw')
        """, (policy_id, recorded, previous["effective_at"], encode(snapshot))).lastrowid
        _event(db, policy_id, version_id, snapshot, "PolicyCancellationWithdrawn", "correction", recorded)
        _refresh_intervals(db, policy_id)
        return dict(snapshot, version_id=version_id)


def _project_intervals(rows):
    """Projiziert das Änderungsjournal auf halboffene bitemporale Intervalle."""
    changes, intervals, open_intervals = {}, [], {}
    for recorded, batch in groupby(rows, key=lambda row: row["recorded_at"]):
        for row in batch:
            changes[row["change_key"]] = row
        # Bei gleichem Wirksamkeitsdatum gewinnt die zuletzt erfasste Änderung.
        timeline = {}
        for row in sorted(changes.values(), key=lambda item: (item["recorded_at"], item["id"])):
            if row["operation"] == "upsert":
                timeline[row["effective_at"]] = row
        dates = sorted(timeline)
        current = {}
        for index, start in enumerate(dates):
            end = dates[index + 1] if index + 1 < len(dates) else None
            row = timeline[start]
            key = (row["id"], start, end)
            if key in open_intervals:
                current[key] = open_intervals[key]
            else:
                interval = {
                    "version_id": row["id"], "change_key": row["change_key"],
                    "source_recorded_at": row["recorded_at"],
                    "technical_valid_from": recorded, "technical_valid_to": None,
                    "business_valid_from": start, "business_valid_to": end,
                    "snapshot": json.loads(row["snapshot"]),
                }
                intervals.append(interval)
                current[key] = interval
        for key, interval in open_intervals.items():
            if key not in current:
                interval["technical_valid_to"] = recorded
        open_intervals = current
    return intervals


def _refresh_intervals(db, policy_id):
    rows = db.execute("""
        SELECT * FROM policy_versions WHERE policy_id = ? ORDER BY recorded_at, id
    """, (policy_id,)).fetchall()
    intervals = _project_intervals(rows)
    db.execute("DELETE FROM policy_time_intervals WHERE policy_id = ?", (policy_id,))
    db.executemany("""
        INSERT INTO policy_time_intervals
        (policy_id, version_id, technical_valid_from, technical_valid_to, business_valid_from, business_valid_to)
        VALUES (?, ?, ?, ?, ?, ?)
    """, [(policy_id, i["version_id"], i["technical_valid_from"], i["technical_valid_to"],
           i["business_valid_from"], i["business_valid_to"]) for i in intervals])


def policy_intervals(policy_id, path=DEFAULT_PATH):
    with open_store(path) as db:
        rows = db.execute("""
            SELECT i.*, v.change_key, v.recorded_at, v.snapshot
            FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
            WHERE i.policy_id = ?
            ORDER BY i.technical_valid_from, i.business_valid_from
        """, (policy_id,)).fetchall()
    return [{
        "version_id": row["version_id"], "change_key": row["change_key"],
        "source_recorded_at": row["recorded_at"],
        "technical_valid_from": row["technical_valid_from"], "technical_valid_to": row["technical_valid_to"],
        "business_valid_from": row["business_valid_from"], "business_valid_to": row["business_valid_to"],
        "snapshot": json.loads(row["snapshot"]),
    } for row in rows]


def policy_at(policy_id, effective, known_at=None, path=DEFAULT_PATH):
    effective, cutoff = effective_date(effective), recorded_cutoff(known_at)
    for interval in policy_intervals(policy_id, path=path):
        if (interval["technical_valid_from"] <= cutoff
                and (interval["technical_valid_to"] is None or cutoff < interval["technical_valid_to"])
                and interval["business_valid_from"] <= effective
                and (interval["business_valid_to"] is None or effective < interval["business_valid_to"])):
            return dict(interval["snapshot"], **{key: value for key, value in interval.items()
                                                 if key != "snapshot"})
    return None


def policy_history(policy_id, path=DEFAULT_PATH):
    with open_store(path) as db:
        return [dict(json.loads(row["snapshot"]), version_id=row["id"], change_key=row["change_key"],
                     operation=row["operation"])
                for row in db.execute(
                    "SELECT * FROM policy_versions WHERE policy_id = ? ORDER BY recorded_at, id", (policy_id,)
                )]
