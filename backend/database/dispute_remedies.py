"""Abhilfen nach einem Einspruch. Jede ruft einen vorhandenen Vorgang in der Transaktion der Entscheidung auf.

``options`` nennt, was zur angefochtenen Entscheidung heute möglich ist. ``carry_out`` führt eine davon aus und liefert die Angaben
für das Protokoll und die Zeilen für das Schreiben. Scheitert sie, entsteht auch keine Entscheidung.
"""
from decimal import Decimal

from . import claim_store, clock, conclusion_store, consequences, policy_store, settlement, withdrawal_store
from .cancellation_journal import cancelled_by, current_cancellation
from .clock import effective_date
from ..modules.billing import dunning, payments
from ..modules.billing import service as billing
from ..modules.claims import decisions as claim_decisions
from ..modules.claims import repository as claims
from ..modules.customers import identity
from ..modules.customers.privacy import measures
from ..modules.policies import adjustments, endorsements, tariffs
from ..modules.policies.change_types import LABELS

FIELDS = {
    "claim_decision": ("outcome", "amount"), "claim_reassignment": ("policy_id", "occurred_on", "damage_kind"), "withdraw_cancellation": (),
    "end_contract": ("effective_at",), "accept_withdrawal": ("received_on",), "reverse_adjustment": (), "waiver": ("invoice_id", "amount"),
    "dunning_hold": ("last_day",), "reassess_application": (), "performed": ("correction",)}
TITLES = {
    "claim_decision": "Teilschaden neu entscheiden", "claim_reassignment": "Vertrag, Schadentag oder Schadenart berichtigen",
    "withdraw_cancellation": "Kündigung zurücknehmen", "end_contract": "Vertragsende wie gewünscht vereinbaren",
    "accept_withdrawal": "Widerruf mit richtigem Eingangstag annehmen", "reverse_adjustment": "Beitragsanpassung zurücknehmen",
    "waiver": "Auf Beitrag verzichten", "dunning_hold": "Mahnung bis zu einem Tag aussetzen",
    "reassess_application": "Antrag nach den heutigen Regeln erneut prüfen", "performed": "Bereits ausgeführte Korrektur bestätigen"}
_ENDINGS = ("customer_cancellation", "special_cancellation", "customer_after_claim", "application_withdrawal")


def review_row(db, item):
    return dict(db.execute("SELECT * FROM change_reviews WHERE id = ?", (item["decision_id"],)).fetchone())


def claim_item(db, item):
    """Schaden und Teilschaden, um den es geht, im heutigen Stand."""
    table, key = ("claim_decisions d JOIN claim_item_assessments s ON s.id = d.assessment_id", "d.id") if item["decision_kind"] == "claim_decision" \
        else ("claim_item_assessments s", "s.id")
    item_id = db.execute(f"SELECT s.item_id FROM {table} WHERE {key} = ?", (item["decision_id"],)).fetchone()[0]
    claim = claims.get(db, item["claim_id"])
    return claim, next(part for part in claim["items"] if part["id"] == item_id)


def _claim_options(db, item, today):
    claim, part = claim_item(db, item)
    current = str(part["decision_id" if item["decision_kind"] == "claim_decision" else "assessment_id"]) == item["decision_id"]
    if item["decision_kind"] == "claim_decision" and current and part["outcome"] == "insured":
        yield "claim_decision", {"currency": part["currency"], "limit": part["coverage_limit"], "decided": (part["decision"] or {}).get("amount")}
    if current and (item["decision_kind"] == "claim_cover" or part["outcome"] == "not_insured"):
        yield "claim_reassignment", {"policy_id": claim["policy_id"], "occurred_on": claim["occurred_on"], "damage_kind": part["damage_kind"],
                                     "damage_kinds": claim_store.damage_kinds()}


def _cancellation_options(db, item, today):
    current = current_cancellation(db, item["policy_id"])
    if cancelled_by(current) == "insurer":
        yield "withdraw_cancellation", {"effective_at": current["effective_at"]}


def _request_options(db, item, today):
    row = review_row(db, item)
    if row["change_code"] in _ENDINGS and cancelled_by(current_cancellation(db, item["policy_id"])) in (None, "customer"):
        yield "end_contract", {"effective_at": row["effective_at"]}
    if row["change_code"] == "application_withdrawal":
        yield "accept_withdrawal", {"received_on": clock.business_day(row["recorded_at"])}


def _adjustment_options(db, item, today):
    change = review_row(db, item)["change_id"]
    if not db.execute("SELECT 1 FROM policy_change_withdrawals WHERE change_id = ?", (change,)).fetchone():
        yield "reverse_adjustment", {}


