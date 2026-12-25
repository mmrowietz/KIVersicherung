"""Todesfall als geschlüsselter Änderungsvorgang mit seinen Folgen.

Eine Maßnahme gilt, solange ihre Meldung nicht zurückgenommen ist. Während einer Meldung sind Zusammenführungen
gesperrt. Deshalb steht sie immer am führenden Datensatz des Kunden.
"""
from . import identity
from .service import ADDRESS_FIELDS
from ...database.clock import business_day

REPORT, RETRACTION = "policyholder_death", "policyholder_death_retraction"
_ACTIVE = f"""r.change_code = '{REPORT}' AND NOT EXISTS (SELECT 1 FROM change_cases x WHERE x.reverses_id = r.id)"""
_OUTCOMES = "effect IN ('ended', 'transferred', 'closed')"


def _report(row):
    return dict(row, date_of_death=row["effective_at"])


def active(db, customer_id):
    """Geltende Meldung oder ``None``."""
    if not customer_id:
        return None
    row = db.execute(f"SELECT r.* FROM change_cases r WHERE r.customer_id = ? AND {_ACTIVE}",
                     (identity.canonical(db, customer_id),)).fetchone()
    return _report(row) if row else None


def active_dates(db):
    """Todestag je Kunde mit geltender Meldung."""
    return {row["customer_id"]: row["effective_at"] for row in db.execute(
        f"SELECT r.customer_id, r.effective_at FROM change_cases r WHERE {_ACTIVE}")}


def require_none(db, customer_id):
    if active(db, customer_id):
        raise ValueError("Für diesen Kunden liegt eine Todesfallmeldung vor. Der Vorgang ist deshalb gesperrt.")


def record(db, customer_id, date_of_death, evidence, contact, actor, recorded):
    values = {"change_code": REPORT, "customer_id": customer_id, "reason": evidence,
              **{"contact_" + field: contact[field] for field in ADDRESS_FIELDS},
              "recorded_by": actor, "recorded_at": recorded, "effective_at": date_of_death}
    return _report(dict(values, id=_insert(db, "change_cases", values)))


def retract(db, report, reason, actor, recorded):
    _insert(db, "change_cases", {
        "change_code": RETRACTION, "customer_id": report["customer_id"], "reason": reason, "reverses_id": report["id"],
        "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)})


def record_contract(db, report_id, policy_id, outcome, ruleset, effective, recorded, previous_version_id=None,
                    change_id=None):
    _insert(db, "change_effects", {
        "case_id": report_id, "effect": outcome, "policy_id": policy_id, "ruleset": ruleset,
        "previous_version_id": previous_version_id, "change_id": change_id, "recorded_at": recorded,
        "effective_at": effective})


def restrict(db, report_id, measure, recorded, policy_id=None):
    """Ergänzt eine Maßnahme, je Meldung und Vertrag höchstens einmal."""
    if not db.execute("SELECT 1 FROM change_effects WHERE case_id = ? AND effect = ? AND policy_id IS ?",
                      (report_id, measure, policy_id)).fetchone():
        _insert(db, "change_effects", {
            "case_id": report_id, "effect": measure, "policy_id": policy_id, "recorded_at": recorded,
            "effective_at": business_day(recorded)})


def restricted_since(db, measure, customer_id, policy_id=None):
    """Tag, seit dem die Maßnahme gilt, sonst ``None``."""
    report = active(db, customer_id)
    row = report and db.execute(
        "SELECT effective_at FROM change_effects WHERE case_id = ? AND effect = ? AND policy_id IS ?",
        (report["id"], measure, policy_id)).fetchone()
    return row[0] if row else None


def contracts(db, report_id):
    return [dict(row) for row in db.execute(f"""
        SELECT policy_id, effect AS outcome, ruleset, previous_version_id, change_id, effective_at
        FROM change_effects WHERE case_id = ? AND {_OUTCOMES} ORDER BY id
    """, (report_id,))]


def history(db, customer_id):
    """Alle Meldungen eines Kunden mit Rücknahme und Ergebnis je Vertrag."""
    rows = db.execute("""
        SELECT r.*, x.reason AS retraction_reason, x.recorded_by AS retracted_by, x.recorded_at AS retracted_at
        FROM change_cases r LEFT JOIN change_cases x ON x.reverses_id = r.id
        WHERE r.customer_id = ? AND r.change_code = ? ORDER BY r.id
    """, (customer_id, REPORT)).fetchall()
    return [{"id": row["id"], "date_of_death": row["effective_at"], "evidence": row["reason"],
             "contact": {field: row["contact_" + field] for field in ADDRESS_FIELDS},
             "recorded_by": row["recorded_by"], "recorded_at": row["recorded_at"],
             "retraction": {"reason": row["retraction_reason"], "recorded_by": row["retracted_by"],
                            "recorded_at": row["retracted_at"]} if row["retracted_at"] else None,
             "contracts": [{key: item[key] for key in ("policy_id", "outcome", "effective_at")}
                           for item in contracts(db, row["id"])]} for row in rows]


def _insert(db, table, values):
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})",
                      tuple(values.values())).lastrowid
