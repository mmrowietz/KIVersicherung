"""Vertragsänderungen, Storno und Vertragsabfragen."""
import json
from datetime import date, timedelta

from . import application_calculations as calculations
from . import clock, consequences
from .cancellation_journal import cancelled_by as _cancelled_by, current_cancellation, replaced_cancellation
from .clock import effective_date, recorded_cutoff
from .store import open_store
from ..modules.claims import repository as claims
from ..modules.customers import identity
from ..modules.customers.privacy import measures
from ..modules.customers import repository as customers
from ..modules.disclosure import journal as disclosures, risk_end
from ..modules.policies import adjustments, cancellations, endorsements, holders, renewals, tariffs
from .rules_store import _termination_request, _reference_calculation, _check_policy_span


def _check_own_period(db, policy_id, customer_id, effective, *, ending=False):
    """Ein Kunde ändert den Vertrag nur für die Zeit, in der er Versicherungsnehmer ist."""
    if customer_id is None:
        return
    span = holders.tenure_at(holders.tenures(db, policy_id), clock.today())
    if not holders.same(db, span["customer_id"], customer_id) or effective < span["from"] or (
            span["to"] and (effective > span["to"] if ending else effective >= span["to"])):
        raise ValueError("Zu diesem Datum sind Sie nicht Versicherungsnehmer dieses Vertrags.")


def change_policy(policy_id, changes, effective, reason, path=None, *, customer_id=None):
    effective = effective_date(effective)
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        _check_own_period(db, policy_id, customer_id, effective)
        require_living_holder(db, policy_id)
        event = tariffs.at(db, policy_id, effective).business_events.resolve("household_change", "customer", "change")
        context = consequences.Context(policy_id, clock.utc_now(), {"effective_at": effective},
                                       change={"values": changes, "reason": reason})
        consequences.apply(db, event, context)
        return context.change["result"]


def policy_changes(policy_id, path=None, *, customer_id=None):
    """Mit ``customer_id`` nur Änderungen aus der Zeit dieses Kunden."""
    with open_store(path) as db:
        if not db.execute("SELECT 1 FROM issued_policies WHERE id = ?", (policy_id,)).fetchone():
            raise ValueError("Police nicht gefunden.")
        owners = holders.change_owners(db, policy_id)
        own = {key for key, owner in owners.items() if customer_id is None or holders.same(db, owner, customer_id)}
        result = {
            "changes": [dict(row) for row in db.execute(
                "SELECT * FROM policy_changes WHERE policy_id = ? ORDER BY recorded_at, id", (policy_id,))],
            "evaluations": [dict(row) for row in db.execute("""
                SELECT e.* FROM policy_change_evaluations e JOIN policy_changes c ON c.id = e.change_id
                WHERE c.policy_id = ? ORDER BY e.recorded_at, e.id
            """, (policy_id,))],
            "calculations": [dict(row) for row in db.execute("""
                SELECT * FROM policy_premium_calculations WHERE policy_id = ? ORDER BY recorded_at, id
            """, (policy_id,))],
        }
        hidden = () if customer_id is None else ("change_code",)
        return {"changes": [{key: value for key, value in row.items() if key not in hidden}
                            for row in result["changes"] if row["id"] in own],
                "evaluations": [row for row in result["evaluations"] if row["change_id"] in own],
                "calculations": [calculations.unpack(row) for row in result["calculations"] if row["change_id"] in own]}


def require_living_holder(db, policy_id):
    """Während einer Todesfallmeldung ändern nur Fortführung oder Rücknahme den Vertrag. Gelöschte Zeiträume bleiben."""
    if endorsements.erased_at(db, policy_id, clock.today()):
        raise ValueError(endorsements.ERASED)
    if _cancelled_by(current_cancellation(db, policy_id)) == "death":
        raise ValueError("Der Vertrag endet durch eine Todesfallmeldung. Nur deren Rücknahme hebt das auf.")
    measures.require_open(db, holders.holder_at(db, policy_id, clock.today()))


