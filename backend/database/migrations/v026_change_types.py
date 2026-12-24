"""Schlüssel für Änderungen an Vertragsbewegungen und Zeitscheiben. Todesfallmeldungen werden geschlüsselte Änderungsvorgänge."""
import json

from ..temporal import ensure_temporal

TYPES = (
    ("contract_issue", "Vertragsbeginn", "start"),
    ("household_change", "Änderung von Familienstand oder Kindern", "change"),
    ("address_change", "Umzug", "change"),
    ("birth_date_correction", "Berichtigung des Geburtsdatums", "change"),
    ("policyholder_change", "Wechsel des Versicherungsnehmers", "change"),
    ("policyholder_death_continuation", "Fortführung nach Tod des Versicherungsnehmers", "change"),
    ("tariff_change", "Tarifwechsel", "change"),
    ("premium_adjustment", "Beitragsanpassung im Bestand", "change"),
    ("contract_renewal", "Verlängerung eines befristeten Vertrags", "term"),
    ("customer_cancellation", "Kündigung durch den Kunden", "termination"),
    ("special_cancellation", "Sonderkündigung nach Beitragserhöhung", "termination"),
    ("payment_default", "Kündigung wegen Zahlungsverzugs", "termination"),
    ("insurer_ordinary", "Ordentliche Kündigung durch den Versicherer", "termination"),
    ("insurer_after_claim", "Kündigung durch den Versicherer nach einem Schaden", "termination"),
    ("policyholder_death", "Tod des Versicherungsnehmers", "termination"),
    ("application_withdrawal", "Widerruf des Antrags", "termination"),
    ("cancellation_withdrawal", "Rücknahme einer Kündigung", "reversal"),
    ("policyholder_death_retraction", "Rücknahme einer Todesfallmeldung", "reversal"),
    ("legacy_change", "Änderung ohne überlieferten Anlass", "unknown"),
)
KINDS = {"family": "household_change", "address": "address_change", "birth_date": "birth_date_correction",
         "holder": "policyholder_change", "tariff": "tariff_change", "adjustment": "premium_adjustment",
         "renewal": "contract_renewal"}
KEYED = ("policy_changes", "policy_versions", "policy_time_intervals")
CONTACT = ("first_name", "last_name", "street", "house_number", "postal_code", "city")


def _has_table(db, name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)).fetchone() is not None


def _move_death_reports(db):
    if not _has_table(db, "customer_death_reports"):
        return
    contact = ", ".join("contact_" + name for name in CONTACT)
    db.execute(f"""INSERT INTO change_cases (id, change_code, customer_id, reason, {contact}, recorded_by, recorded_at, effective_at)
        SELECT id, 'policyholder_death', customer_id, evidence, {contact}, recorded_by, recorded_at, date_of_death
        FROM customer_death_reports ORDER BY id""")
    db.execute("""INSERT INTO change_cases (change_code, customer_id, reason, reverses_id, recorded_by, recorded_at, effective_at)
        SELECT 'policyholder_death_retraction', r.customer_id, x.reason, r.id, x.recorded_by, x.recorded_at, x.effective_at
        FROM customer_death_retractions x JOIN customer_death_reports r ON r.id = x.report_id ORDER BY x.id""")
    db.execute("""INSERT INTO change_effects (case_id, effect, policy_id, ruleset, previous_version_id, change_id, recorded_at, effective_at)
        SELECT report_id, outcome, policy_id, ruleset, previous_version_id, change_id, recorded_at, effective_at
        FROM customer_death_contracts ORDER BY id""")
    db.execute("""INSERT INTO change_effects (case_id, effect, policy_id, recorded_at, effective_at)
        SELECT report_id, measure, policy_id, recorded_at, effective_at FROM customer_death_measures ORDER BY id""")
    for name in ("measures", "contracts", "retractions", "reports"):
        db.execute("DROP TABLE customer_death_" + name)


def _cancellation_code(snapshot):
    code, origin = snapshot.get("cancellation_reason_code"), snapshot.get("cancelled_by")
    if origin == "death":
        return "policyholder_death"
    if origin == "insurer":
        return code if code in ("payment_default", "insurer_ordinary", "insurer_after_claim") else "legacy_change"
    return "special_cancellation" if code == "special_cancellation" else "customer_cancellation"


def _cause(rows, changes, retracted):
    """Anlass einer Bewegung. ``rows`` sind alle Vertragsstände, die zum selben Zeitpunkt entstanden sind."""
    keys = {row["change_key"]: row for row in rows}
    policy_id, recorded = rows[0]["policy_id"], rows[0]["recorded_at"]
    if "application_revocation" in keys:
        return "application_withdrawal"
    if (policy_id, recorded) in retracted:
        return "policyholder_death_retraction"
    if (policy_id, recorded) in changes:
        return changes[policy_id, recorded]
    cancellation = keys.get("cancellation")
    if cancellation:
        if cancellation["operation"] == "withdraw":
            return "cancellation_withdrawal"
        return _cancellation_code(json.loads(cancellation["snapshot"]))
    return "contract_issue" if "issue" in keys else "legacy_change"


