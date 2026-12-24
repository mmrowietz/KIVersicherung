"""Kundenänderungen und Zusammenführungen."""
import json
from uuid import uuid4

from . import application_calculations as calculations
from . import clock, consequences, settlement
from .clock import effective_date, recorded_cutoff
from .store import open_store
from ..modules.customers import identity
from ..modules.customers import repository as customers
from ..modules.policies import endorsements
from ..modules.customers.service import birth_dates_conflict
from ..modules.policies.limits import peak_overlap, rule_for
from ..modules.products.catalog import product_version


def change_customer(customer_id, changes, effective, reason, path=None):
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
                    result = endorsements.add(db, policy["id"], "address", start, address, reason, version_id,
                                              allow_inactive=True)
                    settlement.after_change(db, policy["id"], result["recorded_at"])
        return version_id


def correct_birth_date(customer_id, birth_date, reason, path=None):
    """Berichtigt das Geburtsdatum und führt je Vertrag die im Produkt definierten Folgen aus."""
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        version_id = identity.correct_birth_date(db, customer_id, birth_date, reason)
        members = identity.members(db, customer_id)
        repriced = []
        for row in db.execute(f"""
            SELECT p.id, p.application_id FROM issued_policies p
            WHERE p.customer_id IN ({','.join('?' for _ in members)}) AND NOT EXISTS (
                SELECT 1 FROM policy_versions r WHERE r.policy_id = p.id AND r.change_key = 'application_revocation')
            ORDER BY p.id
        """, members).fetchall():
            start, known = endorsements.birth_date_basis(db, row["id"])
            if known == birth_date:  # Der Vertrag rechnet bereits mit diesem Datum.
                continue
            quote = calculations.latest(db, row["application_id"])["quote"]
            catalog = product_version(quote["product"], quote["version"]).business_events
            event = next((e for e in catalog.events("insurer", "change") if e.code == "birth_date_correction"),
                         None) if catalog else None
            if event is None:  # Das Produkt sieht keine Vertragsfolge vor.
                continue
            consequences.apply(db, event, consequences.Context(
                row["id"], clock.utc_now(), {"effective_at": start},
                change={"birth_date": birth_date, "reason": reason, "customer_version_id": version_id}))
            repriced.append(row["id"])
        return {"version_id": version_id, "policies": repriced}


def customer_versions(customer_id, effective=None, known_at=None, path=None):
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


def merge_customers(source, target, reason, path=None):
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError("Eine Begründung mit höchstens 500 Zeichen wird benötigt.")
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        for cid in (source, target):
            if not isinstance(cid, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (cid,)).fetchone():
                raise ValueError("Kunde nicht gefunden.")
        if source == target or identity.canonical(db, source) != source or identity.canonical(db, target) != target:
            raise ValueError("Zwei unterschiedliche, eigenständige Kunden werden benötigt.")
        if birth_dates_conflict(*(identity.version_at(db, cid)["birth_date"] for cid in (source, target))):
            raise ValueError("Die Geburtsdaten weichen ab. Bitte zuerst prüfen und berichtigen.")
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
        merge_id, recorded = str(uuid4()), clock.utc_now()
        db.execute("INSERT INTO customer_merges (id, source_id, target_id, reason, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?, ?)",
                   (merge_id, source, target, reason.strip(), recorded, recorded[:10]))
        return merge_id


def reverse_merge(merge_id, reason, path=None):
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError("Eine Begründung mit höchstens 500 Zeichen wird benötigt.")
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM customer_merges WHERE id = ?", (merge_id,)).fetchone():
            raise ValueError("Zusammenführung nicht gefunden.")
        if db.execute("SELECT 1 FROM customer_merge_reversals WHERE merge_id = ?", (merge_id,)).fetchone():
            raise ValueError("Zusammenführung wurde bereits zurückgenommen.")
        recorded = clock.utc_now()
        db.execute("""
            INSERT INTO customer_merge_reversals (merge_id, reason, recorded_at, effective_at) VALUES (?, ?, ?, ?)
        """, (merge_id, reason.strip(), recorded, recorded[:10]))


def merge_history(path=None):
    with open_store(path) as db:
        return [dict(row) for row in db.execute("""
            SELECT m.*, r.recorded_at AS reversed_at, r.reason AS reversal_reason
            FROM customer_merges m LEFT JOIN customer_merge_reversals r ON r.merge_id = m.id
            ORDER BY m.recorded_at DESC
        """)]


def own_customer(customer_id, path=None):
    """Aktueller Datensatz des Kunden hinter einem Konto."""
    with open_store(path) as db:
        root = identity.canonical(db, customer_id)
        return next((c for c in customers.list_customers(db) if c["id"] == root), None)