def open_cancellation(db, policy_id, effective):
    """Gemeinsame Prüfungen jeder Kündigung. Liefert Erststand, Kunde und ob ein früheres Ende ersetzt wird."""
    issue_row = db.execute(
        "SELECT * FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'", (policy_id,)
    ).fetchone()
    if issue_row is None:
        raise ValueError("Police nicht gefunden.")
    if db.execute("SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'application_revocation'",
                  (policy_id,)).fetchone():
        raise ValueError("Der Neugeschäftsantrag wurde widerrufen.")
    require_living_holder(db, policy_id)
    if _cancelled_by(current_cancellation(db, policy_id)) == "insurer":
        raise ValueError("Der Versicherer hat den Vertrag bereits gekündigt.")
    if effective < issue_row["effective_at"]:
        raise ValueError("Das Stornodatum darf nicht vor dem Versicherungsbeginn liegen.")
    end = renewals.agreed_end(db, policy_id)
    # Zum vereinbarten Ende selbst ist eine Kündigung nur nötig, wenn sich der Vertrag sonst verlängert.
    if end and (effective > end or (effective == end and not renewals.renews(db, policy_id))):
        raise ValueError("Das Stornodatum muss vor dem vereinbarten Vertragsende liegen.")
    current = holders.tenure_at(holders.tenures(db, policy_id), clock.today())
    if current["from"] > issue_row["effective_at"] and effective < current["from"]:
        raise ValueError("Der Vertrag kann nicht vor dem bereits wirksamen Wechsel des Versicherungsnehmers enden.")
    customer_id = _check_policy_span(db, policy_id, issue_row["effective_at"], effective)
    previous = db.execute(
        "SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'cancellation'", (policy_id,)
    ).fetchone() is not None
    return issue_row, customer_id, previous


