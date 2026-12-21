"""Lokale, append-only Vertragsstände mit Erfassungs- und Wirksamkeitszeit."""
import json
from datetime import date, datetime, timezone, timedelta
from .intervals import project_intervals as _project_intervals
from uuid import uuid4

from ..automation.store import DEFAULT_PATH, connect
from .temporal import ensure_temporal
from . import application_calculations as calculations
from ..modules.customers import repository as customers
from ..modules.customers import identity
from ..modules.customers.service import FIELDS, normalize
from ..modules.policies.limits import peak_overlap, rule_for
from ..modules.policies import endorsements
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
        CREATE TABLE IF NOT EXISTS termination_requests (
            id TEXT PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
            policy_id TEXT REFERENCES issued_policies(id), kind TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, deadline TEXT NOT NULL,
            ruleset TEXT NOT NULL, outcome TEXT NOT NULL, reason TEXT NOT NULL, request_reason TEXT NOT NULL
        );
    """)
    additions = {
        "applications": {"customer_id": "TEXT REFERENCES customers(id)", "line_id": "TEXT", "effective_until": "TEXT"},
        "issued_policies": {"customer_id": "TEXT REFERENCES customers(id)"},
        "application_decisions": {"details": "TEXT"},
        "termination_requests": {"reason_code": "TEXT", "reason_catalog_version": "TEXT",
                                 "line_reason_catalog_version": "TEXT"},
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
    identity.initialize(db)
    ensure_temporal(db, ("termination_requests",))
    db.commit()
    endorsements.initialize(db)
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


def _termination_request(db, application_id, policy_id, kind, recorded, effective, deadline,
                         terms, outcome, reason, request_reason, catalog):
    request_id = str(uuid4())
    db.execute("""
        INSERT INTO termination_requests
        (id, application_id, policy_id, kind, recorded_at, effective_at, deadline, ruleset, outcome, reason,
         request_reason, reason_code, reason_catalog_version, line_reason_catalog_version)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (request_id, application_id, policy_id, kind, recorded, effective, str(deadline),
          terms.version, outcome, reason, request_reason.label, request_reason.code, catalog.version, catalog.line.version))
    return request_id


def termination_history(application_id, path=DEFAULT_PATH):
    with open_store(path) as db:
        if not db.execute("SELECT 1 FROM applications WHERE id = ?", (application_id,)).fetchone():
            raise ValueError("Antrag nicht gefunden.")
        return [dict(row) for row in db.execute("""
            SELECT * FROM termination_requests WHERE application_id = ? ORDER BY recorded_at, rowid
        """, (application_id,))]


def _eligibility(db, customer_id, rule, start, end, exclude=None):
    members = identity.members(db, customer_id)
    if not members:
        raise ValueError("Kunde nicht gefunden.")
    rows = db.execute(f"""
        SELECT i.business_valid_from, i.business_valid_to
        FROM policy_time_intervals i
        JOIN policy_versions v ON v.id = i.version_id
        JOIN issued_policies p ON p.id = i.policy_id
        JOIN applications a ON a.id = p.application_id
        WHERE p.customer_id IN ({', '.join('?' for _ in members)}) AND a.line_id = ?
          AND json_extract(v.snapshot, '$.status') = 'active'
          AND i.technical_valid_to IS NULL
          AND (i.business_valid_to IS NULL OR i.business_valid_to > ?)
          AND (? IS NULL OR i.business_valid_from < ?)
          AND (? IS NULL OR p.id <> ?)
    """, (*members, rule["line"], start, end, end, exclude, exclude)).fetchall()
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


