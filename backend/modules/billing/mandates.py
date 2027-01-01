"""Lastschriftmandate je Vertrag. Es findet kein Einzug statt.

Die vollständige IBAN verlässt die Abrechnung nicht. Rückgaben, Dokumente und Fehlermeldungen enthalten nur die Maske.
"""
import re
from uuid import uuid4

from .payments import text_input
from ..customers import death_intake, deaths
from ..policies import holders
from ...database.clock import business_day

# Länge der IBAN je Teilnehmerland des SEPA-Raums.
LENGTHS = {"AD": 24, "AT": 20, "BE": 16, "BG": 22, "CH": 21, "CY": 28, "CZ": 24, "DE": 22, "DK": 18, "EE": 20,
           "ES": 24, "FI": 18, "FR": 27, "GB": 22, "GR": 27, "HR": 21, "HU": 28, "IE": 22, "IS": 26, "IT": 27,
           "LI": 21, "LT": 20, "LU": 20, "LV": 21, "MC": 27, "MT": 31, "NL": 18, "NO": 15, "PL": 28, "PT": 25,
           "RO": 24, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "VA": 22}


def normalize_iban(value):
    """Prüft Land, Länge und Prüfziffer nach ISO 7064 (Modulo 97)."""
    text = re.sub(r"[ \u00a0]", "", value).upper() if isinstance(value, str) else ""
    valid = re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]+", text) and LENGTHS.get(text[:2]) == len(text)
    if not valid or int("".join(str(int(c, 36)) for c in text[4:] + text[:4])) % 97 != 1:
        raise ValueError("Die IBAN ist ungültig oder gehört nicht zum SEPA-Raum.")
    return text


def mask_iban(value):
    return f"{value[:2]}** **** {value[-4:]}" if isinstance(value, str) and len(value) > 8 else "****"


def _tenure(db, spans, row):
    """Zeitraum des Kunden, in dem er das Mandat erteilt hat. Nur in diesem gilt es."""
    span = holders.tenure_at(spans, row["effective_at"])
    return span if holders.same(db, span["customer_id"], row["customer_id"]) else None


def _active(db, policy_id, today):
    spans = holders.tenures(db, policy_id)
    for row in db.execute("""
        SELECT m.* FROM sepa_mandates m WHERE m.policy_id = ?
          AND NOT EXISTS (SELECT 1 FROM sepa_mandate_endings e WHERE e.mandate_id = m.id) ORDER BY m.recorded_at DESC
    """, (policy_id,)).fetchall():
        if _tenure(db, spans, row) is holders.tenure_at(spans, today) and not deaths.restricted_since(
                db, "mandate", row["customer_id"], policy_id):
            return row
    return None


def refund_account(db, policy_id, customer_id, today):
    """Mandat dieses Kunden mit vollständiger IBAN, nur für die Auszahlung einer Erstattung innerhalb der Abrechnung."""
    row = _active(db, policy_id, today)
    return row if row and holders.same(db, row["customer_id"], customer_id) else None


def _end(db, mandate_id, kind, reason, actor, recorded):
    db.execute("""
        INSERT INTO sepa_mandate_endings (mandate_id, kind, reason, recorded_by, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (mandate_id, kind, reason, actor, recorded, business_day(recorded)))


def _public(row):
    return {"reference": row["reference"], "account_holder": row["account_holder"], "iban": mask_iban(row["iban"]),
            "effective_at": row["effective_at"]}


def running(db, policy_id, today):
    """Besteht der Vertrag heute oder beginnt er noch?"""
    return db.execute("""
        SELECT 1 FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
        WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND json_extract(v.snapshot, '$.status') = 'active'
          AND (i.business_valid_to IS NULL OR i.business_valid_to > ?)
    """, (policy_id, today)).fetchone() is not None


def grant(db, policy_id, customer_id, account_holder, iban, actor, recorded):
    """Erteilt ein Mandat. Ein bestehendes endet im selben Vorgang und bleibt gespeichert."""
    holder, iban = text_input(account_holder, "Der Kontoinhaber", required=True), normalize_iban(iban)
    if not running(db, policy_id, business_day(recorded)):
        raise ValueError("Ein Mandat ist nur für einen bestehenden Vertrag möglich.")
    previous = _active(db, policy_id, business_day(recorded))
    if previous and (previous["iban"], previous["account_holder"]) == (iban, holder):
        raise ValueError("Für diese Bankverbindung besteht bereits ein Mandat.")
    if previous:
        _end(db, previous["id"], "replaced", None, actor, recorded)
    mandate = {"id": str(uuid4()), "policy_id": policy_id, "customer_id": customer_id,
               "reference": "KIV-" + uuid4().hex[:16].upper(), "account_holder": holder, "iban": iban,
               "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    db.execute(f"INSERT INTO sepa_mandates ({', '.join(mandate)}) VALUES ({', '.join('?' for _ in mandate)})",
               tuple(mandate.values()))
    return _public(mandate)


def revoke(db, policy_id, reason, actor, recorded):
    mandate = _active(db, policy_id, business_day(recorded))
    if mandate is None:
        raise ValueError("Für diesen Vertrag besteht kein Mandat.")
    _end(db, mandate["id"], "revoked", text_input(reason, "Die Begründung"), actor, recorded)
    return _public(mandate)


def overview(db, policy_id, today, customer_id):
    """Wirksames Mandat und frühere Mandate des Kunden, immer mit maskierter IBAN. Ein Wechsel des Kunden beendet es,
    während einer Todesfallmeldung ruht es."""
    spans, active, rows = holders.tenures(db, policy_id), _active(db, policy_id, today), []
    for row in db.execute("""
        SELECT m.*, e.effective_at AS ended_at, e.kind FROM sepa_mandates m
        LEFT JOIN sepa_mandate_endings e ON e.mandate_id = m.id WHERE m.policy_id = ? ORDER BY m.recorded_at, m.rowid
    """, (policy_id,)).fetchall():
        if not holders.same(db, row["customer_id"], customer_id):
            continue
        ended_at, kind = row["ended_at"], row["kind"]
        if not ended_at and not (active and active["id"] == row["id"]):
            tenure = _tenure(db, spans, row)
            ended_at, kind = (tenure and tenure["to"]) or row["effective_at"], "holder_change"
            suspended = deaths.restricted_since(db, "mandate", customer_id, policy_id)
            if suspended and not (tenure and tenure["to"] and tenure["to"] <= today):
                ended_at, kind = suspended, "death"
        rows.append(dict(_public(row), ended_at=ended_at, ended_kind=kind))
    current, held = next((r for r in rows if not r["ended_at"]), None), death_intake.held_since(db, customer_id)
    if current and held:
        current = dict(current, suspended_since=held)
    return {"active": current, "ended": [r for r in rows if r["ended_at"]]}