def cancel(policy_id, effective, path=None, reason=None, *, customer_id=None):
    """Kündigung durch den Kunden."""
    effective = effective_date(effective)
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        _check_own_period(db, policy_id, customer_id, effective, ending=True)
        issue_row, customer_id, previous = open_cancellation(db, policy_id, effective)
        recorded = clock.utc_now()
        issue_snapshot = json.loads(issue_row["snapshot"])
        product = tariffs.at(db, policy_id, clock.business_day(recorded))  # Es gelten die Fristen am Tag der Kündigung.
        event = product.business_events.resolve("customer_cancellation", "customer")
        terms, catalog = product.termination_terms, product.termination_reasons
        selected = catalog.resolve("cancellation", reason)
        deadline = (date.fromisoformat(effective) + timedelta(days=terms.cancellation_backdating_days)
                    if effective < clock.business_day(recorded) else
                    date.fromisoformat(effective) - timedelta(days=terms.cancellation_notice_days))
        problem = cancellations.day_problem(db, policy_id, product, effective, clock.business_day(recorded))
        allowed = problem is None and terms.cancellation_allowed(recorded, effective)
        message = ("Die produktbezogene Stornofrist ist eingehalten." if allowed else
                   problem or "Das Stornodatum verletzt die produktbezogene Vor- oder Rückdatierungsfrist.")
        application_id = db.execute("SELECT application_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]
        _termination_request(db, application_id, policy_id, event.code, recorded, effective, deadline,
                             terms.version, "accepted" if allowed else "rejected", message, selected, catalog)
        if not allowed:
            db.commit()
            raise ValueError(message)
        snapshot = dict(_reference_calculation(db, issue_snapshot), customer_id=customer_id, status="cancelled",
                        effective_at=effective, recorded_at=recorded, cancellation_reason=selected.label,
                        cancellation_reason_code=selected.code, reason_catalog_version=catalog.version,
                        termination_ruleset=terms.version, cancelled_by="customer")
        return consequences.apply(db, event, consequences.Context(policy_id, recorded, snapshot, previous))


def _disclosure_termination(db, policy_id, start, cancellation, today):
    """Kündigungsrecht ohne Frist nach einer Anpassung um mehr als 10 Prozent (§ 19 Abs. 6, § 25 Abs. 2 VVG), sonst ``None``."""
    right, day = disclosures.termination_right(db, policy_id, today), risk_end.first_day(start, today)
    return None if right is None or cancellation and cancellation["effective_at"] <= day else {"terminable_until": right["terminable_until"], "contract_day": day}


def _special_termination(db, policy_id, today):
    """Letzte mitgeteilte Beitragserhöhung und der Grund, aus dem keine Sonderkündigung mehr möglich ist."""
    right = adjustments.last_increase(db, policy_id)
    if right is None:
        return None, "Für diesen Vertrag besteht kein Sonderkündigungsrecht."
    if today > right["terminable_until"]:
        return right, f"Das Sonderkündigungsrecht ist am {right['terminable_until']} abgelaufen."
    cancellation = current_cancellation(db, policy_id)
    if cancellation and (cancellation["effective_at"] <= right["effective_at"] or _cancelled_by(cancellation) in ("insurer", "death")):
        return right, "Das Vertragsende steht bereits fest."
    if not tariffs.matches(tariffs.at(db, policy_id, right["effective_at"]), right):
        return right, "Die Beitragserhöhung gilt nach dem Tarifwechsel nicht mehr."
    return right, None


def cancel_after_increase(policy_id, path=None, *, customer_id=None):
    """Kündigung zum Anpassungstag. Statt der üblichen Frist gilt die Frist ab der Mitteilung."""
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        right, problem = _special_termination(db, policy_id, clock.business_day(recorded))
        if right is None:
            raise ValueError(problem)
        day = right["effective_at"]
        _check_own_period(db, policy_id, customer_id, day, ending=True)
        issue_row, holder_id, previous = open_cancellation(db, policy_id, day)
        catalog = tariffs.at(db, policy_id, clock.business_day(recorded)).business_events
        event = catalog.resolve("special_cancellation", "customer")
        application_id = db.execute("SELECT application_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]
        _termination_request(db, application_id, policy_id, event.code, recorded, day, right["terminable_until"],
                             catalog.version, "rejected" if problem else "accepted",
                             problem or "Die Frist ab der Mitteilung ist eingehalten.", event, catalog)
        if problem:
            db.commit()
            raise ValueError(problem)
        snapshot = dict(_reference_calculation(db, json.loads(issue_row["snapshot"])), customer_id=holder_id,
                        status="cancelled", effective_at=day, recorded_at=recorded, cancellation_reason=event.label,
                        cancellation_reason_code=event.code, reason_catalog_version=catalog.version,
                        termination_ruleset=catalog.version, cancelled_by="customer")
        return consequences.apply(db, event, consequences.Context(policy_id, recorded, snapshot, previous))


def _claim_termination(db, policy_id, today):
    """Kündigungsrecht nach einem Schaden und der Grund, aus dem es heute nicht besteht."""
    members = identity.members(db, holders.holder_at(db, policy_id, today))
    decided, sued = claims.last_decision(db, policy_id, members), claims.defence_since(db, policy_id, members, today)
    if decided is None and sued is None:
        return None, "Zu diesem Vertrag ist über keinen Schaden entschieden, der ein Kündigungsrecht begründet."
    since = max(clock.business_day(decided) if decided else "", sued or "")
    right = cancellations.after_claim(db, policy_id, tariffs.at(db, policy_id, today), since, today)
    if today > right["terminable_until"]:
        return right, f"Das Kündigungsrecht nach dem Schaden ist am {right['terminable_until']} abgelaufen."
    cancellation = current_cancellation(db, policy_id)
    if cancellation:
        # Eine eigene Kündigung lässt sich nur durch ein früheres Ende ersetzen.
        right["latest"] = min(right["latest"], cancellations.withdrawable_until(cancellation))
    if right["latest"] < right["earliest"] or _cancelled_by(cancellation) in ("insurer", "death"):
        return right, "Das Vertragsende steht bereits fest."
    return right, None


def cancel_after_claim(policy_id, effective, path=None, *, customer_id=None, actor=None):
    """Kündigung durch den Kunden nach der Entscheidung über einen Schaden, ohne die übliche Vorfrist."""
    effective = effective_date(effective)
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        _first_issue(db, policy_id)
        right, problem = _claim_termination(db, policy_id, today)
        if right is None:
            raise ValueError(problem)
        _check_own_period(db, policy_id, customer_id, effective, ending=True)
        issue_row, holder_id, previous = open_cancellation(db, policy_id, effective)
        if problem is None and not right["earliest"] <= effective <= right["latest"]:
            problem = f"Nach einem Schaden ist die Kündigung vom {right['earliest']} bis zum {right['latest']} möglich."
        product = tariffs.at(db, policy_id, today)
        catalog, terms = product.business_events, product.termination_terms
        event = catalog.resolve("customer_after_claim", "customer")
        _termination_request(db, _application_of(db, policy_id), policy_id, event.code, recorded, effective, right["terminable_until"],
                             terms.version, "rejected" if problem else "accepted",
                             problem or "Die Frist nach der Entscheidung über den Schaden ist eingehalten.", event, catalog, actor)
        if problem:
            db.commit()
            raise ValueError(problem)
        snapshot = dict(_reference_calculation(db, json.loads(issue_row["snapshot"])), customer_id=holder_id,
                        status="cancelled", effective_at=effective, recorded_at=recorded, cancellation_reason=event.label,
                        cancellation_reason_code=event.code, reason_catalog_version=catalog.version,
                        termination_ruleset=terms.version, cancelled_by="customer")
        return consequences.apply(db, event, consequences.Context(policy_id, recorded, snapshot, previous))


def _application_of(db, policy_id):
    return db.execute("SELECT application_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]


def _first_issue(db, policy_id):
    """Beginn des Vertrags."""
    row = db.execute("SELECT effective_at FROM policy_versions WHERE policy_id = ? AND change_key = 'issue'", (policy_id,)).fetchone()
    if row is None:
        raise ValueError("Police nicht gefunden.")
    return row["effective_at"]


def _withdrawal_problem(db, policy_id, cancellation, today, by_customer, restored=None):
    """Grund, aus dem die Kündigung bestehen bleibt, sonst ``None``."""
    if by_customer and _cancelled_by(cancellation) == "insurer":
        return "Eine Kündigung durch den Versicherer kann nur dieser zurücknehmen."
    until = cancellations.withdrawable_until(cancellation)
    if by_customer and today > until:
        return f"Der Vertrag ist beendet. Eine Rücknahme war bis zum {until} möglich."
    try:
        _check_policy_span(db, policy_id, _first_issue(db, policy_id), restored["effective_at"] if restored else renewals.agreed_end(db, policy_id))
    except ValueError as error:
        return str(error)
    return None


def _withdrawable_until(db, policy_id, cancellation, today):
    """Letzter Tag für die Rücknahme durch den Kunden, ``None`` ohne dieses Recht."""
    if cancellation is None or _cancelled_by(cancellation) != "customer" or _withdrawal_problem(db, policy_id, cancellation, today, True):
        return None
    return cancellations.withdrawable_until(cancellation)


def withdraw_in(db, policy_id, recorded, *, by_customer=False, actor=None, reason=None):
    """Rücknahme in der Transaktion des Aufrufers. Liefert den Vertragsstand und den Grund einer gespeicherten Ablehnung.

    Hatte die Kündigung des Versicherers eine des Kunden ersetzt, gilt diese wieder.
    """
    previous = current_cancellation(db, policy_id)
    if previous is None:
        raise ValueError("Keine zurücknehmbare Stornoänderung vorhanden.")
    require_living_holder(db, policy_id)
    today = clock.business_day(recorded)
    restored = replaced_cancellation(db, policy_id) if _cancelled_by(previous) == "insurer" else None
    problem = _withdrawal_problem(db, policy_id, previous, today, by_customer, restored)
    catalog = tariffs.at(db, policy_id, today).business_events
    event = catalog.resolve("cancellation_withdrawal", "customer", "change")
    _termination_request(db, _application_of(db, policy_id), policy_id, event.code, recorded, previous["effective_at"],
                         cancellations.withdrawable_until(previous) if by_customer else None, catalog.version,
                         "rejected" if problem else "accepted",
                         problem or reason or ("Der Vertrag läuft noch, der Versicherer stimmt der Rücknahme vorab zu." if by_customer
                                               else "Der Versicherer hat die Rücknahme erfasst."), event, catalog, actor)
    if problem:
        return None, problem
    return consequences.apply(db, event, consequences.Context(
        policy_id, recorded, {"effective_at": previous["effective_at"]}, change={"cancellation": previous, "restored": restored})), None


def withdraw_cancellation(policy_id, path=None, *, by_customer=False, actor=None):
    """Rücknahme einer Kündigung. Kunden nehmen nur ihre eigene zurück, solange der Vertrag läuft."""
    with open_store(path) as db:
        db.execute("BEGIN IMMEDIATE")
        result, problem = withdraw_in(db, policy_id, clock.utc_now(), by_customer=by_customer, actor=actor)
        if problem:
            db.commit()
            raise ValueError(problem)
        return result


def agree_to_end(db, policy_id, code, effective, deadline, recorded, actor, reason):
    """Vertragsende auf Wunsch des Kunden, dem der Versicherer außerhalb der üblichen Frist zustimmt. ``code`` nennt die Art der Kündigung."""
    issue_row, customer_id, previous = open_cancellation(db, policy_id, effective)
    product = tariffs.at(db, policy_id, clock.business_day(recorded))
    catalog, terms = product.business_events, product.termination_terms
    event = catalog.resolve(code, "customer")
    _termination_request(db, _application_of(db, policy_id), policy_id, event.code, recorded, effective, deadline, terms.version,
                         "accepted", reason, event, catalog, actor)
    snapshot = dict(_reference_calculation(db, json.loads(issue_row["snapshot"])), customer_id=customer_id, status="cancelled",
                    effective_at=effective, recorded_at=recorded, cancellation_reason=event.label, cancellation_reason_code=event.code,
                    reason_catalog_version=catalog.version, termination_ruleset=terms.version, cancelled_by="customer")
    return consequences.apply(db, event, consequences.Context(policy_id, recorded, snapshot, previous))


def _own_snapshot(db, first, customer_id):
    """Prüft, ob ein Vertragsstand aus der Zeit dieses Kunden stammt. Ohne Kunde sind alle sichtbar."""
    return lambda snapshot: customer_id is None or holders.same(db, snapshot.get("customer_id") or first, customer_id)


def _first_holder(db, policy_id):
    row = db.execute("SELECT customer_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()
    return row and row[0]


def _cause(row, customer_id):
    """Anlass der Bewegung, nur intern. Er könnte einem Kunden den Tod eines anderen Versicherungsnehmers verraten."""
    return {"change_code": row["change_code"], "change_label": row["change_label"]} if customer_id is None else {}


def policy_intervals(policy_id, path=None, *, customer_id=None):
    with open_store(path) as db:
        own = _own_snapshot(db, _first_holder(db, policy_id), customer_id)
        rows = db.execute("""
            SELECT i.*, t.label AS change_label, v.change_key, v.recorded_at, v.snapshot
            FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id JOIN change_types t ON t.code = i.change_code
            WHERE i.policy_id = ?
            ORDER BY i.technical_valid_from, i.business_valid_from
        """, (policy_id,)).fetchall()
    return [{
        "version_id": row["version_id"], "change_key": row["change_key"],
        "source_recorded_at": row["recorded_at"],
        "technical_valid_from": row["technical_valid_from"], "technical_valid_to": row["technical_valid_to"],
        "business_valid_from": row["business_valid_from"], "business_valid_to": row["business_valid_to"],
        **_cause(row, customer_id), "snapshot": json.loads(row["snapshot"]),
    } for row in rows if own(json.loads(row["snapshot"]))]


def policy_at(policy_id, effective, known_at=None, path=None, *, customer_id=None):
    effective, cutoff = effective_date(effective), recorded_cutoff(known_at)
    for interval in policy_intervals(policy_id, path=path, customer_id=customer_id):
        if (interval["technical_valid_from"] <= cutoff
                and (interval["technical_valid_to"] is None or cutoff < interval["technical_valid_to"])
                and interval["business_valid_from"] <= effective
                and (interval["business_valid_to"] is None or effective < interval["business_valid_to"])):
            result = dict(interval["snapshot"], **{key: value for key, value in interval.items()
                                                   if key != "snapshot"})
            if "calculation_id" in result and "quote" not in result:
                with open_store(path) as db:
                    calculation = calculations.by_id(db, result["calculation_id"])
                result.update(inputs=calculation["inputs"], quote=calculation["quote"])
            if result.get("policy_calculation_id"):
                with open_store(path) as db:
                    row = db.execute("SELECT * FROM policy_premium_calculations WHERE id = ?",
                                     (result["policy_calculation_id"],)).fetchone()
                    calculation = calculations.unpack(row)
                result.update(inputs=calculation["inputs"], quote=calculation["quote"])
            if all("risk_" + field in result for field in endorsements.RISK):
                result["pricing_inputs"] = result.get("inputs")
                result["inputs"] = {field: result["risk_" + field] for field in endorsements.RISK}
            if not result.get("customer_id"):
                with open_store(path) as db:
                    assignment = db.execute("""
                        SELECT c.customer_id FROM customer_assignments c
                        JOIN issued_policies p ON p.application_id = c.application_id
                        WHERE p.id = ? AND c.technical_valid_from <= ?
                          AND c.business_valid_from <= ?
                        ORDER BY c.technical_valid_from DESC, c.id DESC LIMIT 1
                    """, (policy_id, cutoff, effective)).fetchone()
                if assignment:
                    result["customer_id"] = assignment["customer_id"]
            return result
    return None


def list_policies(customer_id=None, effective=None, path=None):
    """Verträge mit Stand zum Datum. Für einen Kunden nur seine Zeit, nach einer Übertragung deren letzter Tag."""
    today = clock.today()
    effective = effective_date(effective) if effective is not None else today
    with open_store(path) as db:
        params = ()
        condition = ""
        if customer_id is not None:
            if not isinstance(customer_id, str) or not db.execute(
                "SELECT 1 FROM customers WHERE id = ?", (customer_id,)
            ).fetchone():
                raise ValueError("Kunde nicht gefunden.")
            params = tuple(holders.ever_held(db, identity.members(db, customer_id)))
            condition = f"WHERE p.id IN ({','.join('?' for _ in params)})"
        rows = db.execute(f"""
            SELECT p.id, p.customer_id, v.effective_at FROM issued_policies p
            JOIN policy_versions v ON v.policy_id = p.id AND v.change_key = 'issue'
            {condition} ORDER BY v.effective_at DESC, p.id
        """, params).fetchall()
        names, roots, result = {}, {}, []
        for row in rows:
            start, end = row["effective_at"], renewals.agreed_end(db, row["id"])
            query_day, span = max(effective, start), None
            if customer_id is not None:
                own = holders.visible_tenures(db, row["id"], customer_id, today)
                if not own:
                    continue
                span = holders.tenure_at(own, query_day)
                query_day = max(query_day, span["from"])
                if span["to"] and query_day >= span["to"]:
                    query_day = (date.fromisoformat(span["to"]) - timedelta(days=1)).isoformat()
            if end and query_day >= end:
                query_day = (date.fromisoformat(end) - timedelta(days=1)).isoformat()
            interval = db.execute("""
                SELECT i.business_valid_from, i.business_valid_to, v.snapshot
                FROM policy_time_intervals i JOIN policy_versions v ON v.id = i.version_id
                WHERE i.policy_id = ? AND i.technical_valid_to IS NULL AND i.business_valid_from <= ?
                  AND (i.business_valid_to IS NULL OR ? < i.business_valid_to)
            """, (row["id"], query_day, query_day)).fetchone()
            if not interval:
                continue
            stand = json.loads(interval["snapshot"])
            if stand.get("policy_calculation_id"):
                calculation = calculations.unpack(db.execute(
                    "SELECT * FROM policy_premium_calculations WHERE id = ?", (stand["policy_calculation_id"],)
                ).fetchone())
            elif "calculation_id" in stand:
                calculation = calculations.by_id(db, stand["calculation_id"])
            else:
                calculation = {"quote": stand.get("quote"), "inputs": stand.get("inputs")}
            inputs = ({f: stand["risk_" + f] for f in endorsements.RISK}
                      if all("risk_" + f in stand for f in endorsements.RISK) else calculation["inputs"])
            status = stand["status"]
            if status == "active":
                status = "scheduled" if effective < start else ("ended" if end and effective >= end else "active")
            if span and span["to"] and effective >= span["to"]:
                status = "transferred"
            cid = stand.get("customer_id") or row["customer_id"]
            if cid not in roots:
                roots[cid] = identity.canonical(db, cid)
            root = roots[cid]
            if root not in names:
                names[root] = identity.version_at(db, root)
            customer = names[root] or {}
            cancellation = current_cancellation(db, row["id"]) if stand["status"] != "revoked" else None
            right, problem = _special_termination(db, row["id"], today)
            running = stand["status"] == "active" and not (span and span["to"])
            after_claim, obstacle = _claim_termination(db, row["id"], today) if running else (None, None)
            result.append({"id": row["id"], "customer_id": root,
                           "customer_name": " ".join(customer.get(f, "") for f in ("first_name", "last_name")).strip(),
                           "effective_at": start, "effective_until": end, "status": status,
                           "renews": bool(end) and stand["status"] != "revoked" and renewals.renews(db, row["id"])
                           and not cancellation,
                           # Ein früherer Versicherungsnehmer erfährt nichts über die Zeit nach der Übertragung.
                           "cancelled_to": cancellation["effective_at"] if cancellation and not (span and span["to"]) else None,
                           "special_termination": {key: right[key] for key in (
                               "effective_at", "terminable_until", "previous_premium", "premium", "currency")}
                           if right and not problem and running else None,
                           "claim_termination": after_claim if after_claim and not obstacle else None,
                           "disclosure_answer_until": disclosures.answer_until(db, row["id"], root, today),
                           "disclosure_termination": _disclosure_termination(db, row["id"], start, cancellation, today) if running else None,
                           "cancellation_withdrawable_until": _withdrawable_until(db, row["id"], cancellation, today) if running else None,
                           "earliest_cancellation": str(cancellations.earliest(db, row["id"], tariffs.at(db, row["id"], today), today))
                           if status in ("active", "scheduled") else None,
                           "transferred_at": span["to"] if span else None,
                           "quote": calculation["quote"], "inputs": inputs,
                           "business_valid_from": interval["business_valid_from"],
                           "business_valid_to": interval["business_valid_to"]})
    return result


def policy_history(policy_id, path=None, *, customer_id=None):
    with open_store(path) as db:
        own = _own_snapshot(db, _first_holder(db, policy_id), customer_id)
        return [dict(json.loads(row["snapshot"]), version_id=row["id"], change_key=row["change_key"],
                     operation=row["operation"], **_cause(row, customer_id))
                for row in db.execute(
                    "SELECT v.*, t.label AS change_label FROM policy_versions v JOIN change_types t ON t.code = v.change_code "
                    "WHERE v.policy_id = ? ORDER BY v.recorded_at, v.id", (policy_id,)
                ) if own(json.loads(row["snapshot"]))]


def owns_policy(customer_id, policy_id, path=None):
    """Ist oder war der Kunde, auch über einen zusammengeführten Datensatz, Versicherungsnehmer dieser Police?"""
    with open_store(path) as db:
        return bool(customer_id and _first_holder(db, policy_id)
                    and holders.visible_tenures(db, policy_id, customer_id, clock.today()))


def manages_policy(customer_id, policy_id, path=None):
    """Ist der Kunde heute Versicherungsnehmer?"""
    with open_store(path) as db:
        return bool(customer_id and _first_holder(db, policy_id)
                    and holders.same(db, holders.holder_at(db, policy_id, clock.today()), customer_id))
