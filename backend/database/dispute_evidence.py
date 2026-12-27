"""Gespeicherte Tatsachen und Fundstellen je Prüfpunkt. Sie erleichtern die Prüfung und schlagen kein Ergebnis vor."""
from datetime import date

from . import application_calculations as calculations
from . import clock, legal_store
from .dispute_remedies import claim_item, review_row
from ..modules.billing import cures, payments
from ..modules.claims import decisions, repository as claims
from ..modules.customers import identity
from ..modules.disputes import checkpoints
from ..modules.documents import attachments, deliveries
from ..modules.law_compliance_reporting.legal import repository as legal
from ..modules.policies import adjustments, holders


def _document(db, policy_id, kind, recorded):
    """Schreiben, das zu diesem Zeitpunkt entstand, mit dem Tag seines Zugangs."""
    row = db.execute("SELECT id, title, customer_id FROM documents WHERE policy_id = ? AND kind = ? AND recorded_at = ? ORDER BY rowid LIMIT 1",
                     (policy_id, kind, recorded)).fetchone()
    return row and dict(row, delivered_on=deliveries.by_policy(db, policy_id).get(row["id"], {}).get("delivered_on"))


def _received(document):
    if document is None:
        return "Zu diesem Vorgang ist kein Schreiben gespeichert."
    return f"{document['title']}: zugestellt am {document['delivered_on']}." if document["delivered_on"] else f"{document['title']}: kein Zugang gespeichert."


def _notices(db, case_ids):
    marks = ", ".join("?" for _ in case_ids)
    return db.execute(f"SELECT * FROM dunning_notices WHERE case_id IN ({marks}) ORDER BY case_id, stage", tuple(case_ids)).fetchall()


def _charges(db, case_ids):
    marks = ", ".join("?" for _ in case_ids)
    return [f"Gemahnt: {'Rechnung ' + row['number'] + ', fällig am ' + row['due_date'] if row['number'] else 'Rückforderung einer Auszahlung'}, {row['amount']} EUR."
            for row in db.execute(f"""
                SELECT i.amount, r.number, COALESCE(p.due_date, r.due_date) AS due_date FROM dunning_case_items i
                LEFT JOIN invoices r ON r.id = i.invoice_id LEFT JOIN invoice_installments p ON p.id = i.installment_id
                WHERE i.case_id IN ({marks}) ORDER BY i.id""", tuple(case_ids))]


def _notice_facts(db, policy_id, notices):
    delivered = deliveries.by_policy(db, policy_id)
    result = []
    for row in notices:
        day = delivered.get(row["document_id"], {}).get("delivered_on")
        result.append(f"{row['stage']}. Mahnung vom {row['effective_at']} über {row['amount']} {row['currency']}, Frist bis {row['deadline']}, "
                      + (f"zugestellt am {day}, das sind {(date.fromisoformat(row['deadline']) - date.fromisoformat(day)).days} Tage ab Zugang." if day
                         else "kein Zugang gespeichert."))
    return result


def _account(db, policy_id, customer_id, today):
    current = payments.account(db, policy_id, today, customer_id)
    return [f"Kontostand heute: berechnet {current['billed']}, gezahlt {current['paid']}, offen {current['balance']} {current['currency']}."]


def _payment_default(db, item, row, today):
    cases = [case for (case,) in db.execute("""
        SELECT id FROM dunning_cases c WHERE policy_id = ? AND recorded_at <= ? AND NOT EXISTS (
            SELECT 1 FROM dunning_closures e WHERE e.case_id = c.id AND e.recorded_at < ?)
    """, (item["policy_id"], row["recorded_at"], row["recorded_at"]))]
    notices, cure = _notice_facts(db, item["policy_id"], _notices(db, cases)) if cases else [], cures.latest(db, item["policy_id"])
    if cure and cure["request_id"] != row["request_id"]:
        cure = None
    return {"claim_due": _charges(db, cases) if cases else [], "reminder": notices, "payment_period": notices[-1:],
            "in_default": [f"Offen bei der Kündigung: {cure['amount']} {cure['currency']}."] if cure else [],
            "no_late_payment": [f"Letzter Tag für die Zahlung: {cure['deadline'] or 'offen, kein Zugang gespeichert'}.",
                                f"Rechtzeitig gezahlt: {cures.paid(db, cure)} {cure['currency']} von {cure['amount']} {cure['currency']}."] if cure else []}


