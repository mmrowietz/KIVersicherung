"""Historisierte Kundenmerkmale und dokumentierte Identitätsentscheidungen."""
import json
from datetime import date, datetime, timezone
from itertools import groupby
from uuid import uuid4

from .service import FIELDS, VERSION_FIELDS, birth_dates_conflict, identity_parts, normalize
from ...database.clock import today
from ...database.intervals import project_intervals
from ...database.temporal import ensure_temporal, utc_now


# Texte, die eine Regel schreibt. Sie nennen keine andere Person.
ADOPTED = "Aus dem Neuantrag übernommen."
SELF_LINKED = "Der Kunde hat sich im Portal angemeldet und den Code zum Vertrag eingegeben."
RULE_TEXTS = (ADOPTED, SELF_LINKED, "Aus den vorhandenen Anträgen übernommen.")


def ensure_birth_date(db):
    for table in ("customer_versions", "identity_requests"):
        if "birth_date" not in {row[1] for row in db.execute(f"PRAGMA table_info({table})")}:
            db.execute(f"ALTER TABLE {table} ADD COLUMN birth_date TEXT")


def initialize(db):
    fields = ", ".join(field + " TEXT NOT NULL" for field in FIELDS)
    db.executescript(f"""
        CREATE TABLE IF NOT EXISTS customer_versions (
            id INTEGER PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
            change_key TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            operation TEXT NOT NULL DEFAULT 'upsert', {fields}
        );
        CREATE TABLE IF NOT EXISTS customer_time_intervals (
            id INTEGER PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
            version_id INTEGER NOT NULL REFERENCES customer_versions(id),
            technical_valid_from TEXT NOT NULL, technical_valid_to TEXT,
            business_valid_from TEXT NOT NULL, business_valid_to TEXT
        );
        CREATE TABLE IF NOT EXISTS identity_requests (
            application_id TEXT PRIMARY KEY REFERENCES applications(id), recorded_at TEXT NOT NULL,
            effective_at TEXT NOT NULL, {fields}
        );
        CREATE TABLE IF NOT EXISTS identity_candidates (
            application_id TEXT NOT NULL REFERENCES identity_requests(application_id),
            customer_id TEXT NOT NULL REFERENCES customers(id), match_kind TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, PRIMARY KEY(application_id, customer_id)
        );
        CREATE TABLE IF NOT EXISTS identity_decisions (
            id INTEGER PRIMARY KEY, application_id TEXT NOT NULL REFERENCES identity_requests(application_id),
            customer_id TEXT REFERENCES customers(id), outcome TEXT NOT NULL, reason TEXT NOT NULL,
            ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS customer_merges (
            id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES customers(id),
            target_id TEXT NOT NULL REFERENCES customers(id), reason TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS customer_merge_reversals (
            id INTEGER PRIMARY KEY, merge_id TEXT NOT NULL UNIQUE REFERENCES customer_merges(id),
            reason TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS customer_change_reasons (
            id INTEGER PRIMARY KEY, version_id INTEGER NOT NULL UNIQUE REFERENCES customer_versions(id),
            reason TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
    """)
    # Die Übernahme von Altbeständen schreibt bereits mit dem aktuellen Spaltensatz.
    ensure_birth_date(db)
    ensure_temporal(db, ("customer_versions", "identity_requests", "identity_candidates",
                         "identity_decisions", "customer_merges", "customer_merge_reversals", "customer_change_reasons"))
    missing = db.execute("""
            SELECT * FROM customers c WHERE NOT EXISTS
            (SELECT 1 FROM customer_versions v WHERE v.customer_id = c.id)
    """).fetchall()
    if missing:
        with db:
            db.execute("BEGIN IMMEDIATE")
            for row in missing:
                exists = db.execute("SELECT 1 FROM customer_versions WHERE customer_id = ?", (row["id"],)).fetchone()
                if not exists:  # Altbestand: Der Tag folgt wie bei allen Migrationen dem Wortlaut des Zeitstempels.
                    add_version(db, row["id"], dict(row), row["recorded_at"][:10], recorded=row["recorded_at"])


