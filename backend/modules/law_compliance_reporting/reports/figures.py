"""Kennzahlen des Quartalsberichts je Produkt, berechnet zu einem Zeitraum und einem Kenntnisstand.

Es zählt nur, was bis zum Kenntnisstand erfasst war. Vorgänge gehören zu dem Quartal ihres fachlichen Tages, bei Schäden zum Tag der Erfassung.
Beträge werden in ganzen Cent addiert. Eine Änderung an Bedeutung oder Berechnung braucht eine neue Regelversion.
"""
from collections import defaultdict
from dataclasses import dataclass

RULESET = "quartalsbericht-v1"
CURRENCY = "EUR"
COUNT, AMOUNT = "count", "amount"
SECTIONS = {"contracts": "Verträge", "premiums": "Beiträge", "claims": "Schäden", "payments": "Zahlungen", "reserves": "Reserven"}
LIMITS = ("Reserven für eingetretene, aber noch nicht gemeldete Schäden fehlen.",
          "Kosten der Schadenbearbeitung, Betriebskosten, Rückversicherung und Kapitalanlagen sind nicht erfasst.",
          "Offene Beiträge enthalten auch Beträge, die noch nicht fällig sind.",
          "Tarif und Reserven sind fiktiv. Der Bericht ist weder ein Jahresabschluss noch eine Meldung an die Aufsicht.")


@dataclass(frozen=True)
class Figure:
    code: str
    section: str
    label: str
    unit: str
    meaning: str


FIGURES = (
    Figure("contracts_new", "contracts", "Neue Verträge", COUNT, "Versicherungsschutz beginnt im Quartal."),
    Figure("contracts_ended", "contracts", "Beendete Verträge", COUNT, "Versicherungsschutz endet im Quartal, aus jedem Grund."),
    Figure("contracts_active", "contracts", "Verträge am Quartalsende", COUNT, "Versicherungsschutz besteht am letzten Tag."),
    Figure("annual_premium", "contracts", "Jahresbeitrag dieser Verträge", AMOUNT, "Vereinbarter Beitrag für ein Jahr mit Versicherungsteuer, ohne Zuschlag für Raten."),
    Figure("premium_billed", "premiums", "Berechnete Beiträge", AMOUNT, "Rechnungen und Nachbelastungen abzüglich Gutschriften und Verzicht, mit Versicherungsteuer."),
    Figure("premium_tax", "premiums", "Darin enthaltene Versicherungsteuer", AMOUNT, "Teil der berechneten Beiträge."),
    Figure("premium_net", "premiums", "Berechnete Beiträge ohne Steuer", AMOUNT, "Berechnete Beiträge abzüglich Versicherungsteuer."),
    Figure("premium_earned", "premiums", "Verdiente Beiträge ohne Steuer", AMOUNT, "Anteil der berechneten Beiträge, der taggenau auf die Zeit bis zum Quartalsende entfällt und noch nicht in früheren Quartalen stand."),
    Figure("premium_open", "premiums", "Offene Beiträge am Quartalsende", AMOUNT, "Summe der Kundenkonten, auf denen noch etwas zu zahlen ist."),
    Figure("customer_credit", "premiums", "Guthaben der Kunden am Quartalsende", AMOUNT, "Summe der Kundenkonten mit Guthaben."),
    Figure("claims_reported", "claims", "Gemeldete Schäden", COUNT, "Meldungen, die im Quartal eingingen."),
    Figure("items_reported", "claims", "Gemeldete Teilschäden", COUNT, "Auch nachgemeldete Teilschäden zu älteren Meldungen."),
    Figure("items_paid", "claims", "Entscheidungen mit Leistung", COUNT, "Volle oder teilweise Leistung. Abschläge zählen nicht."),
    Figure("items_refused", "claims", "Entscheidungen ohne Leistung", COUNT, "Abgelehnt oder ohne Leistung geschlossen."),
    Figure("items_open", "claims", "Offene Teilschäden am Quartalsende", COUNT, "Zur letzten Deckungsprüfung gibt es noch keine Entscheidung."),
    Figure("claims_expense", "claims", "Schadenaufwand", AMOUNT, "Schadenzahlungen abzüglich Rückzahlungen, dazu die Veränderung der Schadenreserve."),
    Figure("premium_received", "payments", "Zahlungseingänge auf Beiträge", AMOUNT, "Gebuchte Eingänge nach Wertstellung."),
    Figure("premium_reversed", "payments", "Rücklastschriften und Korrekturen", AMOUNT, "Gegenbuchungen. Ein Minus mindert die Eingänge."),
    Figure("premium_refunded", "payments", "Auszahlungen an Kunden", AMOUNT, "Ausgezahlte Guthaben und Erstattungen."),
    Figure("claims_paid", "payments", "Schadenzahlungen", AMOUNT, "Freigegebene Zahlungen."),
    Figure("claims_repaid", "payments", "Rückzahlungen zu Schäden", AMOUNT, "Eingegangene Rückzahlungen, ohne Verzicht."),
    Figure("proceeding_costs", "payments", "Kosten von Verfahren", AMOUNT, "Kosten für Gericht, Anwalt und Gutachten abzüglich Erstattungen."),
    Figure("premium_unearned", "reserves", "Beitragsüberträge", AMOUNT, "Berechnete Beiträge ohne Steuer für die Zeit nach dem Quartalsende."),
    Figure("claims_reserve", "reserves", "Schadenreserve", AMOUNT, "Summe der Reserven je Teilschaden am Quartalsende."),
    Figure("proceeding_reserve", "reserves", "Reserve für Verfahren", AMOUNT, "Summe der Reserven je Verfahren am Quartalsende."),
)