def _cancellation(db, item, today):
    row, policy_id = review_row(db, item), item["policy_id"]
    day, letter = clock.business_day(row["recorded_at"]), _document(db, policy_id, "cancellation", row["recorded_at"])
    same = letter and holders.same(db, letter["customer_id"], holders.holder_at(db, policy_id, day))
    facts = {"recipient": ["Empfänger war der Versicherungsnehmer an diesem Tag." if same else
                           "Empfänger weicht vom heutigen Kenntnisstand ab."] if letter else [_received(None)],
             "receipt": [_received(letter)], "text_form": [f"Genannter Grund: {row['reason']}."],
             "authority": [f"Erfasst von {row['recorded_by'] or 'unbekannt'} am {day}. Eine Vollmacht ist nicht gespeichert."],
             "contract_end": [f"Gekündigt am {day} zum {row['effective_at']}, spätester Tag nach Regel {row['ruleset']}: {row['deadline']}."],
             "period_end": [f"Vertragsbeginn: {_start(db, policy_id)}, Vertragsende: {row['effective_at']}."]}
    if row["change_code"] in cures.EVENTS:
        facts |= _payment_default(db, item, row, today)
    if row["change_code"] == "first_premium_rescission":
        facts["in_default"] += facts["no_late_payment"]
        facts["responsible"] = ["Gründe des Kunden für die Nichtzahlung stehen in seinem Einspruch."]
    if row["change_code"] == "insurer_after_claim":
        last = claims.last_decision(db, policy_id, identity.members(db, item["customer_id"]))
        facts["claim_ground"] = facts["claim_period"] = [f"Letzte Entscheidung zu einem Schaden: {clock.business_day(last)}." if last else
                                                         "Keine Entscheidung zu einem Schaden gespeichert."]
        facts["claim_period"] = [*facts["claim_period"], _received(letter)]
    return facts


def _start(db, policy_id):
    return db.execute("SELECT effective_at FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'", (policy_id,)).fetchone()[0]


def _claim(db, item, today):
    claim, part = claim_item(db, item)
    files = [entry for entry in attachments.listed(db, "claim_id", claim["id"]) if entry["sender"] == "customer"]
    texts, decision = claims.statements(db, claim["id"]), part["decision"] or {}
    cover = (f"Deckung: {'versichert' if part['outcome'] == 'insured' else 'nicht versichert'}. {part['decision_reason']} "
             f"Tarif {part['product_version']}, Grenze {part['coverage_limit'] or 'keine'}.")
    contract = [f"Vertrag {claim['policy_id']}, Versicherungsnehmer an diesem Tag: "
                f"{'derselbe Kunde' if holders.same(db, holders.holder_at(db, claim['policy_id'], claim['occurred_on']), claim['customer_id']) else 'andere Person'}.", cover]
    return {"facts": [f"Schadentag {claim['occurred_on']}, Schadenart {part['damage_kind']}, gemeldeter Betrag {part['estimated_amount'] or 'nicht genannt'}."],
            "evidence": [f"{len(texts)} Angaben und {len(files)} Dateien des Kunden.",
                         "Seit der letzten Prüfung gibt es neue Angaben." if claim["new_information"] else "Seit der letzten Prüfung gibt es keine neuen Angaben."],
            "cover": [cover],
            "amount": [f"Entschieden: {decisions.OUTCOMES[decision['outcome']]}, {decision['amount'] or '0.00'} {part['currency']}. Begründung: {decision['reason']}"]
            if decision else [], "loss_day": [f"Schadentag {claim['occurred_on']}, gemeldet am {clock.business_day(claim['recorded_at'])}."],
            "contract": contract, "damage_kind": [f"Gemeldet als {part['reported_kind']}, geprüft als {part['damage_kind']}."]}


def _request(db, item, today):
    row = review_row(db, item)
    return {"request_receipt": [f"Erfasst am {clock.business_day(row['recorded_at'])}."],
            "request_content": [f"Gewünscht zum {row['effective_at']}. " + (f"Genannter Grund: {row['reason']}." if row["reason"] else "")],
            "request_deadline": [f"Ablehnung: {row['decision_reason']}", *([f"Frist nach Regel {row['ruleset']}: {row['deadline']}."] if row["deadline"] else [])]}


