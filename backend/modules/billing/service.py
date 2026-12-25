"""Beitragsrechnungen, Nachbelastungen und Gutschriften innerhalb der Vertragstransaktion."""
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import uuid4

from . import installments
from ..policies import holders, renewals, tariffs
from ..policies.periods import one_year_later as _one_year_later
from ..products import insurance_tax
from ...database.clock import business_day

PAYMENT_DAYS = 14
FOLLOW_UP_RULESET = "follow-up-demo-v1"
FOLLOW_UP_LEAD_DAYS = 30


def _next_number(db, year):
    count = db.execute("SELECT COUNT(*) FROM invoices WHERE number LIKE ?", (f"RE-{year}-%",)).fetchone()[0]
    return f"RE-{year}-{count + 1:06d}"


def _with_surcharge(amount, percent):
    return amount * (100 + Decimal(percent or 0)) / 100


def premium_for_period(annual, start, contract_end=None, surcharge="0"):
    """Jahresbeitrag, bei kürzerer Vertragslaufzeit taggenau anteilig. Ende ist ausschließlich."""
    full_end = _one_year_later(start)
    end = min(full_end, contract_end) if contract_end else full_end
    amount = _with_surcharge(Decimal(annual) * (end - start).days / (full_end - start).days, surcharge)
    return str(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)), end


def _tax_terms(db, policy_id, period_from, day):
    """Steuersatz der Sparte zum maßgeblichen Tag, der ersten Fälligkeit der Beitragsrechnung."""
    rules = tariffs.at(db, policy_id, period_from).tax_rules
    if rules is None:
        raise ValueError("Für dieses Produkt fehlt die Regel zur Versicherungsteuer.")
    return str(rules.percent_at(date.fromisoformat(day))), rules.version


def _tax_statement(gross, tax, terms):
    return {"net_amount": str(Decimal(gross) - tax), "tax_rate": terms[0], "tax_amount": str(tax), "tax_ruleset": terms[1]}


def _insert(db, **values):
    values["id"] = str(uuid4())
    values["effective_at"] = business_day(values["recorded_at"])
    values["number"] = _next_number(db, values["effective_at"][:4])
    columns = ", ".join(values)
    db.execute(f"INSERT INTO invoices ({columns}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))
    return values


def _insert_premium(db, terms, due, *, end=None, **values):
    """Beitragsrechnung mit ihrer Zahlweise und bei unterjähriger Zahlung mit Raten."""
    tax = _tax_terms(db, values["policy_id"], values["period_from"], str(due))
    values.update(_tax_statement(values["amount"], insurance_tax.included(values["amount"], Decimal(tax[0])), tax))
    invoice = _insert(db, kind="premium", due_date=str(due), related_invoice_id=None,
                      payment_frequency=terms["frequency"], surcharge_percent=terms["surcharge_percent"],
                      payment_ruleset=terms["ruleset"], **values)
    return dict(invoice, installments=installments.store(db, invoice, terms["frequency"], due, end))


def create_premium_invoice(db, policy, quote, recorded):
    """Erstrechnung für das erste Versicherungsjahr. ``policy`` ist der Stand bei Policierung."""
    start = date.fromisoformat(policy["effective_at"])
    end = date.fromisoformat(policy["effective_until"]) if policy.get("effective_until") else None
    terms = installments.terms_at(db, policy["policy_id"], start)
    amount, period_end = premium_for_period(quote["premium"], start, end, terms["surcharge_percent"])
    due = max(start, date.fromisoformat(business_day(recorded)) + timedelta(days=PAYMENT_DAYS))
    return _insert_premium(db, terms, due, policy_id=policy["policy_id"], customer_id=policy["customer_id"], recorded_at=recorded,
                           period_from=str(start), period_to=str(period_end), amount=amount,
                           currency=quote["currency"], calculation_id=policy.get("calculation_id"))


def _segments(db, policy_id, start, end, surcharge=None, year_start=None):
    """Aktive Zeitabschnitte nach heutigem Kenntnisstand. Gleiche Beiträge werden zusammengefasst.

    ``year_start`` ist der Beginn des Versicherungsjahres, wenn der Abschnitt erst später beginnt.
    """
    year_start = year_start or start
    year_end = _one_year_later(year_start)
    spans = []
    for row in db.execute("""
        SELECT i.business_valid_from, i.business_valid_to, i.version_id, COALESCE(c.premium, a.premium) AS premium
        FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
        LEFT JOIN policy_premium_calculations c ON c.id = json_extract(v.snapshot, '$.policy_calculation_id')
        LEFT JOIN application_calculations a ON a.id = json_extract(v.snapshot, '$.calculation_id')
        WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND json_extract(v.snapshot, '$.status') = 'active'
        ORDER BY i.business_valid_from
    """, (policy_id,)):
        first = max(start, date.fromisoformat(row["business_valid_from"]))
        last = min(end, date.fromisoformat(row["business_valid_to"])) if row["business_valid_to"] else end
        if first >= last:
            continue
        if row["premium"] is None:
            raise ValueError("Für einen Vertragsstand fehlt die Beitragsberechnung.")
        if spans and spans[-1]["period_to"] == first and Decimal(spans[-1]["annual_premium"]) == Decimal(row["premium"]):
            spans[-1]["period_to"] = last
        else:
            spans.append({"version_id": row["version_id"], "period_from": first, "period_to": last,
                          "annual_premium": row["premium"]})
    for span in spans:
        days = (span["period_to"] - span["period_from"]).days
        amount = _with_surcharge(Decimal(span["annual_premium"]) * days / (year_end - year_start).days, surcharge)
        span.update(period_from=str(span["period_from"]), period_to=str(span["period_to"]),
                    amount=str(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)))
    return spans