def _fill_codes(db):
    for kind, code in KINDS.items():
        db.execute("UPDATE policy_changes SET change_code = ? WHERE kind = ? AND change_code IS NULL", (code, kind))
    db.execute("""UPDATE policy_changes SET change_code = 'policyholder_death_continuation'
        WHERE change_code = 'policyholder_change' AND id IN (SELECT change_id FROM change_effects WHERE effect = 'transferred')""")
    db.execute("UPDATE policy_changes SET change_code = 'legacy_change' WHERE change_code IS NULL")
    changes = {(row[0], row[1]): row[2] for row in db.execute("SELECT policy_id, recorded_at, change_code FROM policy_changes")}
    retracted = {tuple(row) for row in db.execute("""
        SELECT e.policy_id, x.recorded_at FROM change_cases x JOIN change_effects e ON e.case_id = x.reverses_id
        WHERE e.effect IN ('ended', 'transferred')""")}
    batches = {}
    for row in db.execute("""SELECT id, policy_id, change_key, recorded_at, operation, snapshot FROM policy_versions
                             WHERE change_code IS NULL ORDER BY id"""):
        batches.setdefault((row[1], row[3]), []).append(dict(zip(
            ("id", "policy_id", "change_key", "recorded_at", "operation", "snapshot"), row)))
    for rows in batches.values():
        code = _cause(rows, changes, retracted)
        db.executemany("UPDATE policy_versions SET change_code = ? WHERE id = ?", [(code, row["id"]) for row in rows])
    # Eine Zeitscheibe entsteht zu dem Zeitpunkt, an dem die Bewegung erfasst wurde.
    db.execute("""UPDATE policy_time_intervals AS i SET change_code = COALESCE((
            SELECT v.change_code FROM policy_versions v
            WHERE v.policy_id = i.policy_id AND v.recorded_at = i.technical_valid_from ORDER BY v.id DESC LIMIT 1), 'legacy_change')
        WHERE change_code IS NULL""")


def apply(db):
    contact = ", ".join(f"contact_{name} TEXT" for name in CONTACT)
    db.executescript(f"""
        CREATE TABLE IF NOT EXISTS change_types (
            code TEXT PRIMARY KEY, label TEXT NOT NULL, category TEXT NOT NULL CHECK (category IN
                ('start', 'change', 'term', 'termination', 'reversal', 'unknown')),
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS change_cases (
            id INTEGER PRIMARY KEY, change_code TEXT NOT NULL REFERENCES change_types(code),
            customer_id TEXT NOT NULL REFERENCES customers(id), reason TEXT NOT NULL, {contact},
            reverses_id INTEGER UNIQUE REFERENCES change_cases(id),
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((change_code = 'policyholder_death_retraction') = (reverses_id IS NOT NULL)),
            CHECK ((change_code = 'policyholder_death') = ({' AND '.join(f'contact_{name} IS NOT NULL' for name in CONTACT)}))
        );
        CREATE INDEX IF NOT EXISTS change_cases_customer ON change_cases(customer_id, change_code);
        CREATE TABLE IF NOT EXISTS change_effects (
            id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES change_cases(id),
            effect TEXT NOT NULL CHECK (effect IN ('ended', 'transferred', 'closed', 'dunning', 'mandate', 'portal')),
            policy_id TEXT REFERENCES issued_policies(id), ruleset TEXT,
            previous_version_id INTEGER REFERENCES policy_versions(id), change_id TEXT REFERENCES policy_changes(id),
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            CHECK ((effect = 'portal') = (policy_id IS NULL)), CHECK ((effect = 'transferred') = (change_id IS NOT NULL)),
            CHECK ((effect IN ('ended', 'transferred', 'closed')) = (ruleset IS NOT NULL))
        );
        CREATE UNIQUE INDEX IF NOT EXISTS change_effects_once ON change_effects(case_id, effect, COALESCE(policy_id, ''));
        CREATE UNIQUE INDEX IF NOT EXISTS change_effects_outcome ON change_effects(case_id, policy_id)
            WHERE effect IN ('ended', 'transferred', 'closed');
    """)
    ensure_temporal(db, ("change_types", "change_cases", "change_effects"))
    db.executemany("""INSERT OR IGNORE INTO change_types (code, label, category, recorded_at, effective_at)
        VALUES (?, ?, ?, strftime('%Y-%m-%dT%H:%M:%f', 'now') || '000+00:00', '2026-01-01')""", TYPES)
    for name in KEYED:
        if "change_code" not in {row[1] for row in db.execute(f"PRAGMA table_info({name})")}:
            db.execute(f"ALTER TABLE {name} ADD COLUMN change_code TEXT REFERENCES change_types(code)")
    _move_death_reports(db)
    _fill_codes(db)
    for name in KEYED:
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS {name}_needs_change_code BEFORE INSERT ON {name} WHEN NEW.change_code IS NULL
            BEGIN SELECT RAISE(ABORT, 'Change code is required'); END""")
        db.execute(f"""CREATE TRIGGER IF NOT EXISTS {name}_keeps_change_code BEFORE UPDATE OF change_code ON {name}
            BEGIN SELECT RAISE(ABORT, 'Change code is final'); END""")
    db.execute("CREATE INDEX IF NOT EXISTS policy_versions_change_code ON policy_versions(change_code)")