_KNOWN = "{0}.recorded_at <= :known"
_IN_QUARTER = "{0}.effective_at >= :start AND {0}.effective_at < :end AND " + _KNOWN
_RECORDED = "{0}.recorded_at >= :start_stamp AND {0}.recorded_at < :end_stamp AND " + _KNOWN  # Nach dem Tag der Erfassung
_EUR = f"{{0}}.currency = '{CURRENCY}'"


def _cents(column):
    return f"CAST(ROUND(CAST({column} AS REAL) * 100) AS INTEGER)"


def _product(policy):
    """Produkt eines Vertrags. Ein Tarifwechsel ändert nur die Version."""
    return f"""(SELECT c.product_id FROM issued_policies p JOIN application_calculations c ON c.application_id = p.application_id
                WHERE p.id = {policy} ORDER BY c.id LIMIT 1)"""


def _claim_policy(claim):
    return f"(SELECT g.policy_id FROM claim_assignments g WHERE g.claim_id = {claim} AND g.recorded_at <= :known ORDER BY g.id DESC LIMIT 1)"


def _item_policy(item):
    return _claim_policy(f"(SELECT claim_id FROM claim_items WHERE id = {item})")


_PROCEEDING_POLICY = f"""(SELECT COALESCE((SELECT policy_id FROM disputes WHERE id = r.dispute_id), (SELECT policy_id FROM recoveries WHERE id = r.recovery_id), {_claim_policy('r.claim_id')})
                          FROM proceedings r WHERE r.id = t.proceeding_id)"""

# Zusammenhängende Zeiten mit Versicherungsschutz: Eine Vertragsänderung beendet und beginnt keinen Vertrag.
_COVER = """
    SELECT i.policy_id, i.version_id, i.business_valid_from AS first, i.business_valid_to AS last,
           LAG(i.business_valid_to) OVER contract AS former_last, LEAD(i.business_valid_from) OVER contract AS next_first
    FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
    WHERE i.technical_valid_from <= :known AND (i.technical_valid_to IS NULL OR i.technical_valid_to > :known) AND json_extract(v.snapshot, '$.status') = 'active'
    WINDOW contract AS (PARTITION BY i.policy_id ORDER BY i.business_valid_from)"""