def submit(inputs, quote, start, path=DEFAULT_PATH, *, customer=None, end=None, policy_reference=None):
    if policy_reference is not None:
        raise ValueError("Eine Policenreferenz kann im Neuantrag nicht vorgegeben werden.")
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
        db.execute("""
            INSERT INTO applications
            (id, recorded_at, effective_at, effective_until, customer_id, line_id, business_valid_to)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (application["id"], application["recorded_at"], start, end, None, rule["line"], end))
        calculation_id = calculations.insert(db, application["id"], application["recorded_at"], start, inputs, quote, end)
        matches = identity.candidates(db, customer)
        identity.record_request(db, application["id"], customer, start, application["recorded_at"], matches)
        _decision(db, application["id"], start, end, rule, "submitted", "Antrag wurde eingereicht.")
        exact = [cid for cid, kind in matches.items() if kind == "exact"]
        if not matches:
            customer_id = customers.create_customer(db, customer, min(start, utc_now()[:10]))
            identity.record_decision(db, application["id"], customer_id, "new", "Kein passender Kunde gefunden.", start)
        elif len(exact) == 1 and not any(kind == "historical" for kind in matches.values()):
            customer_id = exact[0]
            identity.record_decision(db, application["id"], customer_id, "automatic_existing",
                                     "Eindeutiger aktueller Volltreffer.", start)
        else:
            customer_id = None
        if customer_id:
            outcome, reason = _complete_identity(db, application["id"], customer_id, start, end, inputs, quote, rule)
        else:
            outcome, reason = "identity_review", "Mögliche bestehende Kunden müssen bestätigt werden."
            _decision(db, application["id"], start, end, rule, outcome, reason)
    application.update(calculation_id=calculation_id, customer_id=customer_id, customer=customer, line_id=rule["line"],
                       effective_until=end, status=outcome, reason=reason)
    return application


def _complete_identity(db, application_id, customer_id, start, end, inputs, quote, rule):
    db.execute("UPDATE applications SET customer_id = ?, line_id = ? WHERE id = ?",
               (customer_id, rule["line"], application_id))
    db.execute("""
        INSERT INTO customer_assignments
        (application_id, customer_id, recorded_at, effective_at, business_valid_to) VALUES (?, ?, ?, ?, ?)
    """, (application_id, customer_id, utc_now(), start, end))
    rule, outcome, reason, details = _assess(db, customer_id, quote, inputs, start, end)
    _decision(db, application_id, start, end, rule, outcome, reason, details)
    return outcome, reason


def resolve_identity(application_id, customer_id, create_new, path=DEFAULT_PATH):
    if type(create_new) is not bool or bool(customer_id) == create_new:
        raise ValueError("Bestehenden Kunden wählen oder Neuanlage bestätigen.")
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
        last = db.execute("SELECT outcome FROM application_decisions WHERE application_id = ? ORDER BY id DESC LIMIT 1",
                          (application_id,)).fetchone()
        if not row or not last or last["outcome"] != "identity_review" or row["customer_id"]:
            raise ValueError("Der Antrag wartet auf keine Identitätsentscheidung.")
        details = identity.request_details(db, application_id)
        if create_new:
            if any(c["match_kind"] in ("exact", "historical") for c in details["candidates"]):
                raise ValueError("Für diese Merkmale besteht bereits ein vollständiger Treffer. Bitte Zuordnung klären.")
            customer_id = customers.create_customer(db, details["submitted"], min(row["effective_at"], utc_now()[:10]))
        else:
            if not isinstance(customer_id, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
                raise ValueError("Kunde nicht gefunden.")
        identity.record_decision(db, application_id, customer_id, "manual_new" if create_new else "manual_existing",
                                 "Interne Prüfung bestätigt Neuanlage." if create_new else
                                 "Interne Prüfung bestätigt bestehenden Kunden.", row["effective_at"])
        app = _application(row, db)
        rule = rule_for(app["quote"]["product"], app["quote"]["version"])
        outcome, message = _complete_identity(db, application_id, customer_id, row["effective_at"],
                                              row["effective_until"], app["inputs"], app["quote"], rule)
    return {"customer_id": customer_id, "status": outcome, "reason": message}


def resolve_identity_choice(application_id, candidate_index=None, create_new=False, path=DEFAULT_PATH):
    if type(create_new) is not bool or (create_new and candidate_index is not None):
        raise ValueError("Eine gültige interne Zuordnung wird benötigt.")
    if create_new:
        return resolve_identity(application_id, None, True, path)
    if type(candidate_index) is not int or candidate_index < 0:
        raise ValueError("Bitte einen vorgeschlagenen Kunden auswählen.")
    candidates = identity_details(application_id, path)["candidates"]
    candidate = next((c for c in candidates if c["candidate_index"] == candidate_index), None)
    if candidate is None:
        raise ValueError("Der vorgeschlagene Kunde wurde nicht gefunden.")
    return resolve_identity(application_id, candidate["customer_id"], False, path)


def identity_details(application_id, path=DEFAULT_PATH):
    with open_store(path) as db:
        return identity.request_details(db, application_id)


def change_customer(customer_id, changes, effective, reason, path=DEFAULT_PATH):
    effective = effective_date(effective)
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        previous = identity.version_at(db, customer_id, effective)
        version_id = identity.change(db, customer_id, changes, effective, reason)
        updated = identity.version_at(db, customer_id, effective)
        address = {field: updated[field] for field in endorsements.ADDRESS
                   if previous[field] != updated[field]}
        if address:
            members = identity.members(db, customer_id)
            policies = db.execute(
                f"SELECT id FROM issued_policies WHERE customer_id IN ({','.join('?' for _ in members)})",
                members).fetchall()
            for policy in policies:
                issue = db.execute("""
                    SELECT effective_at, snapshot FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'
                    ORDER BY recorded_at DESC, id DESC LIMIT 1
                """, (policy["id"],)).fetchone()
                if not issue:
                    continue
                start = max(effective, issue["effective_at"])
                end = json.loads(issue["snapshot"]).get("effective_until")
                if end and start >= end:
                    continue
                active = db.execute("""
                    SELECT v.snapshot FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
                    WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from <= ?
                      AND (i.business_valid_to IS NULL OR ? < i.business_valid_to)
                """, (policy["id"], start, start)).fetchone()
                if active and json.loads(active["snapshot"]).get("status") != "revoked":
                    endorsements.add(db, policy["id"], "address", start, address, reason, version_id,
                                     allow_inactive=True)
        return version_id


def change_policy(policy_id, changes, effective, reason, path=DEFAULT_PATH):
    effective = effective_date(effective)
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        return endorsements.add(db, policy_id, "family", effective, changes, reason)


def policy_changes(policy_id, path=DEFAULT_PATH):
    with open_store(path) as db:
        if not db.execute("SELECT 1 FROM issued_policies WHERE id = ?", (policy_id,)).fetchone():
            raise ValueError("Police nicht gefunden.")
        return {
            "changes": [dict(row) for row in db.execute(
                "SELECT * FROM policy_changes WHERE policy_id = ? ORDER BY recorded_at, id", (policy_id,))],
            "evaluations": [dict(row) for row in db.execute("""
                SELECT e.* FROM policy_change_evaluations e JOIN policy_changes c ON c.id = e.change_id
                WHERE c.policy_id = ? ORDER BY e.recorded_at, e.id
            """, (policy_id,))],
            "calculations": [calculations.unpack(row) for row in db.execute("""
                SELECT * FROM policy_premium_calculations WHERE policy_id = ? ORDER BY recorded_at, id
            """, (policy_id,))],
        }


def customer_versions(customer_id, effective=None, known_at=None, path=DEFAULT_PATH):
    if effective is not None:
        effective = effective_date(effective)
    if known_at is not None:
        known_at = recorded_cutoff(known_at)
    with open_store(path) as db:
        if not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
            raise ValueError("Kunde nicht gefunden.")
        versions = [dict(r) for r in db.execute("""
            SELECT i.technical_valid_from, i.technical_valid_to, i.business_valid_from, i.business_valid_to,
                   v.*, r.reason AS change_reason
            FROM customer_time_intervals i JOIN customer_versions v ON v.id = i.version_id
            LEFT JOIN customer_change_reasons r ON r.version_id = v.id
            WHERE i.customer_id = ? ORDER BY i.technical_valid_from, i.business_valid_from
        """, (customer_id,))]
        return {"current": identity.version_at(db, customer_id, effective, known_at), "intervals": versions}


def merge_customers(source, target, reason, path=DEFAULT_PATH):
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError("Eine Begründung mit höchstens 500 Zeichen wird benötigt.")
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        for cid in (source, target):
            if not isinstance(cid, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (cid,)).fetchone():
                raise ValueError("Kunde nicht gefunden.")
        if source == target or identity.canonical(db, source) != source or identity.canonical(db, target) != target:
            raise ValueError("Zwei unterschiedliche, eigenständige Kunden werden benötigt.")
        members = identity.members(db, source) + identity.members(db, target)
        rows = db.execute(f"""
            SELECT a.line_id, a.id AS application_id, i.business_valid_from, i.business_valid_to
            FROM issued_policies p JOIN applications a ON a.id = p.application_id
            JOIN policy_time_intervals i ON i.policy_id = p.id JOIN policy_versions v ON v.id = i.version_id
            WHERE p.customer_id IN ({', '.join('?' for _ in members)})
              AND i.technical_valid_to IS NULL AND json_extract(v.snapshot, '$.status') = 'active'
        """, members).fetchall()
        lines = {}
        for row in rows:
            quote = calculations.latest(db, row["application_id"])["quote"]
            rule = rule_for(quote["product"], quote["version"])
            spans, maximum = lines.get(row["line_id"], ([], rule["maximum"]))
            spans.append((row["business_valid_from"], row["business_valid_to"]))
            lines[row["line_id"]] = (spans, min(maximum, rule["maximum"]))
        for spans, maximum in lines.values():
            if peak_overlap(spans, min(s[0] for s in spans)) > maximum:
                raise ValueError("Die Zusammenführung würde eine Vertragsgrenze verletzen.")
        merge_id, recorded = str(uuid4()), utc_now()
        db.execute("INSERT INTO customer_merges (id, source_id, target_id, reason, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?, ?)",
                   (merge_id, source, target, reason.strip(), recorded, recorded[:10]))
        return merge_id


def reverse_merge(merge_id, reason, path=DEFAULT_PATH):
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError("Eine Begründung mit höchstens 500 Zeichen wird benötigt.")
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM customer_merges WHERE id = ?", (merge_id,)).fetchone():
            raise ValueError("Zusammenführung nicht gefunden.")
        if db.execute("SELECT 1 FROM customer_merge_reversals WHERE merge_id = ?", (merge_id,)).fetchone():
            raise ValueError("Zusammenführung wurde bereits zurückgenommen.")
        recorded = utc_now()
        db.execute("""
            INSERT INTO customer_merge_reversals (merge_id, reason, recorded_at, effective_at) VALUES (?, ?, ?, ?)
        """, (merge_id, reason.strip(), recorded, recorded[:10]))


def merge_history(path=DEFAULT_PATH):
    with open_store(path) as db:
        return [dict(row) for row in db.execute("""
            SELECT m.*, r.recorded_at AS reversed_at, r.reason AS reversal_reason
            FROM customer_merges m LEFT JOIN customer_merge_reversals r ON r.merge_id = m.id
            ORDER BY m.recorded_at DESC
        """)]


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
                     customer=(identity.version_at(db, identity.canonical(db, row["customer_id"]))
                               or {key: row[key] for key in fields}) if row["customer_id"] else None,
                     status="revoked" if row["outcome"] == "revoked" else ("issued" if row["policy_id"] else ("accepted" if row["outcome"] == "eligible" else row["outcome"] or "legacy")),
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


def revoke_application(application_id, reason, path=DEFAULT_PATH):
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        app = db.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
        if not app:
            raise ValueError("Antrag nicht gefunden.")
        data = _application(app, db)
        quote = data["quote"]
        product = product_version(quote["product"], quote["version"])
        terms, catalog = product.termination_terms, product.termination_reasons
        selected = catalog.resolve("withdrawal", reason)
        recorded = utc_now()
        deadline = terms.withdrawal_deadline(app["recorded_at"])
        policy = db.execute("SELECT id FROM issued_policies WHERE application_id = ?", (application_id,)).fetchone()
        last = db.execute("""
            SELECT outcome FROM application_decisions WHERE application_id = ? ORDER BY id DESC LIMIT 1
        """, (application_id,)).fetchone()
        if last and last["outcome"] in ("revoked", "rejected"):
            outcome, message = "rejected", "Der Antrag ist bereits widerrufen oder abgelehnt."
        elif date.fromisoformat(recorded[:10]) > deadline:
            outcome, message = "rejected", "Die produktbezogene Widerrufsfrist ist abgelaufen."
        else:
            outcome, message = "accepted", "Der Antragswiderruf liegt innerhalb der Produktfrist."
        request_id = _termination_request(db, application_id, policy["id"] if policy else None,
                                          "application_withdrawal", recorded, app["effective_at"], deadline,
                                          terms, outcome, message, selected, catalog)
        if outcome == "accepted":
            rule = rule_for(quote["product"], quote["version"])
            _decision(db, application_id, app["effective_at"], app["effective_until"], rule, "revoked",
                      "Neugeschäftsantrag widerrufen.", {"request_id": request_id, "ruleset": terms.version})
            if policy:
                policy_id = policy["id"]
                issue_row = db.execute("""
                    SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'
                    ORDER BY recorded_at DESC, id DESC LIMIT 1
                """, (policy_id,)).fetchone()
                latest = {}
                for row in db.execute("SELECT * FROM policy_versions WHERE policy_id = ? ORDER BY recorded_at, id",
                                      (policy_id,)):
                    latest[row["change_key"]] = row
                for key, row in latest.items():
                    if key != "issue" and row["operation"] == "upsert":
                        db.execute("""
                            INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot, operation)
                            VALUES (?, ?, ?, ?, ?, 'withdraw')
                        """, (policy_id, key, recorded, row["effective_at"], row["snapshot"]))
                snapshot = dict(_reference_calculation(db, json.loads(issue_row["snapshot"])),
                                status="revoked", recorded_at=recorded, revocation_reason=selected.label,
                                revocation_reason_code=selected.code, reason_catalog_version=catalog.version,
                                termination_ruleset=terms.version)
                version_id = db.execute("""
                    INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot)
                    VALUES (?, 'application_revocation', ?, ?, ?)
                """, (policy_id, recorded, issue_row["effective_at"], encode(snapshot))).lastrowid
                _event(db, policy_id, version_id, snapshot, "PolicyApplicationRevoked", "regular", recorded)
                _refresh_intervals(db, policy_id)
        return {"request_id": request_id, "outcome": outcome, "reason": message,
                "deadline": str(deadline), "ruleset": terms.version}


def assign_legacy(application_id, customer, path=DEFAULT_PATH, *, customer_id=None, reason=None):
    if not isinstance(customer, dict) or set(customer) - set(FIELDS):
        raise ValueError("Nicht vorgesehene Kundenangaben.")
    customer = normalize(customer)
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
        if row is None:
            raise ValueError("Antrag nicht gefunden.")
        if row["customer_id"]:
            raise ValueError("Dem Antrag ist bereits ein Kunde zugeordnet.")
        if db.execute("SELECT 1 FROM identity_requests WHERE application_id = ?", (application_id,)).fetchone():
            raise ValueError("Bitte die vorhandene Identitätsprüfung verwenden.")
        app = _application(row, db)
        if customer["postal_code"] != app["inputs"]["postal_code"]:
            raise ValueError("Tarif-PLZ und Anschrift müssen übereinstimmen.")
        rule = rule_for(app["quote"]["product"], app["quote"]["version"])
        matches = identity.candidates(db, customer)
        if customer_id:
            if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
                raise ValueError("Eine Begründung wird benötigt.")
            if not isinstance(customer_id, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
                raise ValueError("Kunde nicht gefunden.")
            customer_id = identity.canonical(db, customer_id)
        else:
            customer_id = customers.get_or_create(db, customer, min(app["effective_at"], utc_now()[:10]))
        policy = db.execute("SELECT id FROM issued_policies WHERE application_id = ?", (application_id,)).fetchone()
        if policy:
            spans = db.execute("""
                SELECT i.business_valid_from, i.business_valid_to FROM policy_time_intervals i
                JOIN policy_versions v ON v.id = i.version_id
                WHERE i.policy_id = ? AND i.technical_valid_to IS NULL
                  AND json_extract(v.snapshot, '$.status') = 'active'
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
        identity.record_request(db, application_id, customer, app["effective_at"], utc_now(), matches)
        identity.record_decision(db, application_id, customer_id, "legacy_assignment",
                                 reason.strip() if reason else "Altzuordnung durch Bearbeitung bestätigt.", app["effective_at"])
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
            raise ValueError("Die Kundenidentität muss zuerst geklärt werden.")
        decision = db.execute("""
            SELECT outcome FROM application_decisions WHERE application_id = ? ORDER BY id DESC LIMIT 1
        """, (application_id,)).fetchone()
        if decision and decision["outcome"] in ("rejected", "revoked"):
            raise ValueError("Der Antrag wurde abgelehnt oder widerrufen.")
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