def _invoices(db, item):
    """Rechnungen, um die es geht, mit dem noch berechneten Betrag ihres Zeitraums."""
    condition = "id = ?" if item["decision_kind"] == "invoice" else """id IN (
        SELECT i.invoice_id FROM dunning_case_items i JOIN dunning_notices n ON n.case_id = i.case_id WHERE n.id = ?)"""
    rows = db.execute(f"SELECT id, number, currency FROM invoices WHERE {condition} ORDER BY number", (item["decision_id"],)).fetchall()
    return [dict(row, amount=str(billing.waivable(db, row["id"]))) for row in rows]


def _billing_options(db, item, today):
    invoices = [invoice for invoice in _invoices(db, item) if Decimal(invoice["amount"]) > 0]
    if invoices:
        yield "waiver", {"invoices": invoices}
    if item["decision_kind"] == "dunning_notice" and not dunning.active_hold(db, item["policy_id"], today):
        yield "dunning_hold", {}


def _application_options(db, item, today):
    if item["customer_id"] and conclusion_store._state(db, item["application_id"]) == "rejected":
        yield "reassess_application", {}


_OPTIONS = {"claim_decision": _claim_options, "claim_cover": _claim_options, "insurer_cancellation": _cancellation_options,
            "request_refusal": _request_options, "premium_adjustment": _adjustment_options, "invoice": _billing_options,
            "dunning_notice": _billing_options, "application_refusal": _application_options, "complaint": lambda *_: ()}


def corrections(db, item):
    """Berichtigungen seit dem Einspruch, die ihn schon erledigt haben können."""
    since, result = item["recorded_at"], []

    def add(kind, sql, *params, label):
        result.extend({"id": f"{kind}:{row[0]}", "label": label(row), "day": clock.business_day(row["recorded_at"])}
                      for row in db.execute(sql, params).fetchall())
    if item["application_id"]:
        add("application", "SELECT id, recorded_at, outcome FROM application_decisions WHERE application_id = ? AND recorded_at > ? "
            "AND outcome IN ('accepted', 'issued')", item["application_id"], since, label=lambda row: "Antrag angenommen")
        return result
    if item["claim_id"]:
        _, part = claim_item(db, item)
        scope = "JOIN claim_item_assessments s ON s.id = d.assessment_id WHERE s.item_id = ? AND d.recorded_at > ? AND d.outcome IN ('full', 'partial') AND d.advance = 0"
        add("claim_decision", f"SELECT d.id, d.recorded_at, d.outcome, d.amount, d.currency FROM claim_decisions d {scope}", part["id"], since,
            label=lambda row: f"{claim_decisions.OUTCOMES[row['outcome']]} von {row['amount']} {row['currency']}")
        add("claim_cover", "SELECT id, recorded_at FROM claim_item_assessments WHERE item_id = ? AND recorded_at > ? AND outcome = 'insured'",
            part["id"], since, label=lambda row: "Versicherungsschutz festgestellt")
        return result
    # Eine Fortführung nach einem Todesfall betrifft eine andere Person und bleibt ungenannt.
    add("review", "SELECT id, recorded_at, change_code FROM change_reviews WHERE policy_id = ? AND recorded_at > ? "
        "AND outcome IN ('accepted', 'adjusted', 'renewed') AND change_code <> 'policyholder_death_continuation'", item["policy_id"], since,
        label=lambda row: LABELS[row["change_code"]])
    add("cure", "SELECT r.id, r.recorded_at FROM cancellation_cure_results r JOIN cancellation_cures c ON c.id = r.cure_id "
        "WHERE c.policy_id = ? AND r.recorded_at > ? AND r.outcome = 'reinstated'", item["policy_id"], since, label=lambda row: LABELS["payment_default_cure"])
    if item["decision_kind"] in ("invoice", "dunning_notice", "complaint"):
        members = identity.members(db, item["customer_id"])
        own = f"policy_id = ? AND recorded_at > ? AND customer_id IN ({', '.join('?' for _ in members)})"
        add("invoice", f"SELECT id, recorded_at, number, amount, currency FROM invoices WHERE {own} AND CAST(amount AS REAL) < 0",
            item["policy_id"], since, *members, label=lambda row: f"Gutschrift {row['number']} über {row['amount'].lstrip('-')} {row['currency']}")
        add("payment", f"SELECT id, recorded_at, amount, currency FROM payments WHERE {own} AND kind = 'receipt'",
            item["policy_id"], since, *members, label=lambda row: f"Zahlung über {row['amount']} {row['currency']} gebucht")
    return result


def options(db, item, today):
    found = [{"kind": kind, "label": TITLES[kind], "values": values} for kind, values in _OPTIONS[item["decision_kind"]](db, item, today)]
    done = corrections(db, item)
    return found + ([{"kind": "performed", "label": TITLES["performed"], "values": {"corrections": done}}] if done else [])