_LAST_DAY = "t.first < :end AND (t.last IS NULL OR t.last >= :end)"


def _earned(until):
    """Bis zu einem Tag verdienter Teil einer Rechnung. Gerundet wird der Gesamtstand, damit die Quartale genau die Rechnung ergeben."""
    return f"""CAST(ROUND({_cents('t.net_amount')} * 1.0 * CASE WHEN {until} >= t.period_to THEN 1 WHEN {until} <= t.period_from THEN 0
               ELSE (julianday({until}) - julianday(t.period_from)) / (julianday(t.period_to) - julianday(t.period_from)) END) AS INTEGER)"""


def _latest(table, owner, until):
    """Letzter Eintrag je Teilschaden oder Verfahren vor einem Tag."""
    return f"""t.id = (SELECT MAX(l.id) FROM {table} l WHERE l.{owner} = t.{owner} AND l.effective_at < {until} AND l.recorded_at <= :known)"""


_INVOICE, _PAYMENT, _ITEM_POLICY = "invoices t", "payments t", _item_policy("t.item_id")
_BILLED = f"{_IN_QUARTER.format('t')} AND {_EUR.format('t')}"
_BOOKED = f"t.effective_at < {{0}} AND {_KNOWN.format('t')} AND {_EUR.format('t')}"
_DECIDED = f"""claim_decisions t WHERE {_RECORDED.format('t')} AND t.advance = 0 AND t.outcome IN ({{0}})"""
_DECISION_ITEM = _item_policy("(SELECT item_id FROM claim_item_assessments WHERE id = t.assessment_id)")