def cancel(policy_id, effective, path=DEFAULT_PATH, reason=None):
    effective = effective_date(effective)
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        issue_row = db.execute(
            "SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'", (policy_id,)
        ).fetchone()
        if issue_row is None:
            raise ValueError("Police nicht gefunden.")
        if db.execute("SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'application_revocation'",
                      (policy_id,)).fetchone():
            raise ValueError("Der Neugeschäftsantrag wurde widerrufen.")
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
        issue_snapshot = json.loads(issue_row["snapshot"])
        quote = (issue_snapshot.get("quote") or
                 calculations.by_id(db, issue_snapshot["calculation_id"])["quote"])
        product = product_version(quote["product"], quote["version"])
        terms, catalog = product.termination_terms, product.termination_reasons
        selected = catalog.resolve("cancellation", reason)
        deadline = (date.fromisoformat(effective) + timedelta(days=terms.cancellation_backdating_days)
                    if effective < recorded[:10] else
                    date.fromisoformat(effective) - timedelta(days=terms.cancellation_notice_days))
        allowed = terms.cancellation_allowed(recorded, effective)
        message = ("Die produktbezogene Stornofrist ist eingehalten." if allowed else
                   "Das Stornodatum verletzt die produktbezogene Vor- oder Rückdatierungsfrist.")
        application_id = db.execute("SELECT application_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]
        _termination_request(db, application_id, policy_id, "cancellation", recorded, effective, deadline,
                             terms, "accepted" if allowed else "rejected", message, selected, catalog)
        if not allowed:
            db.commit()
            raise ValueError(message)
        snapshot = dict(_reference_calculation(db, json.loads(issue_row["snapshot"])), customer_id=customer_id, status="cancelled",
                        effective_at=effective, recorded_at=recorded, cancellation_reason=selected.label,
                        cancellation_reason_code=selected.code, reason_catalog_version=catalog.version,
                        termination_ruleset=terms.version)
        version_id = db.execute(
            "INSERT INTO policy_versions (policy_id, change_key, recorded_at, effective_at, snapshot) VALUES (?, ?, ?, ?, ?)",
            (policy_id, "cancellation", recorded, effective, encode(snapshot)),
        ).lastrowid
        if db.execute("SELECT 1 FROM policy_changes WHERE policy_id = ?", (policy_id,)).fetchone():
            endorsements.rebuild(db, policy_id, recorded)
        revised = db.execute("""
            SELECT id, snapshot FROM policy_versions WHERE policy_id = ? AND change_key = 'cancellation'
            ORDER BY recorded_at DESC, id DESC LIMIT 1
        """, (policy_id,)).fetchone()
        version_id, snapshot = revised["id"], json.loads(revised["snapshot"])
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
        if db.execute("SELECT 1 FROM policy_changes WHERE policy_id = ?", (policy_id,)).fetchone():
            endorsements.rebuild(db, policy_id, recorded)
        _event(db, policy_id, version_id, snapshot, "PolicyCancellationWithdrawn", "correction", recorded)
        _refresh_intervals(db, policy_id)
        return dict(snapshot, version_id=version_id)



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
            if result.get("policy_calculation_id"):
                with open_store(path) as db:
                    row = db.execute("SELECT * FROM policy_premium_calculations WHERE id = ?",
                                     (result["policy_calculation_id"],)).fetchone()
                    calculation = calculations.unpack(row)
                result.update(inputs=calculation["inputs"], quote=calculation["quote"])
            if all("risk_" + field in result for field in endorsements.RISK):
                result["pricing_inputs"] = result.get("inputs")
                result["inputs"] = {field: result["risk_" + field] for field in endorsements.RISK}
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


def list_policies(customer_id=None, effective=None, path=DEFAULT_PATH):
    effective = effective_date(effective) if effective is not None else utc_now()[:10]
    with open_store(path) as db:
        params = ()
        condition = ""
        if customer_id is not None:
            if not isinstance(customer_id, str) or not db.execute(
                "SELECT 1 FROM customers WHERE id = ?", (customer_id,)
            ).fetchone():
                raise ValueError("Kunde nicht gefunden.")
            members = identity.members(db, customer_id)
            condition = f"WHERE p.customer_id IN ({','.join('?' for _ in members)})"
            params = tuple(members)
        rows = db.execute(f"""
            SELECT p.id, p.customer_id, v.effective_at, v.snapshot FROM issued_policies p
            JOIN policy_versions v ON v.policy_id = p.id AND v.change_key = 'issue'
            {condition} ORDER BY v.effective_at DESC, p.id
        """, params).fetchall()
        names, roots, result = {}, {}, []
        for row in rows:
            if row["customer_id"]:
                cid = row["customer_id"]
                if cid not in roots:
                    roots[cid] = identity.canonical(db, cid)
                root = roots[cid]
                if root not in names:
                    names[root] = identity.version_at(db, root)
            issue = json.loads(row["snapshot"])
            start, end = row["effective_at"], issue.get("effective_until")
            query_day = max(effective, start)
            if end and query_day >= end:
                query_day = (date.fromisoformat(end) - timedelta(days=1)).isoformat()
            interval = db.execute("""
                SELECT i.business_valid_from, i.business_valid_to, v.snapshot
                FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
                WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from <= ?
                  AND (i.business_valid_to IS NULL OR ? < i.business_valid_to)
            """, (row["id"], query_day, query_day)).fetchone()
            if not interval:
                continue
            stand = json.loads(interval["snapshot"])
            if stand.get("policy_calculation_id"):
                calculation = calculations.unpack(db.execute(
                    "SELECT * FROM policy_premium_calculations WHERE id = ?", (stand["policy_calculation_id"],)
                ).fetchone())
            elif "calculation_id" in stand:
                calculation = calculations.by_id(db, stand["calculation_id"])
            else:
                calculation = {"quote": stand.get("quote"), "inputs": stand.get("inputs")}
            inputs = ({f: stand["risk_" + f] for f in endorsements.RISK}
                      if all("risk_" + f in stand for f in endorsements.RISK) else calculation["inputs"])
            status = stand["status"]
            if status == "active":
                status = "scheduled" if effective < start else ("ended" if end and effective >= end else "active")
            root = roots.get(row["customer_id"])
            customer = names.get(root) or {}
            result.append({"id": row["id"], "customer_id": root or row["customer_id"],
                           "customer_name": " ".join(customer.get(f, "") for f in ("first_name", "last_name")).strip(),
                           "effective_at": start, "effective_until": end, "status": status,
                           "quote": calculation["quote"], "inputs": inputs,
                           "business_valid_from": interval["business_valid_from"],
                           "business_valid_to": interval["business_valid_to"]})
    return result


def policy_history(policy_id, path=DEFAULT_PATH):
    with open_store(path) as db:
        return [dict(json.loads(row["snapshot"]), version_id=row["id"], change_key=row["change_key"],
                     operation=row["operation"])
                for row in db.execute(
                    "SELECT * FROM policy_versions WHERE policy_id = ? ORDER BY recorded_at, id", (policy_id,)
                )]