def _store_segments(db, invoice_id, segments, recorded):
    db.executemany("""
        INSERT INTO invoice_segments
        (invoice_id, version_id, recorded_at, period_from, period_to, annual_premium, amount)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, [(invoice_id, s["version_id"], recorded, s["period_from"], s["period_to"],
           s["annual_premium"], s["amount"]) for s in segments])


_LAST_PERIOD = """
    SELECT l.*, ({agreed}) AS contract_end
    FROM (SELECT policy_id, currency, MAX(period_to) AS period_to FROM invoices
          WHERE kind = 'premium' {policy} GROUP BY policy_id) l
    WHERE l.period_to <= ? AND EXISTS (
        SELECT 1 FROM policy_time_intervals t JOIN policy_versions v ON v.id = t.version_id
        WHERE t.policy_id = l.policy_id AND t.technical_valid_to IS NULL
          AND json_extract(v.snapshot, '$.status') = 'active'
          AND (t.business_valid_to IS NULL OR t.business_valid_to > l.period_to))
"""


def _horizon(today):
    return str(date.fromisoformat(today) + timedelta(days=FOLLOW_UP_LEAD_DAYS))


def policies_due_for_follow_up(db, today):
    """Verträge mit Versicherungsschutz nach dem letzten berechneten Zeitraum, der bald endet oder beendet ist."""
    return [row["policy_id"] for row in db.execute(
        _LAST_PERIOD.format(policy="", agreed=renewals.AGREED_END.format("l.policy_id")) + " ORDER BY l.policy_id", (_horizon(today),))]


def create_follow_up_invoices(db, policy_id, today, recorded):
    """Rechnet alle fehlenden Versicherungsjahre bis zum Vorlauf ab, je Jahr eine Rechnung."""
    result = []
    while True:
        last = db.execute(_LAST_PERIOD.format(policy="AND policy_id = ?", agreed=renewals.AGREED_END.format("l.policy_id")), (policy_id, _horizon(today))).fetchone()
        if not last:
            return result
        start = date.fromisoformat(last["period_to"])
        end = _one_year_later(start)
        if last["contract_end"]:
            end = min(end, date.fromisoformat(last["contract_end"]))
        terms = installments.terms_at(db, policy_id, start)
        invoices = _bill_holders(db, policy_id, start, end, terms, last["currency"], recorded)
        if not invoices:
            return result
        result += invoices


def _bill_holders(db, policy_id, start, end, terms, currency, recorded):
    """Je Versicherungsnehmer eine Beitragsrechnung für seinen Teil des Versicherungsjahres, sofern sie noch fehlt."""
    result = []
    for tenure in holders.tenures(db, policy_id):
        first = max(start, date.fromisoformat(tenure["from"]))
        last = min(end, date.fromisoformat(tenure["to"])) if tenure["to"] else end
        if first >= last or db.execute("""
            SELECT 1 FROM invoices WHERE policy_id = ? AND customer_id = ? AND kind = 'premium' AND period_from = ?
        """, (policy_id, tenure["customer_id"], str(first))).fetchone():
            continue
        segments = _segments(db, policy_id, first, last, terms["surcharge_percent"], start)
        if not segments:
            continue
        amount = sum((Decimal(segment["amount"]) for segment in segments), Decimal("0.00"))
        due = max(first, date.fromisoformat(business_day(recorded)) + timedelta(days=PAYMENT_DAYS))
        # Der Zeitraum reicht bis zum Jahresende: Entfällt ein geplanter Wechsel, schuldet derselbe Kunde den Rest.
        invoice = _insert_premium(db, terms, due, end=last, policy_id=policy_id, customer_id=tenure["customer_id"],
                                  recorded_at=recorded, period_from=str(first), period_to=str(end), amount=str(amount),
                                  currency=currency, calculation_id=None)
        _store_segments(db, invoice["id"], segments, recorded)
        result.append(dict(invoice, segments=segments))
    return result


def _bill_new_holders(db, policy_id, recorded):
    """Berechnet Kunden, die während eines bereits berechneten Versicherungsjahres übernommen haben."""
    result = []
    for year in db.execute("""
        SELECT MIN(period_from) AS start, period_to FROM invoices WHERE policy_id = ? AND kind = 'premium'
        GROUP BY period_to ORDER BY period_to
    """, (policy_id,)).fetchall():
        base = db.execute("""
            SELECT payment_frequency, surcharge_percent, payment_ruleset, currency FROM invoices
            WHERE policy_id = ? AND kind = 'premium' AND period_from = ? ORDER BY recorded_at, rowid LIMIT 1
        """, (policy_id, year["start"])).fetchone()
        terms = {"frequency": base["payment_frequency"] or installments.DEFAULT["frequency"],
                 "surcharge_percent": base["surcharge_percent"], "ruleset": base["payment_ruleset"]}
        result += _bill_holders(db, policy_id, date.fromisoformat(year["start"]), date.fromisoformat(year["period_to"]),
                                terms, base["currency"], recorded)
    return result


def _owed_segments(db, policy_id, premium, spans):
    """Abschnitte, die der Rechnungsempfänger innerhalb des berechneten Zeitraums selbst schuldet."""
    tenure = holders.tenure_at(spans, premium["period_from"])
    if tenure["customer_id"] != premium["customer_id"]:
        return []
    year_start = db.execute("SELECT MIN(period_from) FROM invoices WHERE policy_id = ? AND kind = 'premium' AND period_to = ?",
                            (policy_id, premium["period_to"])).fetchone()[0]
    end = min(premium["period_to"], tenure["to"]) if tenure["to"] else premium["period_to"]
    return _segments(db, policy_id, date.fromisoformat(premium["period_from"]), date.fromisoformat(end),
                     premium["surcharge_percent"], date.fromisoformat(year_start))


def _chain(db, policy_id, customer_id, period_from):
    """Rechnung, Nachbelastungen, Gutschriften und Verzicht zu einem Zeitraum und Kunden, die älteste zuerst."""
    return db.execute("""
        SELECT id, kind, amount FROM invoices WHERE policy_id = ? AND customer_id = ? AND period_from = ? ORDER BY recorded_at, rowid
    """, (policy_id, customer_id, period_from)).fetchall()


def _sum(rows):
    return sum((Decimal(row["amount"]) for row in rows), Decimal(0))


def waivable(db, invoice_id):
    """Noch berechneter Betrag des Zeitraums, zu dem diese Rechnung gehört."""
    row = db.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
    return row and max(_sum(_chain(db, row["policy_id"], row["customer_id"], row["period_from"])), Decimal(0))


def waive(db, invoice_id, amount, recorded):
    """Verzichtet auf einen Teil des Beitrags. Ein späterer Ausgleich fordert ihn nicht erneut."""
    source = db.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
    chain = _chain(db, source["policy_id"], source["customer_id"], source["period_from"])
    billed = _sum(chain)
    if not 0 < amount <= billed:
        raise ValueError(f"Der Verzicht muss über null und höchstens {max(billed, Decimal('0.00'))} {source['currency']} betragen.")
    terms = ((source["tax_rate"], source["tax_ruleset"]) if source["tax_rate"] is not None else
             _tax_terms(db, source["policy_id"], source["period_from"], source["due_date"]))
    tax = insurance_tax.included(billed - amount, Decimal(terms[0])) - insurance_tax.included(billed, Decimal(terms[0]))
    return _insert(db, kind="goodwill", recorded_at=recorded, due_date=business_day(recorded), amount=str(-amount), related_invoice_id=chain[-1]["id"],
                   **{key: source[key] for key in ("policy_id", "customer_id", "period_from", "period_to", "currency", "calculation_id")},
                   **_tax_statement(-amount, tax, terms))


def settle(db, policy_id, recorded, limit=None):
    """Gleicht jeden berechneten Zeitraum an den aktuellen Vertragsstand an.

    Der Unterschied zwischen geschuldetem und bisher berechnetem Beitrag wird als Nachbelastung oder
    Gutschrift erfasst. Ohne Unterschied entsteht nichts, ein erneuter Aufruf ist daher folgenlos.
    Jeder Ausgleich verweist auf die vorherige Rechnung desselben Zeitraums und Kunden. Nach einem Wechsel des
    Versicherungsnehmers schuldet jeder nur seine Zeit. Ein Verzicht mindert den geschuldeten Beitrag. ``limit`` begrenzt nach einem Widerruf die Summe aller Zeiträume.
    """
    result, spans = [], holders.tenures(db, policy_id)
    for premium in db.execute("SELECT * FROM invoices WHERE policy_id = ? AND kind = 'premium' ORDER BY number",
                              (policy_id,)).fetchall():
        chain = _chain(db, policy_id, premium["customer_id"], premium["period_from"])
        billed = _sum(chain)
        segments = _owed_segments(db, policy_id, premium, spans)
        full = sum((Decimal(segment["amount"]) for segment in segments), Decimal("0.00"))
        owed = full if limit is None else min(full, limit)
        limit = None if limit is None else limit - owed
        reduced, waived = owed < full, -_sum(row for row in chain if row["kind"] == "goodwill")
        owed = max(owed - waived, Decimal("0.00"))
        difference = owed - billed
        if not difference:
            continue
        today = date.fromisoformat(business_day(recorded))
        due = (today if difference < 0 else
               max(date.fromisoformat(premium["period_from"]), today + timedelta(days=PAYMENT_DAYS)))
        terms = ((premium["tax_rate"], premium["tax_ruleset"]) if premium["tax_rate"] is not None else
                 _tax_terms(db, policy_id, premium["period_from"], premium["due_date"]))
        # Differenz zweier Steuerbeträge, damit sich Rundungen über mehrere Korrekturen nicht aufsummieren.
        tax = insurance_tax.included(owed, Decimal(terms[0])) - insurance_tax.included(billed, Decimal(terms[0]))
        invoice = _insert(db, policy_id=policy_id, customer_id=premium["customer_id"], kind="credit" if difference < 0 else "adjustment",
                          recorded_at=recorded, due_date=str(due), period_from=premium["period_from"],
                          period_to=premium["period_to"], amount=str(difference), currency=premium["currency"],
                          calculation_id=premium["calculation_id"], related_invoice_id=chain[-1]["id"],
                          **_tax_statement(difference, tax, terms))
        _store_segments(db, invoice["id"], segments, recorded)
        result.append(dict(invoice, segments=segments, owed=str(owed), billed=str(billed), limited=reduced))
    return result + _bill_new_holders(db, policy_id, recorded)


def list_invoices(db, policy_id):
    return [dict(row) for row in db.execute("""
        SELECT id, customer_id, number, kind, recorded_at, due_date, period_from, period_to, amount, currency,
               net_amount, tax_rate, tax_amount, related_invoice_id
        FROM invoices WHERE policy_id = ? ORDER BY number
    """, (policy_id,))]