# Vertrag, Wert und Herkunft je Kennzahl
_QUERIES = {
    "contracts_new": ("t.policy_id", "COUNT(*)", f"({_COVER}) t WHERE t.first >= :start AND t.first < :end AND (t.former_last IS NULL OR t.former_last < t.first)"),
    "contracts_ended": ("t.policy_id", "COUNT(*)", f"({_COVER}) t WHERE t.last >= :start AND t.last < :end AND (t.next_first IS NULL OR t.next_first > t.last)"),
    "contracts_active": ("t.policy_id", "COUNT(*)", f"({_COVER}) t WHERE {_LAST_DAY}"),
    "annual_premium": ("t.policy_id", f"SUM({_cents('COALESCE(k.premium, a.premium)')})", f"""({_COVER}) t JOIN policy_versions v ON v.id = t.version_id
        LEFT JOIN policy_premium_calculations k ON k.id = json_extract(v.snapshot, '$.policy_calculation_id')
        LEFT JOIN application_calculations a ON a.id = json_extract(v.snapshot, '$.calculation_id') WHERE {_LAST_DAY}"""),
    "premium_billed": ("t.policy_id", f"SUM({_cents('t.amount')})", f"{_INVOICE} WHERE {_BILLED}"),
    "premium_tax": ("t.policy_id", f"SUM({_cents('t.tax_amount')})", f"{_INVOICE} WHERE {_BILLED}"),
    "premium_net": ("t.policy_id", f"SUM({_cents('t.net_amount')})", f"{_INVOICE} WHERE {_BILLED}"),
    "premium_earned": ("t.policy_id", f"SUM({_earned(':end')} - CASE WHEN t.effective_at < :start THEN {_earned(':start')} ELSE 0 END)", f"{_INVOICE} WHERE {_BOOKED.format(':end')}"),
    "premium_unearned": ("t.policy_id", f"SUM({_cents('t.net_amount')} - {_earned(':end')})", f"{_INVOICE} WHERE {_BOOKED.format(':end')}"),
    "claims_reported": (_claim_policy("t.id"), "COUNT(*)", f"claims t WHERE {_RECORDED.format('t')}"),
    "items_reported": (_claim_policy("t.claim_id"), "COUNT(*)", f"claim_items t WHERE {_RECORDED.format('t')}"),
    "items_paid": (_DECISION_ITEM, "COUNT(*)", _DECIDED.format("'full', 'partial'")),
    "items_refused": (_DECISION_ITEM, "COUNT(*)", _DECIDED.format("'rejected', 'closed'")),
    "items_open": (_claim_policy("t.claim_id"), "COUNT(*)", f"""claim_items t WHERE t.recorded_at < :end_stamp AND {_KNOWN.format('t')} AND NOT EXISTS (
        SELECT 1 FROM claim_decisions d WHERE d.advance = 0 AND d.recorded_at < :end_stamp AND d.recorded_at <= :known AND d.assessment_id = (
            SELECT MAX(s.id) FROM claim_item_assessments s WHERE s.item_id = t.id AND s.recorded_at < :end_stamp AND s.recorded_at <= :known))"""),
    "premium_received": ("t.policy_id", f"SUM({_cents('t.amount')})", f"{_PAYMENT} WHERE {_BILLED} AND t.kind = 'receipt'"),
    "premium_reversed": ("t.policy_id", f"SUM({_cents('t.amount')})", f"{_PAYMENT} WHERE {_BILLED} AND t.kind IN ('chargeback', 'correction')"),
    "premium_refunded": ("t.policy_id", f"SUM(-{_cents('t.amount')})", f"{_PAYMENT} WHERE {_BILLED} AND t.kind = 'payout'"),
    "claims_paid": (_ITEM_POLICY, f"SUM({_cents('t.amount')})", f"""claim_payments t JOIN claim_payment_decisions d ON d.payment_id = t.id
        WHERE d.outcome = 'approved' AND {_IN_QUARTER.format('d')} AND {_EUR.format('t')}"""),
    "claims_repaid": (_ITEM_POLICY, f"SUM({_cents('t.amount')})", f"claim_repayments t WHERE {_BILLED} AND t.kind = 'payment'"),
    "proceeding_costs": (_PROCEEDING_POLICY, f"SUM(CASE WHEN t.kind = 'reimbursement' THEN -1 ELSE 1 END * {_cents('t.amount')})",
                         f"proceeding_costs t WHERE t.incurred_on >= :start AND t.incurred_on < :end AND {_KNOWN.format('t')} AND {_EUR.format('t')}"),
    "claims_reserve": (_ITEM_POLICY, f"SUM({_cents('t.amount')})", f"claim_reserves t WHERE {_latest('claim_reserves', 'item_id', ':end')} AND {_EUR.format('t')}"),
    "proceeding_reserve": (_PROCEEDING_POLICY, f"SUM({_cents('t.amount')})", f"proceeding_reserves t WHERE {_latest('proceeding_reserves', 'proceeding_id', ':end')} AND {_EUR.format('t')}"),
}
_OPENING_RESERVE = (_ITEM_POLICY, f"SUM({_cents('t.amount')})", f"claim_reserves t WHERE {_latest('claim_reserves', 'item_id', ':start')} AND {_EUR.format('t')}")


def _by_product(db, query, span):
    policy, value, source = query
    return {row[0] or "": row[1] or 0 for row in db.execute(f"SELECT {_product(policy)} AS product, {value} FROM {source} GROUP BY 1", span)}


def _merged(db, span):
    """Zusammengeführte Kunden zum Kenntnisstand, sie haben ein gemeinsames Konto."""
    targets = dict(db.execute("""
        SELECT m.source_id, m.target_id FROM customer_merges m WHERE m.recorded_at <= :known
          AND NOT EXISTS (SELECT 1 FROM customer_merge_reversals r WHERE r.merge_id = m.id AND r.recorded_at <= :known) ORDER BY m.recorded_at""", span).fetchall())

    def root(customer):
        seen = set()
        while customer in targets and customer not in seen:
            seen.add(customer)
            customer = targets[customer]
        return customer
    return root


