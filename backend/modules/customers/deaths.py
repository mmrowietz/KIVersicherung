"""Todesfallmeldungen zu Kunden und ihre Maßnahmen.

Eine Maßnahme gilt, solange ihre Meldung nicht zurückgenommen ist. Während einer Meldung sind Zusammenführungen
gesperrt. Deshalb steht sie immer am führenden Datensatz des Kunden.
"""
from . import identity
from .service import ADDRESS_FIELDS

_ACTIVE = "NOT EXISTS (SELECT 1 FROM customer_death_retractions x WHERE x.report_id = r.id)"


def active(db, customer_id):
    """Geltende Meldung oder ``None``."""
    if not customer_id:
        return None
    row = db.execute(f"SELECT r.* FROM customer_death_reports r WHERE r.customer_id = ? AND {_ACTIVE}",
                     (identity.canonical(db, customer_id),)).fetchone()
    return dict(row) if row else None


def active_dates(db):
    """Todestag je Kunde mit geltender Meldung."""
    return {row["customer_id"]: row["date_of_death"] for row in db.execute(
        f"SELECT r.customer_id, r.date_of_death FROM customer_death_reports r WHERE {_ACTIVE}")}


def require_none(db, customer_id):
    if active(db, customer_id):
        raise ValueError("Für diesen Kunden liegt eine Todesfallmeldung vor. Der Vorgang ist deshalb gesperrt.")


def record(db, customer_id, date_of_death, evidence, contact, actor, recorded):
    values = {"customer_id": customer_id, "date_of_death": date_of_death, "evidence": evidence,
              **{"contact_" + field: contact[field] for field in ADDRESS_FIELDS},
              "recorded_by": actor, "recorded_at": recorded, "effective_at": date_of_death}
    return dict(values, id=_insert(db, "customer_death_reports", values))


def retract(db, report_id, reason, actor, recorded):
    _insert(db, "customer_death_retractions", {
        "report_id": report_id, "reason": reason, "recorded_by": actor, "recorded_at": recorded,
        "effective_at": recorded[:10]})


def record_contract(db, report_id, policy_id, outcome, ruleset, effective, recorded, previous_version_id=None,
                    change_id=None):
    _insert(db, "customer_death_contracts", {
        "report_id": report_id, "policy_id": policy_id, "outcome": outcome, "ruleset": ruleset,
        "previous_version_id": previous_version_id, "change_id": change_id, "recorded_at": recorded,
        "effective_at": effective})


def restrict(db, report_id, measure, recorded, policy_id=None):
    """Ergänzt eine Maßnahme, je Meldung und Vertrag höchstens einmal."""
    if not db.execute("SELECT 1 FROM customer_death_measures WHERE report_id = ? AND measure = ? AND policy_id IS ?",
                      (report_id, measure, policy_id)).fetchone():
        _insert(db, "customer_death_measures", {
            "report_id": report_id, "measure": measure, "policy_id": policy_id, "recorded_at": recorded,
            "effective_at": recorded[:10]})


def restricted_since(db, measure, customer_id, policy_id=None):
    """Tag, seit dem die Maßnahme gilt, sonst ``None``."""
    report = active(db, customer_id)
    row = report and db.execute(
        "SELECT effective_at FROM customer_death_measures WHERE report_id = ? AND measure = ? AND policy_id IS ?",
        (report["id"], measure, policy_id)).fetchone()
    return row[0] if row else None


def contracts(db, report_id):
    return [dict(row) for row in db.execute("""
        SELECT policy_id, outcome, ruleset, previous_version_id, change_id, effective_at
        FROM customer_death_contracts WHERE report_id = ? ORDER BY id
    """, (report_id,))]


def history(db, customer_id):
    """Alle Meldungen eines Kunden mit Rücknahme und Ergebnis je Vertrag."""
    rows = db.execute("""
        SELECT r.*, x.reason AS retraction_reason, x.recorded_by AS retracted_by, x.recorded_at AS retracted_at
        FROM customer_death_reports r LEFT JOIN customer_death_retractions x ON x.report_id = r.id
        WHERE r.customer_id = ? ORDER BY r.id
    """, (customer_id,)).fetchall()
    return [{"id": row["id"], "date_of_death": row["date_of_death"], "evidence": row["evidence"],
             "contact": {field: row["contact_" + field] for field in ADDRESS_FIELDS},
             "recorded_by": row["recorded_by"], "recorded_at": row["recorded_at"],
             "retraction": {"reason": row["retraction_reason"], "recorded_by": row["retracted_by"],
                            "recorded_at": row["retracted_at"]} if row["retracted_at"] else None,
             "contracts": [{key: item[key] for key in ("policy_id", "outcome", "effective_at")}
                           for item in contracts(db, row["id"])]} for row in rows]


def _insert(db, table, values):
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
                      tuple(values.values())).lastrowid
