"""Todesfallmeldung und ihre Rücknahme. Alle Verträge des Kunden werden unter derselben Schreibsperre bearbeitet."""
from contextlib import closing
from datetime import date, timedelta

from . import cancellation_journal, clock, consequences, holder_store, online_death_store
from .clock import effective_date
from .rules_store import _check_policy_span, _reference_calculation
from .store import open_store
from .termination_store import active_on, contract_terms
from ..modules.billing import payments
from ..modules.customers import deaths, identity
from ..modules.customers.privacy import measures
from ..modules.customers.service import normalize_address
from ..modules.policies import holders, renewals

_CONTINUATION = {"policy_id", "family", "children"}
_CONTINUATION_OPTIONS = {"customer_id", "customer", "create_new", "birth_date"}


def _customer(db, customer_id):
    if not isinstance(customer_id, str) or not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
        raise ValueError("Kunde nicht gefunden.")
    if identity.canonical(db, customer_id) != customer_id:
        raise ValueError("Bitte den zusammengeführten Zielkunden verwenden.")
    measures.require_not_erased(db, customer_id)
    return customer_id


def _check_day(db, customer_id, date_of_death, today):
    if date_of_death > today:
        raise ValueError("Der Todestag darf nicht in der Zukunft liegen.")
    born = identity.version_at(db, customer_id)["birth_date"]
    if born and date_of_death < born:
        raise ValueError("Der Todestag liegt vor dem Geburtsdatum.")


def _affected(db, customer_id, first_day, today):
    """Je Vertrag des Kunden das Vertragsende. ``None``: Der Vertrag ist für ihn schon beendet oder übertragen."""
    result = {}
    for policy_id in holders.ever_held(db, identity.members(db, customer_id)):
        spans = holders.tenures(db, policy_id)
        current = holders.tenure_at(spans, today)
        if any(span is not current and span["from"] > today and holders.same(db, span["customer_id"], customer_id)
               for span in spans):
            raise ValueError(f"Für Police {policy_id} ist ein künftiger Wechsel auf diesen Kunden erfasst. "
                             "Bitte diesen Wechsel zuerst zurücknehmen.")
        end = max(first_day, current["from"])
        running = holders.same(db, current["customer_id"], customer_id) and active_on(db, policy_id, end)
        result[policy_id] = end if running else None
    return result


def _end(db, policy_id, customer_id, end, report, recorded):
    _, issue, catalog = contract_terms(db, policy_id)
    event = catalog.resolve("policyholder_death", "third_party")
    previous = cancellation_journal.current_cancellation(db, policy_id) if end else None
    snapshot = dict(_reference_calculation(db, issue), customer_id=customer_id, status="cancelled",
                    effective_at=end or report["date_of_death"], recorded_at=recorded, cancellation_reason=event.label,
                    cancellation_reason_code=event.code, reason_catalog_version=catalog.version,
                    termination_ruleset=catalog.version, cancelled_by="death")
    consequences.apply(db, event, consequences.Context(policy_id, recorded, snapshot, previous is not None,
                                                       change={"report": report}), ended=end is None)
    outcome = "ended" if end else "closed"
    deaths.record_contract(db, report["id"], policy_id, outcome, catalog.version, snapshot["effective_at"], recorded,
                           previous["id"] if previous else None)
    return {"policy_id": policy_id, "outcome": outcome, "effective_at": snapshot["effective_at"]}


def _continue(db, policy_id, catalog, request, report, recorded):
    event = catalog.resolve("policyholder_death_continuation", "third_party", "change")
    context = consequences.Context(policy_id, recorded, {"effective_at": clock.business_day(recorded)}, change=dict(request, report=report))
    consequences.apply(db, event, context)
    deaths.record_contract(db, report["id"], policy_id, "transferred", catalog.version, clock.business_day(recorded), context.recorded,
                           change_id=context.change["change_id"])
    return {"policy_id": policy_id, "outcome": "transferred", "effective_at": clock.business_day(recorded)}