def _accounts(db, span):
    """Offene Beiträge und Guthaben. Beide stehen getrennt, denn ein Guthaben gleicht keine Schuld eines anderen Kunden aus."""
    root, balances, products = _merged(db, span), defaultdict(int), {}
    for row in db.execute(f"""
        SELECT policy_id, customer_id, SUM(cents) AS balance, {_product('b.policy_id')} AS product FROM (
            SELECT t.policy_id, t.customer_id, {_cents('t.amount')} AS cents FROM {_INVOICE} WHERE {_BOOKED.format(':end')}
            UNION ALL SELECT t.policy_id, t.customer_id, -{_cents('t.amount')} FROM {_PAYMENT} WHERE {_BOOKED.format(':end')}) b
        GROUP BY policy_id, customer_id HAVING SUM(cents) <> 0""", span):
        balances[row["policy_id"], root(row["customer_id"])] += row["balance"]
        products[row["policy_id"]] = row["product"] or ""
    result = {"premium_open": defaultdict(int), "customer_credit": defaultdict(int)}
    for (policy, _), balance in balances.items():
        result["premium_open" if balance > 0 else "customer_credit"][products[policy]] += abs(balance)
    return {code: dict(values) for code, values in result.items()}


def measure(db, quarter, known_at):
    """Werte je Kennzahl und Produkt. Ohne zuordenbaren Vertrag ist das Produkt leer."""
    span = quarter.span(known_at)
    result = {code: _by_product(db, query, span) for code, query in _QUERIES.items()} | _accounts(db, span)
    opening = _by_product(db, _OPENING_RESERVE, span)
    parts = ((result["claims_paid"], 1), (result["claims_repaid"], -1), (result["claims_reserve"], 1), (opening, -1))
    result["claims_expense"] = {product: sum(sign * values.get(product, 0) for values, sign in parts) for product in {key for values, _ in parts for key in values}}
    return result


def gaps(db, quarter, known_at):
    """Einträge, die in den Kennzahlen fehlen oder unvollständig sind, als ``(Anzahl, Text)``."""
    span = quarter.span(known_at)
    count = lambda query: db.execute(query, span).fetchone()[0]
    foreign = sum(count(f"SELECT COUNT(*) FROM {table} t WHERE t.effective_at < :end AND {_KNOWN.format('t')} AND t.currency <> '{CURRENCY}'") for table in (
        "invoices", "payments", "claim_payments", "claim_repayments", "claim_reserves", "proceeding_costs", "proceeding_reserves"))
    found = (
        (count(f"SELECT COUNT(*) FROM {_INVOICE} WHERE t.effective_at < :end AND {_KNOWN.format('t')} AND t.net_amount IS NULL"),
         "Rechnungen ohne ausgewiesene Versicherungsteuer. Sie fehlen in den Beiträgen ohne Steuer und in den Beitragsüberträgen."),
        (count(f"""SELECT COUNT(*) FROM claim_items t WHERE t.recorded_at < :end_stamp AND {_KNOWN.format('t')}
                   AND NOT EXISTS (SELECT 1 FROM claim_reserves r WHERE r.item_id = t.id AND r.effective_at < :end AND r.recorded_at <= :known)"""),
         "Teilschäden ohne Reserve. Die Schadenreserve ist zu niedrig."),
        (foreign, f"Buchungen in einer anderen Währung als {CURRENCY}. Sie fehlen in allen Beträgen."),
    )
    return [item for item in found if item[0]]


def has_contracts(db, quarter, known_at):
    """Ob es bis zum Ende des Quartals schon einen Vertrag gab."""
    return db.execute(f"SELECT 1 FROM ({_COVER}) t WHERE t.first < :end LIMIT 1", quarter.span(known_at)).fetchone() is not None


def first_day(db, known_at):
    """Erster Tag mit Versicherungsschutz im Bestand oder ``None``."""
    return db.execute(f"SELECT MIN(first) FROM ({_COVER})", {"known": known_at}).fetchone()[0]
