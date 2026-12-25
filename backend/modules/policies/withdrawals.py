"""Widerruf eines Vertrags: Zugang der Unterlagen, erhaltene Leistungen und gespeicherte Entscheidung (§§ 8, 9 VVG)."""
from datetime import date, timedelta
from decimal import Decimal

from . import holders
from ..claims import repository as claims
from ..documents import deliveries
from ..products.business_events import DELIVERY_DAYS
from ...database.clock import business_day

ERASED = "gelöscht"
INSTRUCTION_RULESET = "withdrawal-instruction-demo-v2"


def _insert(db, table, values, recorded):
    values = {**values, "recorded_at": recorded, "effective_at": business_day(recorded)}
    db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))


def instruct(db, policy_id, document_id, recorded):
    """Hält fest, dass dieses Schreiben die Widerrufsbelehrung enthält."""
    _insert(db, "withdrawal_instructions", {"document_id": document_id, "policy_id": policy_id, "ruleset": INSTRUCTION_RULESET}, recorded)


def early_start_agreed(db, application_id):
    """Wurde der Kunde vor dem Antrag auf die Folge hingewiesen und hat dem Beginn vor Fristende zugestimmt (§ 9 Abs. 2 VVG)?"""
    return bool(db.execute("SELECT 1 FROM application_consents WHERE application_id = ? AND early_start = 1", (application_id,)).fetchone())


def evidence(db, policy_id):
    """Vertragsschluss und angenommener Zugang von Versicherungsschein und Belehrung. Ohne Zustellung fehlt der Zugang."""
    concluded = business_day(db.execute("SELECT technical_valid_from FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0])
    letter = db.execute("""
        SELECT d.id, i.document_id IS NOT NULL AS instructs FROM documents d
        LEFT JOIN withdrawal_instructions i ON i.document_id = d.id
        WHERE d.policy_id = ? AND d.kind = 'policy' ORDER BY d.recorded_at, d.rowid LIMIT 1
    """, (policy_id,)).fetchone()
    delivered = letter and deliveries.by_policy(db, policy_id).get(letter["id"], {}).get("delivered_on")
    received = delivered and date.fromisoformat(delivered) + timedelta(days=DELIVERY_DAYS)
    return {"concluded": date.fromisoformat(concluded), "documents": received or None,
            "instructed": received if received and letter["instructs"] else None}


def record(db, request_id, application_id, policy_id, outcome, received_at, proof, deadline, covered_until, ruleset, recorded):
    _insert(db, "withdrawal_decisions", {
        "request_id": request_id, "application_id": application_id, "policy_id": policy_id, "outcome": outcome,
        "received_at": received_at, "concluded_on": proof.get("concluded") and str(proof["concluded"]),
        "documents_on": proof.get("documents") and str(proof["documents"]),
        "instructed_on": proof.get("instructed") and str(proof["instructed"]), "deadline": deadline and str(deadline),
        "covered_until": covered_until, "ruleset": ruleset}, recorded)


def accepted(db, policy_id):
    """Wirksamer Widerruf dieses Vertrags mit dem Kunden des Antrags, sonst ``None``."""
    return db.execute("""
        SELECT d.*, p.customer_id FROM withdrawal_decisions d JOIN issued_policies p ON p.id = d.policy_id
        WHERE d.policy_id = ? AND d.outcome = 'accepted'
    """, (policy_id,)).fetchone()


def benefits(db, policy_id):
    """Leistungen aus Schäden zum Vertrag und ob über versicherte Teilschäden noch zu entscheiden ist."""
    items = [item for claim in claims.on_policy(db, policy_id) for item in claim["items"]]
    total = sum((max(Decimal(item["decision"] and item["decision"]["amount"] or 0), Decimal(item["paid"])) for item in items), Decimal("0.00"))
    return total, any(item["decision"] is None and item["outcome"] == "insured" for item in items)


def premium_limit(db, policy_id):
    """Höchster Beitrag für die Zeit bis zum Widerruf (§ 9 Abs. 4 VVG), ``None`` ohne Grenze.

    Hat der Kunde dem frühen Beginn zugestimmt, schuldet er ihn ganz (Abs. 2). Sonst ist er auf die Leistungen begrenzt. Solange über einen Schaden zu entscheiden ist, steht die Grenze noch nicht fest.
    """
    decision = accepted(db, policy_id)
    if decision is None or decision["covered_until"] is None or early_start_agreed(db, decision["application_id"]):
        return None
    total, undecided = benefits(db, policy_id)
    return None if undecided else total


def with_claims(db):
    """Widerrufene Verträge, deren Beitrag von Schäden abhängt."""
    return [row[0] for row in db.execute("SELECT policy_id FROM withdrawal_decisions WHERE covered_until IS NOT NULL ORDER BY policy_id")]


def is_first_holder(db, policy_id, customer_id, today):
    """Gehört der Vertrag heute noch dem Kunden, der ihn abgeschlossen hat?"""
    return holders.same(db, holders.holder_at(db, policy_id, today), customer_id)


_UNMATCHED = """effective_at < ? AND last_name <> ? AND NOT EXISTS (
    SELECT 1 FROM withdrawal_results r WHERE r.declaration_id = {id} AND r.outcome <> 'unmatched')"""


def count_unmatched(db, cutoff):
    return db.execute(f"SELECT COUNT(*) FROM withdrawal_declarations d WHERE {_UNMATCHED.format(id='d.id')}", (cutoff, ERASED)).fetchone()[0]


def erase_unmatched(db, cutoff):
    """Entfernt die Angaben zur Person aus Erklärungen, die vor dem Stichtag eingingen und zu keinem Antrag gehören."""
    chosen = [row[0] for row in db.execute(f"SELECT id FROM withdrawal_declarations d WHERE {_UNMATCHED.format(id='d.id')}", (cutoff, ERASED))]
    db.executemany("UPDATE withdrawal_supplements SET first_name = '', last_name = ?, contract_number = ? WHERE declaration_id = ?",
                   [(ERASED, ERASED, item) for item in chosen])
    db.executemany("UPDATE withdrawal_declarations SET first_name = '', last_name = ?, email = ?, contract_number = ?, confirmation = ? WHERE id = ?",
                   [(ERASED, ERASED, ERASED, ERASED, item) for item in chosen])
    return len(chosen)