def _decide_claim(db, item, outcome, given, actor, recorded):
    claim, part = claim_item(db, item)
    measures.require_unrestricted(db, claim["customer_id"])
    decision = claim_decisions.Decision.read({"position": part["position"], "assessment_id": part["assessment_id"], "outcome": given["outcome"],
                                              "amount": given["amount"], "reason": f"Neue Entscheidung nach Einspruch {item['number']}."})
    if decision.outcome not in claim_decisions.PAYABLE or Decimal(decision.amount) <= Decimal((part["decision"] or {}).get("amount") or 0):
        raise ValueError("Die neue Entscheidung muss eine höhere Leistung enthalten als die bisherige.")
    if outcome == "granted" and decision.outcome != "full":
        raise ValueError("Eine Teilleistung hilft dem Einspruch nur teilweise ab.")
    if claim["reviewer"] != actor or claim["new_information"]:
        claim_store.apply_event(db, "claim_review", claim, recorded, {"actor": actor})
        claim, _ = claim_item(db, item)
    claim_store.decide(db, claim, [decision], actor, recorded)
    return {"position": part["position"], "outcome": decision.outcome, "amount": decision.amount, "currency": part["currency"]}, [
        f"Für Teilschaden Nr. {part['position']} zu Schaden {claim['number']} leisten wir jetzt {decision.amount} {part['currency']}. "
        "Eine zweite Person gibt die Zahlung frei."]


def _reassign_claim(db, item, outcome, given, actor, recorded):
    claim, part = claim_item(db, item)
    measures.require_unrestricted(db, claim["customer_id"])
    claim_store.reassign(db, claim, identity.members(db, claim["customer_id"]), recorded, given["policy_id"], given["occurred_on"],
                         f"Berichtigt nach Einspruch {item['number']}.", actor, {str(part["position"]): given["damage_kind"]})
    claim, part = claim_item(db, item)
    if part["outcome"] != "insured":
        raise ValueError(f"Auch mit diesen Angaben besteht kein Versicherungsschutz: {part['decision_reason']}")
    return {key: given[key] for key in FIELDS["claim_reassignment"]}, [
        f"Für Teilschaden Nr. {part['position']} zu Schaden {claim['number']} bestand Versicherungsschutz. Über die Leistung entscheiden wir gesondert."]


def _withdraw_cancellation(db, item, outcome, given, actor, recorded):
    end = current_cancellation(db, item["policy_id"])["effective_at"]
    _, problem = policy_store.withdraw_in(db, item["policy_id"], recorded, actor=actor, reason=f"Rücknahme nach Einspruch {item['number']}.")
    if problem:
        raise ValueError(problem)
    affected = claim_store.refresh_cover(db, item["policy_id"], end, f"Kündigung nach Einspruch {item['number']} zurückgenommen.", actor, recorded)
    remaining = current_cancellation(db, item["policy_id"])
    return {"effective_at": end, "claims": affected}, [
        f"Wir nehmen unsere Kündigung zum {end} zurück. " + ("Ihre eigene Kündigung zum " + remaining["effective_at"] + " gilt weiter." if remaining else
                                                               "Ihr Vertrag besteht ohne Unterbrechung fort."),
        *([f"Diese Schäden haben wir neu zugeordnet: {', '.join(affected)}."] if affected else [])]


def _end_contract(db, item, outcome, given, actor, recorded):
    row, effective = review_row(db, item), effective_date(given["effective_at"])
    if effective < row["effective_at"]:
        raise ValueError(f"Der Vertrag kann nicht vor dem gewünschten {row['effective_at']} enden.")
    code = "customer_cancellation" if row["change_code"] == "application_withdrawal" else row["change_code"]
    policy_store.agree_to_end(db, item["policy_id"], code, effective, row["deadline"] or effective, recorded, actor,
                              f"Der Versicherer stimmt nach Einspruch {item['number']} zu.")
    return {"effective_at": effective}, [f"Ihr Vertrag endet zum {effective}. Zu viel gezahlten Beitrag schreiben wir gut."]


def _accept_withdrawal(db, item, outcome, given, actor, recorded):
    row, received = review_row(db, item), effective_date(given["received_on"])
    if received > clock.business_day(row["recorded_at"]):
        raise ValueError("Der richtige Eingangstag liegt nicht nach dem Tag der Ablehnung.")
    result = withdrawal_store._decide(db, row["application_id"], clock.day_start(received), recorded, actor=actor)
    if result["outcome"] != "accepted":
        raise ValueError(f"Auch mit diesem Eingangstag ist der Widerruf nicht wirksam: {result['reason']}")
    return {"received_on": received}, [f"Ihr Widerruf ist am {received} eingegangen und wirksam. Die Folgen nennt ein eigenes Schreiben."]


