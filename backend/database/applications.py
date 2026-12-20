"""Lokale, append-only Vertragsstände mit Erfassungs- und Wirksamkeitszeit."""
import json
from datetime import date, datetime, timezone
from itertools import groupby
from uuid import uuid4

from ..automation.store import DEFAULT_PATH, connect
from .temporal import ensure_temporal
from . import application_calculations as calculations
from ..modules.customers import repository as customers
from ..modules.customers.service import normalize
from ..modules.policies.limits import peak_overlap, rule_for
from ..modules.products.catalog import product_version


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
        CREATE TABLE IF NOT EXISTS customers (
            id TEXT PRIMARY KEY, identity_key TEXT NOT NULL UNIQUE,
            first_name TEXT NOT NULL, last_name TEXT NOT NULL, street TEXT NOT NULL,
            house_number TEXT NOT NULL, postal_code TEXT NOT NULL, city TEXT NOT NULL,
            email TEXT NOT NULL, recorded_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS applications (
            id TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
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
        CREATE TABLE IF NOT EXISTS application_decisions (
            id INTEGER PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, outcome TEXT NOT NULL,
            reason TEXT NOT NULL, ruleset TEXT NOT NULL, maximum INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS customer_assignments (
            id INTEGER PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
            customer_id TEXT NOT NULL REFERENCES customers(id), recorded_at TEXT NOT NULL,
            effective_at TEXT NOT NULL
        );
    """)
    additions = {
        "applications": {"customer_id": "TEXT REFERENCES customers(id)", "line_id": "TEXT", "effective_until": "TEXT"},
        "issued_policies": {"customer_id": "TEXT REFERENCES customers(id)"},
        "application_decisions": {"details": "TEXT"},
    }
    decision_migration = False
    for table, fields in additions.items():
        existing = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
        for field, definition in fields.items():
            if field not in existing:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {field} {definition}")
                decision_migration |= table == "application_decisions" and field == "details"
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS issued_policy_requires_customer
        BEFORE INSERT ON issued_policies WHEN NEW.customer_id IS NULL
        BEGIN SELECT RAISE(ABORT, 'Customer required for new policy'); END
    """)
    db.execute("""
        CREATE TRIGGER IF NOT EXISTS issued_policy_keeps_customer
        BEFORE UPDATE OF customer_id ON issued_policies WHEN NEW.customer_id IS NULL
        BEGIN SELECT RAISE(ABORT, 'Customer required for policy'); END
    """)
    # Bestehende lokale Datenbanken enthalten ausschließlich Änderungen ohne Rücknahme.
    if "operation" not in {row["name"] for row in db.execute("PRAGMA table_info(policy_versions)")}:
        with db:
            db.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(policy_versions)")}
            if "operation" not in columns:
                db.execute("ALTER TABLE policy_versions ADD COLUMN operation TEXT NOT NULL DEFAULT 'upsert'")
    customers.migrate_identity(db)
    calculations.create_table(db)
    ensure_temporal(db, ("customers", "applications", "application_calculations", "issued_policies", "policy_versions",
                         "application_decisions", "customer_assignments"))
    calculations.migrate_legacy(db)
    if decision_migration:
        db.execute("""
            UPDATE application_decisions AS d SET technical_valid_to = (
                SELECT n.technical_valid_from FROM application_decisions n
                WHERE n.application_id = d.application_id AND n.id > d.id ORDER BY n.id LIMIT 1
            ) WHERE technical_valid_to IS NULL
        """)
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


def _decision(db, application_id, start, end, rule, outcome, reason, details=None):
    recorded = utc_now()
    db.execute("""
        UPDATE application_decisions SET technical_valid_to = ?
        WHERE application_id = ? AND technical_valid_to IS NULL
    """, (recorded, application_id))
    db.execute("""
        INSERT INTO application_decisions
        (application_id, recorded_at, effective_at, business_valid_to, outcome, reason, ruleset, maximum, details)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (application_id, recorded, start, end, outcome, reason, rule["ruleset"], rule["maximum"],
          encode(details) if details is not None else None))


def _eligibility(db, customer_id, rule, start, end, exclude=None):
    rows = db.execute("""
        SELECT i.business_valid_from, i.business_valid_to
        FROM policy_time_intervals i
        JOIN policy_versions v ON v.id = i.version_id
        JOIN issued_policies p ON p.id = i.policy_id
        JOIN applications a ON a.id = p.application_id
        WHERE p.customer_id = ? AND a.line_id = ? AND v.change_key = 'issue'
          AND i.technical_valid_to IS NULL
          AND (i.business_valid_to IS NULL OR i.business_valid_to > ?)
          AND (? IS NULL OR i.business_valid_from < ?)
          AND (? IS NULL OR p.id <> ?)
    """, (customer_id, rule["line"], start, end, end, exclude, exclude)).fetchall()
    peak = peak_overlap([(row[0], row[1]) for row in rows], start, end)
    if peak >= rule["maximum"]:
        return "rejected", "Die zulässige Anzahl gleichzeitig aktiver Verträge dieser Sparte wird überschritten."
    return "accepted", "Die Vertragsgrenze wird im beantragten Zeitraum eingehalten."


def _assess(db, customer_id, quote, inputs, start, end, exclude=None):
    version = product_version(quote["product"], quote["version"])
    rule = rule_for(quote["product"], quote["version"])
    outcome, reason, checks = version.acceptance_rules.evaluate(inputs)
    details = {"product": quote["product"], "product_version": quote["version"], "checks": checks,
               "product_outcome": outcome, "product_reason": reason}
    if outcome == "accepted":
        outcome, reason = _eligibility(db, customer_id, rule, start, end, exclude)
        details["contract_limit"] = outcome
    return rule, outcome, reason, details


def submit(inputs, quote, start, path=DEFAULT_PATH, *, customer=None, end=None):
    start = effective_date(start)
    end = effective_date(end) if end is not None else None
    if end is not None and end <= start:
        raise ValueError("Das fachliche Ende muss nach dem Beginn liegen.")
    customer = normalize(customer)
    if customer["postal_code"] != inputs["postal_code"]:
        raise ValueError("Tarif-PLZ und Anschrift müssen übereinstimmen.")
    rule = rule_for(quote["product"], quote["version"])
    application = {"id": str(uuid4()), "recorded_at": utc_now(), "effective_at": start,
                   "inputs": inputs, "quote": quote}
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        customer_id = customers.get_or_create(db, customer)
        db.execute("""
            INSERT INTO applications
            (id, recorded_at, effective_at, effective_until, customer_id, line_id, business_valid_to)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (application["id"], application["recorded_at"], start, end, customer_id, rule["line"], end))
        calculation_id = calculations.insert(db, application["id"], application["recorded_at"], start, inputs, quote, end)
        db.execute("""
            INSERT INTO customer_assignments
            (application_id, customer_id, recorded_at, effective_at, business_valid_to) VALUES (?, ?, ?, ?, ?)
        """, (application["id"], customer_id, application["recorded_at"], start, end))
        _decision(db, application["id"], start, end, rule, "submitted", "Antrag wurde eingereicht.")
        rule, outcome, reason, details = _assess(db, customer_id, quote, inputs, start, end)
        _decision(db, application["id"], start, end, rule, outcome, reason, details)
    application.update(calculation_id=calculation_id, customer_id=customer_id, customer=customer, line_id=rule["line"],
                       effective_until=end, status=outcome, reason=reason)
    return application


def _application(row, db):
    calculation = calculations.latest(db, row["id"])
    return {"id": row["id"], "recorded_at": row["recorded_at"], "effective_at": row["effective_at"],
            "calculation_id": calculation["id"], "inputs": calculation["inputs"], "quote": calculation["quote"],
            "customer_id": row["customer_id"], "line_id": row["line_id"], "effective_until": row["effective_until"]}


def list_applications(path=DEFAULT_PATH):
    with open_store(path) as db:
        rows = db.execute("""
            SELECT a.*, p.id AS policy_id, d.outcome, d.reason,
                   c.first_name, c.last_name, c.street, c.house_number, c.postal_code, c.city, c.email
            FROM applications a
            LEFT JOIN issued_policies p ON p.application_id = a.id
            LEFT JOIN customers c ON c.id = a.customer_id
            LEFT JOIN application_decisions d ON d.id = (
                SELECT id FROM application_decisions WHERE application_id = a.id ORDER BY id DESC LIMIT 1
            )
            ORDER BY a.recorded_at DESC, a.id
        """).fetchall()
        fields = ("first_name", "last_name", "street", "house_number", "postal_code", "city", "email")
        return [dict(_application(row, db), policy_id=row["policy_id"],
                     customer={key: row[key] for key in fields} if row["customer_id"] else None,
                     status="issued" if row["policy_id"] else ("accepted" if row["outcome"] == "eligible" else row["outcome"] or "legacy"),
                     reason=row["reason"]) for row in rows]


def decision_history(application_id, path=DEFAULT_PATH):
    with open_store(path) as db:
        if not db.execute("SELECT 1 FROM applications WHERE id = ?", (application_id,)).fetchone():
            raise ValueError("Antrag nicht gefunden.")
        rows = db.execute("""
            SELECT * FROM application_decisions WHERE application_id = ? ORDER BY id
        """, (application_id,)).fetchall()
    return [dict(row, details=json.loads(row["details"]) if row["details"] else None) for row in rows]


def calculation_history(application_id, path=DEFAULT_PATH):
    with open_store(path) as db:
        if not db.execute("SELECT 1 FROM applications WHERE id = ?", (application_id,)).fetchone():
            raise ValueError("Antrag nicht gefunden.")
        return calculations.history(db, application_id)


def assign_legacy(application_id, customer, path=DEFAULT_PATH):
    customer = normalize(customer)
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
        if row is None:
            raise ValueError("Antrag nicht gefunden.")
        if row["customer_id"]:
            raise ValueError("Dem Antrag ist bereits ein Kunde zugeordnet.")
        app = _application(row, db)
        if customer["postal_code"] != app["inputs"]["postal_code"]:
            raise ValueError("Tarif-PLZ und Anschrift müssen übereinstimmen.")
        rule = rule_for(app["quote"]["product"], app["quote"]["version"])
        customer_id = customers.get_or_create(db, customer)
        policy = db.execute("SELECT id FROM issued_policies WHERE application_id = ?", (application_id,)).fetchone()
        if policy:
            spans = db.execute("""
                SELECT i.business_valid_from, i.business_valid_to FROM policy_time_intervals i
                JOIN policy_versions v ON v.id = i.version_id
                WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND v.change_key = 'issue'
            """, (policy["id"],)).fetchall()
            outcome, reason = "accepted", "Die Vertragsgrenze wird eingehalten."
            for span in spans:
                outcome, reason = _eligibility(db, customer_id, rule, span[0], span[1], policy["id"])
                if outcome == "rejected":
                    break
        else:
            rule, outcome, reason, details = _assess(db, customer_id, app["quote"], app["inputs"],
                                                    app["effective_at"], app["effective_until"])
        if policy and outcome == "rejected":
            raise ValueError("Die Zuordnung kollidiert mit einem bestehenden Vertrag. Der Altbestand muss fachlich geklärt werden.")
        db.execute("UPDATE applications SET customer_id = ?, line_id = ? WHERE id = ?",
                   (customer_id, rule["line"], application_id))
        if policy:
            db.execute("UPDATE issued_policies SET customer_id = ? WHERE id = ?", (customer_id, policy["id"]))
        db.execute("""
            INSERT INTO customer_assignments
            (application_id, customer_id, recorded_at, effective_at, business_valid_to) VALUES (?, ?, ?, ?, ?)
        """, (application_id, customer_id, utc_now(), app["effective_at"], app["effective_until"]))
        _decision(db, application_id, app["effective_at"], app["effective_until"], rule,
                  "issued" if policy else outcome, "Altvertrag zugeordnet." if policy else reason,
                  None if policy else details)
    return {"customer_id": customer_id, "status": "issued" if policy else outcome, "reason": reason}


def _event(db, policy_id, version_id, snapshot, kind, origin, recorded):
    snapshot_id = db.execute(
        "INSERT INTO policy_snapshots (policy_id, recorded_at, snapshot) VALUES (?, ?, ?)",
        (policy_id, recorded, encode(dict(snapshot, version_id=version_id))),
    ).lastrowid
    event_id = str(uuid4())
    db.execute("INSERT INTO domain_events (id, snapshot_id, policy_id, kind, origin, occurred_at, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
               (event_id, snapshot_id, policy_id, kind, origin, snapshot["effective_at"], recorded))
    db.execute("INSERT INTO event_outbox (event_id) VALUES (?)", (event_id,))


def _reference_calculation(db, snapshot):
    """Neue Snapshots verweisen auf die flach gespeicherte Berechnung."""
    snapshot = dict(snapshot)
    if "calculation_id" not in snapshot:
        snapshot["calculation_id"] = calculations.latest(db, snapshot["application_id"])["id"]
    snapshot.pop("inputs", None)
    snapshot.pop("quote", None)
    return snapshot


def _check_policy_span(db, policy_id, start, end):
    row = db.execute("""
        SELECT p.customer_id, p.application_id, v.snapshot FROM issued_policies p
        JOIN policy_versions v ON v.policy_id = p.id AND v.change_key = 'issue'
        WHERE p.id = ?
    """, (policy_id,)).fetchone()
    if not row or not row["customer_id"]:
        raise ValueError("Der Police muss zuerst ein Kunde zugeordnet werden.")
    snapshot = json.loads(row["snapshot"])
    quote = snapshot.get("quote")
    if quote is None:
        quote = calculations.by_id(db, snapshot["calculation_id"])["quote"]
    rule = rule_for(quote["product"], quote["version"])
    outcome, reason = _eligibility(db, row["customer_id"], rule, start, end, policy_id)
    if outcome == "rejected":
        raise ValueError(reason)
    return row["customer_id"]


def issue(application_id, path=DEFAULT_PATH):
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
        if row is None:
            raise ValueError("Antrag nicht gefunden.")
        if db.execute("SELECT 1 FROM issued_policies WHERE application_id = ?", (application_id,)).fetchone():
            raise ValueError("Für diesen Antrag wurde bereits eine Police erstellt.")
        application = _application(row, db)
        if not application["customer_id"] or not application["line_id"]:
            raise ValueError("Dem Altantrag muss zuerst ein Kunde zugeordnet werden.")
        decision = db.execute("""
            SELECT outcome FROM application_decisions WHERE application_id = ? ORDER BY id DESC LIMIT 1
        """, (application_id,)).fetchone()
        if decision and decision["outcome"] == "rejected":
            raise ValueError("Der Antrag wurde abgelehnt.")
        rule, outcome, reason, details = _assess(db, application["customer_id"], application["quote"],
                                                application["inputs"], application["effective_at"],
                                                application["effective_until"])
        if outcome == "rejected":
            _decision(db, application_id, application["effective_at"], application["effective_until"],
                      rule, outcome, reason, details)
            db.commit()
            raise ValueError(reason)
        policy_id, recorded = str(uuid4()), utc_now()
        db.execute("""
            INSERT INTO issued_policies
            (id, application_id, customer_id, technical_valid_from, business_valid_from, business_valid_to)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (policy_id, application_id, application["customer_id"], recorded,
              application["effective_at"], application["effective_until"]))
        snapshot = {"policy_id": policy_id, "application_id": application_id, "status": "active",
                    "customer_id": application["customer_id"], "effective_until": application["effective_until"],
                    "effective_at": application["effective_at"], "recorded_at": recorded,
                    "calculation_id": application["calculation_id"]}
        version_id = db.execute(
            "INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot) VALUES (?, ?, ?, ?, ?)",
            (policy_id, "issue", recorded, snapshot["effective_at"], encode(snapshot)),
        ).lastrowid
        _event(db, policy_id, version_id, snapshot, "PolicyIssued", "regular", recorded)
        _refresh_intervals(db, policy_id)
        _decision(db, application_id, application["effective_at"], application["effective_until"],
                  rule, "issued", "Police wurde dem Kunden zugeordnet und erstellt.", details)
        return dict(snapshot, version_id=version_id, inputs=application["inputs"], quote=application["quote"])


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
        end = json.loads(issue_row["snapshot"]).get("effective_until")
        if end and effective >= end:
            raise ValueError("Das Stornodatum muss vor dem vereinbarten Vertragsende liegen.")
        customer_id = _check_policy_span(db, policy_id, issue_row["effective_at"], effective)
        previous = db.execute(
            "SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'cancellation'", (policy_id,)
        ).fetchone()
        recorded = utc_now()
        snapshot = dict(_reference_calculation(db, json.loads(issue_row["snapshot"])), customer_id=customer_id, status="cancelled",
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
        issue_row = db.execute("""
            SELECT effective_at, snapshot FROM policy_versions
            WHERE policy_id = ? AND change_key = 'issue'
        """, (policy_id,)).fetchone()
        _check_policy_span(db, policy_id, issue_row["effective_at"],
                           json.loads(issue_row["snapshot"]).get("effective_until"))
        recorded = utc_now()
        snapshot = dict(_reference_calculation(db, json.loads(previous["snapshot"])), recorded_at=recorded, withdrawn=True)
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
            result = dict(interval["snapshot"], **{key: value for key, value in interval.items()
                                                   if key != "snapshot"})
            if "calculation_id" in result and "quote" not in result:
                with open_store(path) as db:
                    calculation = calculations.by_id(db, result["calculation_id"])
                result.update(inputs=calculation["inputs"], quote=calculation["quote"])
            if not result.get("customer_id"):
                with open_store(path) as db:
                    assignment = db.execute("""
                        SELECT c.customer_id FROM customer_assignments c
                        JOIN issued_policies p ON p.application_id = c.application_id
                        WHERE p.id = ? AND c.technical_valid_from <= ?
                          AND c.business_valid_from <= ?
                        ORDER BY c.technical_valid_from DESC, c.id DESC LIMIT 1
                    """, (policy_id, cutoff, effective)).fetchone()
                if assignment:
                    result["customer_id"] = assignment["customer_id"]
            return result
    return None


def policy_history(policy_id, path=DEFAULT_PATH):
    with open_store(path) as db:
        return [dict(json.loads(row["snapshot"]), version_id=row["id"], change_key=row["change_key"],
                     operation=row["operation"])
                for row in db.execute(
                    "SELECT * FROM policy_versions WHERE policy_id = ? ORDER BY recorded_at, id", (policy_id,)
                )]