def _continuation(value):
    if value is None:
        return None, {}
    if not isinstance(value, dict) or not isinstance(value.get("policy_id"), str) or not _CONTINUATION <= set(value) <= _CONTINUATION | _CONTINUATION_OPTIONS:
        raise ValueError("Die Angaben zur Fortführung sind unvollständig oder enthalten unbekannte Angaben.")
    return value["policy_id"], {key: item for key, item in value.items() if key != "policy_id"}


def report_death(customer_id, date_of_death, evidence, contact, actor, continuation=None, path=None):
    """Beendet alle laufenden Verträge oder führt einen davon ab heute mit einer anderen Person fort."""
    date_of_death = effective_date(date_of_death)
    evidence = payments.text_input(evidence, "Eine Angabe zur Meldung", required=True)
    contact = normalize_address(contact)
    continued, person = _continuation(continuation)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        customer_id = _customer(db, customer_id)
        if deaths.active(db, customer_id):
            raise ValueError("Für diesen Kunden liegt bereits eine Todesfallmeldung vor.")
        _check_day(db, customer_id, date_of_death, clock.business_day(recorded))
        affected = _affected(db, customer_id, str(date.fromisoformat(date_of_death) + timedelta(days=1)), clock.business_day(recorded))
        if continued is not None:
            if not affected.get(continued):
                raise ValueError("Dieser Vertrag läuft nicht mehr oder gehört nicht zum Kunden.")
            # Vor der Meldung prüfen: Bei einer Ablehnung bleibt nur diese gespeichert.
            catalog, request = holder_store.prepare(db, continued, clock.business_day(recorded), reason="Fortführung nach Todesfall",
                                                    actor=actor, recorded=recorded,
                                                    change_code="policyholder_death_continuation", **person)
        report = deaths.record(db, customer_id, date_of_death, evidence, contact, actor, recorded)
        online_death_store.confirm(db, customer_id, report["id"], actor, recorded)
        # Auch ohne Vertrag darf niemand mehr das Konto verwenden.
        deaths.restrict(db, report["id"], "portal", recorded)
        return {"id": report["id"], "contracts": [
            _continue(db, policy_id, catalog, request, report, recorded) if policy_id == continued
            else _end(db, policy_id, customer_id, end, report, recorded) for policy_id, end in affected.items()]}


def _revoked(db, policy_id):
    return db.execute("SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'application_revocation'",
                      (policy_id,)).fetchone() is not None


def retract_death(customer_id, reason, actor, path=None):
    """Nimmt die Meldung zurück und stellt jeden dadurch geänderten Vertrag wieder her."""
    reason = payments.text_input(reason, "Eine Begründung", required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        report = deaths.active(db, _customer(db, customer_id))
        if not report:
            raise ValueError("Für diesen Kunden liegt keine Todesfallmeldung vor.")
        recorded = clock.utc_now()
        deaths.retract(db, report, reason, actor, recorded)
        restored = []
        for contract in deaths.contracts(db, report["id"]):
            policy_id = contract["policy_id"]
            if contract["outcome"] == "closed" or _revoked(db, policy_id):
                continue
            start, _, catalog = contract_terms(db, policy_id)
            event = catalog.resolve("policyholder_death_retraction", "insurer", "change")
            consequences.apply(db, event, consequences.Context(
                policy_id, recorded, {"effective_at": contract["effective_at"]},
                change={"report": report, "contract": contract, "reason": reason, "actor": actor}))
            end = cancellation_journal.current_cancellation(db, policy_id)
            _check_policy_span(db, policy_id, start, end["effective_at"] if end else renewals.agreed_end(db, policy_id))
            restored.append(policy_id)
        return {"id": report["id"], "restored": restored}


def death_reports(customer_id, path=None):
    """Meldungen des Kunden und Verträge, die heute fortgeführt werden könnten."""
    with closing(open_store(path)) as db:
        customer_id, today = _customer(db, customer_id), clock.today()
        running = [] if deaths.active(db, customer_id) else [
            policy_id for policy_id in holders.ever_held(db, identity.members(db, customer_id))
            if holders.same(db, holders.holder_at(db, policy_id, today), customer_id) and active_on(db, policy_id, today)]
        return {"reports": deaths.history(db, customer_id), "running": running}


def death_dates(path=None):
    with closing(open_store(path)) as db:
        return deaths.active_dates(db)