def _reverse_adjustment(db, item, outcome, given, actor, recorded):
    policy_id, row = item["policy_id"], review_row(db, item)
    policy_store.require_living_holder(db, policy_id)
    adjustment = adjustments.announced(db, row["change_id"])
    event = tariffs.at(db, policy_id, clock.business_day(recorded)).business_events.resolve("premium_adjustment_reversal", "insurer", "change")
    consequences.apply(db, event, consequences.Context(policy_id, recorded, {"effective_at": row["effective_at"]}, change={
        "change_id": row["change_id"], "reason": f"Rücknahme nach Einspruch {item['number']}.", "actor": actor}))
    premium = tariffs.calculation(db, endorsements.state_at(db, policy_id, row["effective_at"])[0])["quote"]
    return {"adjustment_id": row["adjustment_id"], "effective_at": row["effective_at"], "premium": premium["premium"], "currency": premium["currency"]}, [
        f"Wir nehmen die Anpassung um {adjustment['percent']} % zum {row['effective_at']} zurück. "
        f"Ihr Jahresbeitrag ab diesem Tag beträgt {premium['premium']} {premium['currency']}."]


def _waive(db, item, outcome, given, actor, recorded):
    invoice = next((entry for entry in _invoices(db, item) if entry["id"] == given["invoice_id"]), None)
    if invoice is None:
        raise ValueError("Der Verzicht muss sich auf eine bestrittene Rechnung beziehen.")
    entry = settlement.waive(db, invoice["id"], payments.positive_amount(given["amount"]), recorded)
    amount = entry["amount"].lstrip("-")
    return {"invoice_id": invoice["id"], "number": entry["number"], "amount": amount, "currency": entry["currency"]}, [
        f"Wir verzichten auf {amount} {entry['currency']} aus dem Zeitraum der Rechnung {invoice['number']}."]


def _pause_dunning(db, item, outcome, given, actor, recorded):
    last_day = effective_date(given["last_day"])
    dunning.place_hold(db, item["policy_id"], f"Einspruch {item['number']}", last_day, actor, clock.business_day(recorded), recorded)
    return {"last_day": last_day}, [f"Bis zum {last_day} mahnen wir zu diesem Vertrag nicht."]


def _reassess_application(db, item, outcome, given, actor, recorded):
    state = conclusion_store.reassess(db, item["application_id"], f"Angenommen nach Einspruch {item['number']}.", clock.business_day(recorded), recorded)
    return {"state": state}, ["Wir nehmen Ihren Antrag an. " + (
        "Ihren Versicherungsschein erhalten Sie mit eigenem Schreiben." if state == "issued" else
        "Bitte bestätigen Sie noch den Beginn. Dazu erhalten Sie ein eigenes Schreiben.")]


def _performed(db, item, outcome, given, actor, recorded):
    done = next((entry for entry in corrections(db, item) if entry["id"] == given["correction"]), None)
    if done is None:
        raise ValueError("Diese Korrektur ist seit dem Einspruch nicht ausgeführt worden.")
    return done, [f"Diese Korrektur ist bereits ausgeführt: {done['label']}, am {done['day']}."]


_ACTIONS = {"claim_decision": _decide_claim, "claim_reassignment": _reassign_claim, "withdraw_cancellation": _withdraw_cancellation,
            "end_contract": _end_contract, "accept_withdrawal": _accept_withdrawal, "reverse_adjustment": _reverse_adjustment, "waiver": _waive,
            "dunning_hold": _pause_dunning, "reassess_application": _reassess_application, "performed": _performed}


def read(remedy, outcome, decision_kind):
    """Prüft Aufbau und Notwendigkeit einer Abhilfe. Nur eine Beschwerde lässt sich ohne sie anerkennen."""
    if remedy is None:
        if outcome != "rejected" and decision_kind != "complaint":
            raise ValueError("Bitte wählen Sie, wie dem Einspruch abgeholfen wird.")
        return None
    if outcome == "rejected":
        raise ValueError("Eine Zurückweisung enthält keine Abhilfe.")
    if not isinstance(remedy, dict) or remedy.get("kind") not in FIELDS or set(remedy) != {"kind", *FIELDS[remedy["kind"]]} \
            or not all(isinstance(value, str) for value in remedy.values()):
        raise ValueError("Die Angaben zur Abhilfe sind unvollständig.")
    return remedy


def carry_out(db, item, outcome, remedy, actor, recorded):
    if remedy["kind"] not in {option["kind"] for option in options(db, item, clock.business_day(recorded))}:
        raise ValueError("Diese Abhilfe ist zu der angefochtenen Entscheidung heute nicht möglich.")
    return _ACTIONS[remedy["kind"]](db, item, outcome, remedy, actor, recorded)