def add_version(db, customer_id, customer, effective, recorded=None, change_key=None):
    recorded = recorded or utc_now()
    change_key = change_key or str(uuid4())
    fields = ", ".join(VERSION_FIELDS)
    version_id = db.execute(f"""
        INSERT INTO customer_versions (customer_id, change_key, recorded_at, effective_at, {fields})
        VALUES (?, ?, ?, ?, {', '.join('?' for _ in VERSION_FIELDS)})
    """, (customer_id, change_key, recorded, effective, *(customer.get(f) for f in VERSION_FIELDS))).lastrowid
    db.execute("""
        UPDATE customer_versions SET technical_valid_to = ?
        WHERE customer_id = ? AND change_key = ? AND id <> ? AND technical_valid_to IS NULL
    """, (recorded, customer_id, change_key, version_id))
    rows = db.execute("SELECT * FROM customer_versions WHERE customer_id = ? ORDER BY recorded_at, id",
                      (customer_id,)).fetchall()
    projected = []
    for row in rows:
        item = dict(row)
        item["snapshot"] = json.dumps({f: row[f] for f in VERSION_FIELDS})
        projected.append(item)
    intervals = project_intervals(projected)
    db.execute("DELETE FROM customer_time_intervals WHERE customer_id = ?", (customer_id,))
    db.executemany("""
        INSERT INTO customer_time_intervals
        (customer_id, version_id, technical_valid_from, technical_valid_to, business_valid_from, business_valid_to)
        VALUES (?, ?, ?, ?, ?, ?)
    """, [(customer_id, i["version_id"], i["technical_valid_from"], i["technical_valid_to"],
           i["business_valid_from"], i["business_valid_to"]) for i in intervals])
    return version_id


def canonical(db, customer_id):
    seen = set()
    while customer_id not in seen:
        seen.add(customer_id)
        row = db.execute("""
            SELECT m.target_id FROM customer_merges m
            LEFT JOIN customer_merge_reversals r ON r.merge_id = m.id
            WHERE m.source_id = ? AND r.id IS NULL ORDER BY m.recorded_at DESC LIMIT 1
        """, (customer_id,)).fetchone()
        if not row:
            return customer_id
        customer_id = row["target_id"]
    raise ValueError("Zyklische Kundenzuordnung.")


def members(db, customer_id):
    root = canonical(db, customer_id)
    return [row["id"] for row in db.execute("SELECT id FROM customers") if canonical(db, row["id"]) == root]


def planned_changes(db, customer_id, fields, start, end):
    """Ab ``start`` und vor ``end`` wirksame Änderungen dieser Merkmale als ``(Datum, neue Werte, Kundenversion)``."""
    rows = db.execute("""
        SELECT i.business_valid_from AS day, v.* FROM customer_time_intervals i JOIN customer_versions v ON v.id = i.version_id
        WHERE i.customer_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from < ? ORDER BY i.business_valid_from
    """, (customer_id, end)).fetchall()
    changes = [(new["day"], {field: new[field] for field in fields if new[field] != old[field]}, new["id"])
               for old, new in zip(rows, rows[1:]) if new["day"] >= start]
    return [change for change in changes if change[1]]


def version_row(db, customer_id, effective=None, known_at=None):
    """Geltende Fassung samt ihrer Kennung."""
    effective = effective or today()
    try:
        stamp = datetime.fromisoformat(known_at or utc_now())
        if stamp.tzinfo is None or date.fromisoformat(effective).isoformat() != effective:
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError("Gültigkeitsdatum oder Kenntniszeitpunkt ist ungültig.") from None
    cutoff = stamp.astimezone(timezone.utc).isoformat(timespec="microseconds")
    return db.execute("""
        SELECT v.* FROM customer_time_intervals i JOIN customer_versions v ON v.id = i.version_id
        WHERE i.customer_id = ? AND i.technical_valid_from <= ?
          AND (i.technical_valid_to IS NULL OR ? < i.technical_valid_to)
          AND i.business_valid_from <= ? AND (i.business_valid_to IS NULL OR ? < i.business_valid_to)
    """, (customer_id, cutoff, cutoff, effective, effective)).fetchone()


def version_at(db, customer_id, effective=None, known_at=None):
    row = version_row(db, customer_id, effective, known_at)
    return {f: row[f] for f in VERSION_FIELDS} if row else None


def known_birth_dates(db, customer_id):
    """Geburtsdatum des Kunden. Fehlt es, zählen alle in seinen Anträgen genannten Daten."""
    current = version_at(db, customer_id)
    if current and current["birth_date"]:
        return {current["birth_date"]}
    group = members(db, customer_id)
    return {row[0] for row in db.execute(f"""
        SELECT DISTINCT c.birth_date FROM applications a JOIN application_calculations c ON c.application_id = a.id
        WHERE a.customer_id IN ({', '.join('?' for _ in group)}) AND c.birth_date IS NOT NULL
    """, group)}


