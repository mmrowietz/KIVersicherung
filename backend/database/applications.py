"""Lokale, append-only Vertragsstände mit Erfassungs- und Wirksamkeitszeit."""
import json
from datetime import date, datetime, timezone
from uuid import uuid4

from ..automation.store import DEFAULT_PATH, connect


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
            snapshot TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS policy_versions_history
        ON policy_versions(policy_id, change_key, recorded_at, id);
    """)
    return db


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


def submit(inputs, quote, start, path=DEFAULT_PATH):
    start = effective_date(start)
    application = {"id": str(uuid4()), "recorded_at": utc_now(), "effective_at": start,
                   "inputs": inputs, "quote": quote}
    with open_store(path) as db:
        db.execute("INSERT INTO applications VALUES (?, ?, ?, ?, ?)",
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
    db.execute("INSERT INTO domain_events VALUES (?, ?, ?, ?, ?, ?, ?)",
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
        db.execute("INSERT INTO issued_policies VALUES (?, ?)", (policy_id, application_id))
        snapshot = {"policy_id": policy_id, "application_id": application_id, "status": "active",
                    "effective_at": application["effective_at"], "recorded_at": recorded,
                    "inputs": application["inputs"], "quote": application["quote"]}
        version_id = db.execute(
            "INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot) VALUES (?, ?, ?, ?, ?)",
            (policy_id, "issue", recorded, snapshot["effective_at"], encode(snapshot)),
        ).lastrowid
        _event(db, policy_id, version_id, snapshot, "PolicyIssued", "regular", recorded)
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
        return dict(snapshot, version_id=version_id)


def policy_at(policy_id, effective, known_at=None, path=DEFAULT_PATH):
    effective, cutoff = effective_date(effective), recorded_cutoff(known_at)
    with open_store(path) as db:
        # Zuerst je Änderung den damals letzten Stand bestimmen. Erst danach
        # das Wirksamkeitsdatum anwenden, damit korrigierte Termine verschwinden.
        row = db.execute("""
            WITH ranked AS (
                SELECT *, ROW_NUMBER() OVER (
                    PARTITION BY change_key ORDER BY recorded_at DESC, id DESC
                ) AS rank
                FROM policy_versions WHERE policy_id = ? AND recorded_at <= ?
            )
            SELECT * FROM ranked WHERE rank = 1 AND effective_at <= ?
            ORDER BY effective_at DESC, recorded_at DESC, id DESC LIMIT 1
        """, (policy_id, cutoff, effective)).fetchone()
        return dict(json.loads(row["snapshot"]), version_id=row["id"]) if row else None


def policy_history(policy_id, path=DEFAULT_PATH):
    with open_store(path) as db:
        return [dict(json.loads(row["snapshot"]), version_id=row["id"], change_key=row["change_key"])
                for row in db.execute(
                    "SELECT * FROM policy_versions WHERE policy_id = ? ORDER BY recorded_at, id", (policy_id,)
                )]
