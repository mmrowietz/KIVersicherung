"""Kundenänderungen und Zusammenführungen."""
import json
from uuid import uuid4

from . import application_calculations as calculations
from . import clock, consequences
from .clock import effective_date, recorded_cutoff
from .store import open_store
from ..modules.customers import identity
from ..modules.customers import repository as customers
from ..modules.customers.privacy import measures
from ..modules.disclosure import journal as disclosures
from ..modules.policies import endorsements, holders, renewals, tariffs
from ..modules.customers.service import birth_dates_conflict
from ..modules.policies.limits import peak_overlap, rule_for


def change_customer(customer_id, changes, effective, reason, path=None, *, actor=None):
    effective = effective_date(effective)
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        measures.require_open(db, customer_id)
        previous = identity.version_at(db, customer_id, effective)
        version_id = identity.change(db, customer_id, changes, effective, reason, actor)
        updated = identity.version_at(db, customer_id, effective)
        address = {field: updated[field] for field in endorsements.ADDRESS
                   if previous[field] != updated[field]}
        if address:
            members = identity.members(db, customer_id)
            for policy_id in holders.ever_held(db, members):
                issue = db.execute("""
                    SELECT effective_at FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'
                    ORDER BY recorded_at DESC, id DESC LIMIT 1
                """, (policy_id,)).fetchone()
                if not issue:
                    continue
                contract_end = renewals.agreed_end(db, policy_id)
                # Der Umzug gilt nur, solange dieser Kunde Versicherungsnehmer ist.
                for span in holders.recorded_spans(db, policy_id, issue["effective_at"], contract_end):
                    start = max(effective, span["from"])
                    if span["customer_id"] not in members or (span["to"] and start >= span["to"]):
                        continue
                    _change_address(db, policy_id, start, address, reason, version_id)
        return version_id


def _change_address(db, policy_id, start, address, reason, version_id):
    active = db.execute("""
        SELECT v.snapshot FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
        WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from <= ?
          AND (i.business_valid_to IS NULL OR ? < i.business_valid_to)
    """, (policy_id, start, start)).fetchone()
    stand = json.loads(active["snapshot"]) if active else {}
    revoked = db.execute("SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'application_revocation'", (policy_id,)).fetchone()
    if active and not revoked and not stand.get("erased"):
        event = tariffs.at(db, policy_id, start).business_events.resolve("address_change", "customer", "change")
        consequences.apply(db, event, consequences.Context(policy_id, clock.utc_now(), {"effective_at": start}, change={
            "values": address, "reason": reason, "customer_version_id": version_id}))


def correct_birth_date(customer_id, birth_date, reason, path=None, *, actor=None):
    """Berichtigt das Geburtsdatum und führt je Vertrag die im Produkt definierten Folgen aus."""
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        measures.require_open(db, customer_id)
        current = identity.version_row(db, customer_id)
        if current is not None and current["birth_date"] == birth_date:
            # Die Regel im Portal hat nur die Kundendaten berichtigt. Jetzt folgen die Verträge, sonst ist nichts zu tun.
            repriced = apply_birth_date(db, customer_id, birth_date, reason, current["id"])
            if repriced:
                return {"version_id": current["id"], "policies": repriced}
        version_id = identity.correct_birth_date(db, customer_id, birth_date, reason, actor)
        return {"version_id": version_id, "policies": apply_birth_date(db, customer_id, birth_date, reason, version_id)}


def apply_birth_date(db, customer_id, birth_date, reason, version_id):
    """Vertragsfolgen eines berichtigten Geburtsdatums. Liefert die geänderten Verträge."""
    members = identity.members(db, customer_id)
    repriced, held = [], holders.ever_held(db, members)
    for row in db.execute(f"""
        SELECT p.id, p.business_valid_from FROM issued_policies p
        WHERE p.id IN ({','.join('?' for _ in held)}) AND NOT EXISTS (
            SELECT 1 FROM policy_versions r WHERE r.policy_id = p.id AND r.change_key = 'application_revocation')
        ORDER BY p.id
    """, held).fetchall():
        # Je Zeitraum dieses Kunden, sofern der Vertrag dort nicht bereits mit diesem Datum rechnet.
        starts = [span["from"] for span in holders.recorded_spans(db, row["id"], row["business_valid_from"])
                  if span["customer_id"] in members
                  and not endorsements.erased_at(db, row["id"], span["from"])
                  and endorsements.used_birth_date(db, row["id"], span["from"]) != birth_date]
        # Ein höherer Beitrag gegen den Willen des Kunden entsteht nur aus einem Fall mit Anhörung (§§ 19, 21 VVG), auch wenn er ohne Folgen endete.
        if not starts or disclosures.governs_birth_date(db, row["id"], birth_date):
            continue
        changed = False
        for start in starts:
            catalog = tariffs.at(db, row["id"], start).business_events
            event = next((e for e in catalog.events("insurer", "change") if e.code == "birth_date_correction"),
                         None) if catalog else None
            if event is None:  # Das Produkt sieht keine Vertragsfolge vor.
                continue
            consequences.apply(db, event, consequences.Context(
                row["id"], clock.utc_now(), {"effective_at": start},
                change={"birth_date": birth_date, "reason": reason, "customer_version_id": version_id}))
            changed = True
        if changed:
            repriced.append(row["id"])
    return repriced


def customer_versions(customer_id, effective=None, known_at=None, path=None):
    if effective is not None:
        effective = effective_date(effective)
    if known_at is not None:
        known_at = recorded_cutoff(known_at)
    with open_store(path) as db:
        if not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
            raise ValueError("Kunde nicht gefunden.")
        measures.require_unrestricted(db, customer_id)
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
            measures.require_open(db, cid)
        if source == target or identity.canonical(db, source) != source or identity.canonical(db, target) != target:
            raise ValueError("Zwei unterschiedliche, eigenständige Kunden werden benötigt.")
        if birth_dates_conflict(*(identity.version_at(db, cid)["birth_date"] for cid in (source, target))):
            raise ValueError("Die Geburtsdaten weichen ab. Bitte zuerst prüfen und berichtigen.")
        held, values = holders.held_by(identity.members(db, source) + identity.members(db, target))
        rows = db.execute(f"""
            SELECT a.line_id, a.id AS application_id, i.business_valid_from, i.business_valid_to
            FROM issued_policies p JOIN applications a ON a.id = p.application_id
            JOIN policy_time_intervals i ON i.policy_id = p.id JOIN policy_versions v ON v.id = i.version_id
            WHERE {held}
              AND i.technical_valid_to IS NULL AND json_extract(v.snapshot, '$.status') = 'active'
        """, values).fetchall()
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
                   (merge_id, source, target, reason.strip(), recorded, clock.business_day(recorded)))
        return merge_id


def reverse_merge(merge_id, reason, path=None):
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError("Eine Begründung mit höchstens 500 Zeichen wird benötigt.")
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        merge = db.execute("SELECT target_id FROM customer_merges WHERE id = ?", (merge_id,)).fetchone()
        if not merge:
            raise ValueError("Zusammenführung nicht gefunden.")
        if db.execute("SELECT 1 FROM customer_merge_reversals WHERE merge_id = ?", (merge_id,)).fetchone():
            raise ValueError("Zusammenführung wurde bereits zurückgenommen.")
        measures.require_open(db, merge["target_id"])
        recorded = clock.utc_now()
        db.execute("""
            INSERT INTO customer_merge_reversals (merge_id, reason, recorded_at, effective_at) VALUES (?, ?, ?, ?)
        """, (merge_id, reason.strip(), recorded, clock.business_day(recorded)))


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