def candidates(db, customer):
    """Mögliche Bestandskunden. ``conflict`` ist ein Volltreffer mit abweichendem Geburtsdatum."""
    wanted = dict(zip(FIELDS, identity_parts(customer)))
    found = {}
    for row in db.execute("SELECT * FROM customer_versions ORDER BY recorded_at DESC, id DESC"):
        values = dict(zip(FIELDS, identity_parts(row)))
        if values == wanted:
            root = canonical(db, row["customer_id"])
            current = version_at(db, root)
            if any(birth_dates_conflict(known, customer.get("birth_date")) for known in known_birth_dates(db, root)):
                kind = "conflict"
            else:
                kind = "exact" if current and dict(zip(FIELDS, identity_parts(current))) == wanted else "historical"
        elif values["email"] == wanted["email"] or all(
            values[f] == wanted[f] for f in ("street", "house_number", "postal_code", "city")
        ) or (
            values["first_name"] == wanted["first_name"] and values["last_name"] == wanted["last_name"]
        ):
            kind = "partial"
        else:
            continue
        customer_id = canonical(db, row["customer_id"])
        priority = {"partial": 0, "conflict": 1, "historical": 2, "exact": 3}
        if customer_id not in found or priority[kind] > priority[found[customer_id]]:
            found[customer_id] = kind
    return found


def record_request(db, application_id, customer, effective, recorded, matches):
    fields = ", ".join(VERSION_FIELDS)
    db.execute(f"""
        INSERT INTO identity_requests (application_id, recorded_at, effective_at, {fields})
        VALUES (?, ?, ?, {', '.join('?' for _ in VERSION_FIELDS)})
    """, (application_id, recorded, effective, *(customer.get(f) for f in VERSION_FIELDS)))
    db.executemany("""
        INSERT INTO identity_candidates (application_id, customer_id, match_kind, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?)
    """, [(application_id, cid, kind, recorded, effective) for cid, kind in matches.items()])