def _adjustment(db, item, today):
    row = review_row(db, item)
    entry = adjustments.announced(db, row["change_id"])
    return {"clause": [f"Tarif {entry['product_version']}, Regel {row['ruleset']}. Grund: {entry['reason']}"],
            "calculation": [f"{entry['percent']} %, Jahresbeitrag von {row['previous_premium']} auf {row['premium']} {row['currency']} ab {row['effective_at']}."],
            "announcement": [_received(_document(db, item["policy_id"], "premium_adjustment", row["recorded_at"])),
                             f"Wirksam ab {row['effective_at']}, Kündigungsrecht bis {row['terminable_until'] or 'keines, der Beitrag steigt nicht'}."]}


def _invoice(db, item, today):
    row = db.execute("SELECT * FROM invoices WHERE id = ?", (item["decision_id"],)).fetchone()
    parts = db.execute("SELECT * FROM invoice_segments WHERE invoice_id = ? ORDER BY period_from", (row["id"],)).fetchall()
    return {"period": [f"{row['period_from']} bis {row['period_to']} (ausschließlich), fällig am {row['due_date']}."],
            "premium": [f"Betrag {row['amount']} {row['currency']}, darin {row['tax_amount'] or 'unbekannte'} {row['currency']} Steuer.",
                        *(f"{part['period_from']} bis {part['period_to']}: {part['amount']} bei {part['annual_premium']} Jahresbeitrag." for part in parts)],
            "credits": _account(db, item["policy_id"], item["customer_id"], today)}


def _dunning(db, item, today):
    row = db.execute("SELECT * FROM dunning_notices WHERE id = ?", (item["decision_id"],)).fetchone()
    return {"claim_due": _charges(db, [row["case_id"]]), "credits": _account(db, item["policy_id"], item["customer_id"], today),
            "reminder": _notice_facts(db, item["policy_id"], [row])}


_INPUTS = {"age": "Alter", "family": "Familienstand", "children": "Kinder", "postal_code": "Postleitzahl"}


def _application(db, item, today):
    row = db.execute("SELECT * FROM application_decisions WHERE id = ?", (item["decision_id"],)).fetchone()
    stored = db.execute("SELECT * FROM application_calculations WHERE application_id = ? ORDER BY recorded_at DESC, id DESC LIMIT 1",
                        (item["application_id"],)).fetchone()
    inputs = calculations.unpack(stored)["inputs"] if stored else {}
    return {"details": [", ".join(f"{label}: {inputs[key]}" for key, label in _INPUTS.items() if key in inputs) or "Keine Berechnung gespeichert."],
            "rule": [f"Regel {row['ruleset']}: {row['reason']}"],
            "human_review": ["Über den Antrag hat bisher nur eine Regel entschieden."]}


_FACTS = {"claim_decision": _claim, "claim_cover": _claim, "insurer_cancellation": _cancellation, "request_refusal": _request,
          "premium_adjustment": _adjustment, "invoice": _invoice, "dunning_notice": _dunning, "application_refusal": _application}


def _change_code(db, item):
    return review_row(db, item)["change_code"] if item["decision_kind"] == "insurer_cancellation" else None


def points(db, item):
    return checkpoints.required(item["decision_kind"], _change_code(db, item))


def sources(required, day):
    """Fundstellen je Prüfpunkt mit der Kennung des Wortlauts am Tag der Entscheidung, sofern er gespeichert ist."""
    with legal_store.reading() as db:
        result = {}
        for point in required:
            result[point.code] = []
            for act, key, label in point.basis:
                found = db and legal.provision_at(db, act, key, day)
                result[point.code].append({"act": act, "key": key, "label": label, "wording": found["id"] if found else None})
        return result


def checklist(db, item, day, today):
    """Prüfpunkte mit Tatsachen aus dem Bestand und Fundstellen."""
    required, facts = points(db, item), _FACTS.get(item["decision_kind"], lambda *_: {})(db, item, today)
    basis = sources(required, day)
    return [{"code": point.code, "label": point.label, "evidence": facts.get(point.code, []), "sources": basis[point.code]} for point in required]