def record_decision(db, application_id, customer_id, outcome, reason, effective, ruleset="identity-v2"):
    db.execute("""
        INSERT INTO identity_decisions (application_id, customer_id, outcome, reason, ruleset, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (application_id, customer_id, outcome, reason, ruleset, utc_now(), effective))


def request_details(db, application_id):
    request = db.execute("SELECT * FROM identity_requests WHERE application_id = ?", (application_id,)).fetchone()
    if not request:
        raise ValueError("Identitätsprüfung nicht gefunden.")
    matches = db.execute("""
        SELECT c.customer_id, c.match_kind FROM identity_candidates c WHERE c.application_id = ?
        ORDER BY c.customer_id
    """, (application_id,)).fetchall()
    result, day = [], today()
    for index, match in enumerate(matches):
        version = db.execute("""
            SELECT v.* FROM customer_time_intervals i JOIN customer_versions v ON v.id = i.version_id
            WHERE i.customer_id = ? AND i.technical_valid_to IS NULL
              AND i.business_valid_from <= ? AND (i.business_valid_to IS NULL OR ? < i.business_valid_to)
            ORDER BY i.business_valid_from DESC LIMIT 1
        """, (match["customer_id"], day, day)).fetchone()
        if version:
            result.append({"candidate_index": index, "customer_id": match["customer_id"], "match_kind": match["match_kind"],
                           **{f: version[f] for f in VERSION_FIELDS}})
    decisions = [dict(r) for r in db.execute(
        "SELECT * FROM identity_decisions WHERE application_id = ? ORDER BY id", (application_id,))]
    return {"submitted": {f: request[f] for f in VERSION_FIELDS}, "candidates": result, "decisions": decisions}


def _change_target(db, customer_id, reason):
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError("Eine Begründung wird benötigt.")
    if not isinstance(customer_id, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
        raise ValueError("Kunde nicht gefunden.")
    if canonical(db, customer_id) != customer_id:
        raise ValueError("Bitte den zusammengeführten Zielkunden verwenden.")


def change(db, customer_id, customer, effective, reason, actor=None):
    _change_target(db, customer_id, reason)
    previous = version_at(db, customer_id, effective)
    if not previous:
        raise ValueError("Für dieses Datum besteht noch keine Kundenversion.")
    if not isinstance(customer, dict) or set(customer) - set(FIELDS):
        raise ValueError("Unbekannte Kundenmerkmale.")
    updated = normalize(dict(previous, **customer))
    if updated == previous:
        raise ValueError("Die Kundenmerkmale sind unverändert.")
    if any(cid != customer_id and kind == "exact" for cid, kind in candidates(db, updated).items()):
        raise ValueError("Diese Merkmale gehören bereits zu einem anderen Kunden. Bitte Zuordnung prüfen.")
    return _revise(db, customer_id, previous, updated, effective, reason.strip(), utc_now(), actor)


def _revise(db, customer_id, previous, updated, effective, reason, recorded, actor=None):
    # Spätere Änderungen behalten ihre eigenen Änderungen. Geerbte Werte
    # werden durch eine rückwirkende Erfassung fortgeschrieben.
    future = db.execute("""
        WITH latest AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY change_key ORDER BY recorded_at DESC, id DESC) AS rank
            FROM customer_versions WHERE customer_id = ?
        )
        SELECT * FROM latest WHERE rank = 1 AND effective_at > ?
        ORDER BY effective_at, recorded_at, id
    """, (customer_id, effective)).fetchall()
    timeline = {row["effective_at"]: row for row in future}
    version_id = add_version(db, customer_id, updated, effective, recorded)
    _reason(db, version_id, reason, recorded, effective, actor)
    original, propagated = previous, updated
    for day, row in sorted(timeline.items()):
        next_original = {f: row[f] for f in VERSION_FIELDS}
        next_values = {f: next_original[f] if next_original[f] != original[f] else propagated[f] for f in VERSION_FIELDS}
        if next_values != next_original:
            revision = add_version(db, customer_id, next_values, day, recorded, row["change_key"])
            _reason(db, revision, "Fortschreibung einer früher wirksamen Änderung: " + reason, recorded, day, actor)
        original, propagated = next_original, next_values
    return version_id


def _reason(db, version_id, reason, recorded, effective, actor):
    # Vor v051 fehlt die Spalte noch, die Übernahme von Altbeständen läuft dann ohne Angabe des Erfassers.
    values = {"version_id": version_id, "reason": reason, "recorded_at": recorded, "effective_at": effective, **({"recorded_by": actor} if actor else {})}
    db.execute(f"INSERT INTO customer_change_reasons ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))


def set_birth_date(db, customer_id, birth_date, reason, recorded, actor=None):
    """Das Geburtsdatum hängt nicht vom Datum ab und gilt deshalb ab der ersten Kundenversion."""
    first = db.execute("SELECT MIN(effective_at) FROM customer_versions WHERE customer_id = ?", (customer_id,)).fetchone()[0]
    previous = {f: row[f] for f in VERSION_FIELDS} if (row := db.execute("""
        SELECT v.* FROM customer_time_intervals i JOIN customer_versions v ON v.id = i.version_id
        WHERE i.customer_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from = ?
    """, (customer_id, first)).fetchone()) else None
    if previous is None or previous["birth_date"] == birth_date:
        return None
    return _revise(db, customer_id, previous, dict(previous, birth_date=birth_date), first, reason, recorded, actor)


def adopt_birth_date(db, customer_id, birth_date):
    """Ergänzt ein fehlendes Geburtsdatum aus dem Antrag und lehnt ein abweichendes ab."""
    customer_id = canonical(db, customer_id)
    current = version_at(db, customer_id)
    if not birth_date or current is None:
        return
    if birth_dates_conflict(current["birth_date"], birth_date):
        raise ValueError("Das Geburtsdatum im Antrag weicht vom Kunden ab. Bitte zuerst berichtigen oder einen "
                         "eigenständigen Kunden anlegen.")
    if known_birth_dates(db, customer_id) <= {birth_date}:  # Widersprüchliche Altwerte klärt nur eine Berichtigung.
        set_birth_date(db, customer_id, birth_date, ADOPTED, utc_now())


def correct_birth_date(db, customer_id, birth_date, reason, actor=None):
    _change_target(db, customer_id, reason)
    current = version_at(db, customer_id)
    updated = normalize(dict(current, birth_date=birth_date or ""))
    if updated["birth_date"] == current["birth_date"]:
        raise ValueError("Das Geburtsdatum ist unverändert.")
    # Eine dadurch sichtbare Dublette wird nicht abgelehnt, sie lässt sich danach zusammenführen.
    return set_birth_date(db, customer_id, updated["birth_date"], reason.strip(), utc_now(), actor)
