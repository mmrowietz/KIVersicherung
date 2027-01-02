"""Leitet die Zustände des Vorgangskatalogs aus den gespeicherten Daten ab und hält beobachtete Übergänge fest."""
import sqlite3
from contextlib import closing, contextmanager
from unittest.mock import patch

from backend.modules.ai.cross_test import decision
from backend.auth import service as auth
from backend.database import applications as store
from backend.modules.market import directory
from backend.database import ai_store, cross_test_store, measurement_store, analysis_store, consequences, delivery_store, experiment_store, health_store, legal_store, market_store
from backend.modules.law_compliance_reporting.legal import agent_repository, classifications, interpretations, opinions, prediction_repository, reviews
from backend.database.cancellation_journal import current_cancellation
from backend.database.paths import auth_path, calculations_path
from backend.database.policy_store import _cancelled_by
from backend.modules.bank import journal as bank
from backend.modules.billing import dunning, installments, mandates, payments, refunds
from backend.modules.claims import analysis_journal, consents, recourse_journal, small_claim_journal
from backend.modules.claims import repository as claims
from backend.modules.customers import conversations, deaths, identity, mail_addresses, mail_hints
from backend.modules.disclosure import journal as disclosures
from backend.modules.injuries import annuities, experts
from backend.modules.disputes import journal as disputes
from backend.modules.disputes import proceedings, recoveries
from backend.modules.customers.privacy import erasure_journal, measures
from backend.modules.documents import deliveries, receipts
from backend.jobs import case_sets, rulesets
from backend.modules.law_compliance_reporting.reports import journal as reports
from backend.modules.oversight import journal as oversight
from backend.modules.policies import holders, renewals
from backend.modules.governance import journal as governance
from backend.modules.governance.register import STAFFING
from backend.modules.products.states import SUBJECTS
from backend.modules.reasons import journal as reason_journal
from backend.modules.sanctions import journal as sanctions
from backend.processes import opinions as opinion_texts
from backend.processes import review_subjects

_ENDS = {"customer": "cancelled_customer", "insurer": "cancelled_insurer", "death": "ended_death"}


def _health():
    with health_store.reading() as db:
        if db is None:
            return
        for person in {row[0] for row in db.execute("SELECT person FROM health_staff")}:
            yield "health_staff", person, "admitted" if person in health_store.staff(db) else "ended"
        for row in db.execute("SELECT id FROM health_cases"):
            yield "health_case", row[0], "open"
        for row in db.execute("SELECT c.id, e.consent_id FROM health_consents c LEFT JOIN health_consent_endings e ON e.consent_id = c.id"):
            yield "health_consent", row[0], "withdrawn" if row[1] else "valid"


def _contract(db, policy_id):
    if db.execute("SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'application_revocation'", (policy_id,)).fetchone():
        return "revoked"
    cancellation = current_cancellation(db, policy_id)
    if cancellation:
        return _ENDS[_cancelled_by(cancellation)]
    end = renewals.agreed_end(db, policy_id)
    return "expiring" if end and renewals._rejected(db, policy_id, end) else "active"


def _mandate(db, policy_id, day, customer_id):
    view = mandates.overview(db, policy_id, day, customer_id)
    if view["active"]:
        return "active"
    return "none" if not view["ended"] else "suspended" if view["ended"][-1]["ended_kind"] == "death" else "ended"


def _item(claim, item):
    if claim["reviewer"] is None:
        return "reported"
    if item["decision"] is None:
        return "in_review"
    return "payable" if float(item["payable"]) else "reclaim" if float(item["reclaim"]) else "closed"


def _refunds(db, day):
    for row in db.execute("SELECT * FROM refund_orders").fetchall():
        yield row["id"], refunds.describe(db, row, day)["state"]


def _states(db, event, context, day, customer_id):
    return _event_states(db, event, context, day, customer_id) | _gaps(db)


def _gaps(db):
    return {("reason_gap", key): state for key, state in reason_journal.gap_states(db).items()}


def _event_states(db, event, context, day, customer_id):
    if event.category == "claim":
        claim_id = context.change.get("claim_id")
        claim = claims.get(db, claim_id) if claim_id else {"items": []}
        result = {("claim_item", item["id"]): _item(claim, item) for item in claim["items"]}
        if claim_id:
            result |= {("proceeding", item["id"]): item["state"] for item in proceedings.of_claim(db, claim_id)}
        return result | {("claim_payment", payment["id"]): payment["state"] for item in claim["items"] for payment in item["payments"]}
    start = installments.next_period(db, context.policy_id)
    if event.code == "application_withdrawal":
        return {("contract", context.policy_id): _contract(db, context.policy_id), **{
            ("refund", number): state for number, state in _refunds(db, day)}}
    result = {("contract", context.policy_id): _contract(db, context.policy_id)}
    if start:
        result["payment_frequency", start] = installments.terms_at(db, context.policy_id, start)["frequency"]
    # Eine Rücknahme gilt schon vor ihren Folgen, das Mandat ruht dann bereits nicht mehr.
    if event.code != "policyholder_death_retraction":
        result["mandate", customer_id] = _mandate(db, context.policy_id, day, customer_id)
    return result


@contextmanager
def observe():
    """Liefert eine Liste aus Vorfall, Gegenstand, Start- und Endzustand."""
    seen, original = [], consequences.apply

    def apply(db, event, context, **options):
        day = max(context.recorded[:10], context.snapshot["effective_at"])
        if context.policy_id is None:  # Nur der Antrag ist betroffen, siehe ``snapshot``.
            return original(db, event, context, **options)
        issuing = event.code == "contract_issue"
        customer = None if issuing else holders.holder_at(db, context.policy_id, context.recorded[:10])
        before = _gaps(db) if issuing else _states(db, event, context, day, customer)
        result = original(db, event, context, **options)
        after = _states(db, event, context, day, customer)
        for key, state in after.items():
            start = before.get(key, "none" if event.category == "claim" or key[0] in ("refund", "reason_gap") or issuing and key[0] != "mandate" else None)
            if start:
                seen.append((event.code, key[0], start, state))
        return result

    with patch.object(consequences, "apply", apply):
        yield seen


def undeclared(events, seen):
    """Beobachtete Übergänge, die im Katalog fehlen. Unveränderte Zustände zählen nur, wenn der Vorfall den Vertrag betrifft."""
    known = {(event.code, path["subject"], path["from"], path["to"]) for event in events for path in event.paths()}
    return sorted({entry for entry in seen if entry not in known and (entry[2] != entry[3] or entry[1] == "contract" and any(
        (entry[0], "contract") == item[:2] for item in known))})


def _bank(db, today):
    """Umsätze, Abweichungen des letzten Vergleichs und Sanktionsprüfung."""
    for row in db.execute("SELECT e.id, a.outcome, r.entry_id AS reviewed FROM bank_entries e LEFT JOIN bank_assignments a ON a.entry_id = e.id LEFT JOIN bank_reviews r ON r.entry_id = e.id").fetchall():
        yield "bank_entry", row["id"], ({"sent_back": "returned", "explained": "explained"}.get(row["outcome"], "assigned") if row["outcome"] else "unclear" if row["reviewed"] else "open")
    cleared, last = bank.cleared(db), bank.last_reconciliation(db)
    for key in cleared | {(item["kind"], item["subject"]) for item in (last["deviations"] if last else ())}:
        yield "bank_deviation", key, "explained" if key in cleared else "open"
    current = sanctions.current_list(db)
    yield "sanctions_list", "liste", "current" if current and current["refreshed_on"] == today else "outdated"
    for hit in sanctions.hits(db):
        yield "sanctions_hit", hit["id"], "reported" if hit["report"] else hit["outcome"] or "open"


def _general(db, today):
    """Zustände der Gegenstände außerhalb des Vertrags, jeweils mit Kennung."""
    rows = lambda sql: db.execute(sql).fetchall()
    for row in rows("SELECT o.id, a.application_id FROM offers o LEFT JOIN offer_acceptances a ON a.offer_id = o.id"):
        yield "offer", row["id"], "accepted" if row["application_id"] else "open"
    for row in rows("SELECT r.id, x.outcome FROM online_death_reports r LEFT JOIN online_death_report_results x ON x.report_id = r.id"):
        yield "death_report", row[0], row[1] or "open"
    # Ein Ablauf der Einladung zählt erst, wenn der Tageslauf ihn gespeichert hat.
    for row in rows("SELECT t.id, (SELECT s.state FROM policy_transfer_steps s WHERE s.transfer_id = t.id ORDER BY s.id DESC LIMIT 1) FROM policy_transfers t"):
        yield "policy_transfer", row[0], row[1] or "invited"
    for row in rows("SELECT i.id, c.application_id FROM application_information i LEFT JOIN application_consents c ON c.information_id = i.id"):
        yield "application_information", row["id"], "used" if row["application_id"] else "provided"
    for row in rows("SELECT id, outcome FROM mail_notices"):
        yield "mail_notice", row["id"], row["outcome"]
    for row in rows("SELECT document_id FROM dunning_notices WHERE stage = 2"):  # Zweite Stufe ist die letzte
        yield "receipt", row["document_id"], "proven" if receipts.of_document(db, row["document_id"]) else "none"
    for (key,) in rows("SELECT id FROM conversations"):
        yield "conversation", key, conversations.find(db, key)["state"]
    # Der Zustand gehört zur Entscheidung: Nach seinem Ende eröffnet ein neuer Einspruch sie wieder.
    for kind, key in rows("SELECT DISTINCT decision_kind, decision_id FROM disputes"):
        last = db.execute("SELECT id FROM disputes WHERE decision_kind = ? AND decision_id = ? ORDER BY number DESC LIMIT 1", (kind, key)).fetchone()[0]
        yield "dispute", (kind, key), disputes.find(db, last)["state"]
    for item in reason_journal.listed(db):
        yield "decision_reason", item["id"], item["state"]
    for key, state in reason_journal.gap_states(db).items():
        yield "reason_gap", key, state
    for (key,) in rows("SELECT id FROM recoveries"):
        yield "recovery", key, recoveries.find(db, key)["state"]
    for (key,) in rows("SELECT id FROM proceedings"):
        yield "proceeding", key, proceedings.find(db, key)["state"]
        for deadline in proceedings.deadlines(db, key, "0001-01-01"):
            yield "proceeding_deadline", deadline["id"], deadline["state"]
    for row in rows("SELECT a.id, c.outcome FROM attachments a LEFT JOIN attachment_checks c ON c.attachment_id = a.id"):
        yield "attachment", row["id"], row["outcome"] or "pending"
    for row in rows("SELECT r.id, d.outcome FROM erasure_runs r LEFT JOIN erasure_run_decisions d ON d.run_id = r.id"):
        newer = db.execute("SELECT 1 FROM erasure_runs WHERE id > ?", (row["id"],)).fetchone()
        yield "erasure_run", row["id"], row["outcome"] or ("outdated" if newer else "pending")
    for (customer,) in rows("SELECT id FROM customers"):
        root = identity.canonical(db, customer)
        yield "customer_record", customer, ("erased" if erasure_journal.customer_erased(db, customer) else "merged" if root != customer
                                            else "deceased" if deaths.active(db, customer) else "active")
        if root == customer:
            yield "processing", customer, "restricted" if measures.active(db, customer, "restriction") else "open"
            yield "erasure_hold", customer, "active" if measures.active(db, customer, "hold") else "none"
            yield "mail_hints", customer, "on" if mail_hints.enabled(db, identity.members(db, customer)) else "off"
            yield "instant_decision", customer, "on" if consents.setting(db, identity.members(db, customer))["granted"] else "off"
            if not erasure_journal.customer_erased(db, customer):
                yield "mail_address", customer, mail_addresses.state(db, customer, today)
            yield "portal_access", customer, "locked" if measures.portal_locked(db, customer) else "open"
    yield from _bank(db, today)
    for number, state in _refunds(db, today):
        yield "refund", number, state
    for number, state in analysis_journal.states(db).items():
        yield "claim_analysis", number, state
    for claim, stage, outcome in rows("SELECT c.id, k.stage, k.outcome FROM claims c LEFT JOIN claim_rule_checks k ON k.id = (SELECT MAX(id) FROM claim_rule_checks WHERE claim_id = c.id)"):
        yield "small_claim", claim, "none" if outcome is None else "person" if outcome == "person" else "granted" if stage == "decision" else "eligible"
    for number, outcome in rows("SELECT h.id, r.outcome FROM claim_hints h LEFT JOIN claim_hint_reviews r ON r.hint_id = h.id"):
        yield "claim_hint", number, outcome or "open"
    for fact in small_claim_journal.quality(db):
        yield "hint_fact", fact["kind"], "on" if fact["active"] else "off"
    for (number,) in rows("SELECT id FROM claim_third_parties WHERE root_id IS NULL"):
        yield "claim_party", number, "known"
    for (number,) in rows("SELECT id FROM recourse_cases"):
        yield "recourse", number, recourse_journal.find(db, number)["state"]
    for number, outcome in rows("SELECT r.id, e.outcome FROM reading_runs r LEFT JOIN reading_results e ON e.run_id = r.id"):
        yield "reading", number, "waiting" if outcome is None else "completed" if outcome == "completed" else "failed"
    for number, done in rows("SELECT id, EXISTS (SELECT 1 FROM proceeding_letter_checks c WHERE c.letter_id = l.id AND c.outcome = 'done') FROM proceeding_letters l"):
        yield "proceeding_letter", number, "done" if done else "open"
    for (application,) in rows("SELECT id FROM applications"):
        last = db.execute("SELECT r.outcome FROM application_inquiries i LEFT JOIN application_inquiry_results r ON r.inquiry_id = i.id "
                          "WHERE i.application_id = ? ORDER BY i.id DESC LIMIT 1", (application,)).fetchone()
        yield "application_inquiry", application, "none" if last is None else last[0] or "open"
    for row in rows("SELECT d.id, (SELECT outcome FROM withdrawal_results WHERE declaration_id = d.id ORDER BY id DESC LIMIT 1) FROM withdrawal_declarations d"):
        yield "withdrawal", row[0], row[1] or "pending"
    for (policy,) in rows("SELECT id FROM issued_policies"):
        yield "dunning_hold", policy, "active" if dunning.active_hold(db, policy, today) else "none"
        for party in holders.parties(db, policy, today):
            for invoice in payments.account(db, policy, today, party)["invoices"]:
                if float(invoice["amount"]) > 0:
                    yield "invoice", invoice["id"], "open" if float(invoice["open"]) else "settled"
        ordered = {order["document_id"] for order in deliveries.open_orders(db)}
        for document, state in deliveries.by_policy(db, policy).items():
            if document not in ordered:
                yield "delivery", document, state["state"]
    for order in deliveries.open_orders(db):
        yield "delivery", order["document_id"], delivery_store._current(db, order)["state"]
    for row in rows("SELECT id, EXISTS (SELECT 1 FROM payments r WHERE r.related_payment_id = p.id) FROM payments p WHERE related_payment_id IS NULL"):
        yield "payment", row[0], "reversed" if row[1] else "booked"
    for row in rows("SELECT id, (SELECT MAX(stage) FROM dunning_notices WHERE case_id = c.id), "
                    "EXISTS (SELECT 1 FROM dunning_closures WHERE case_id = c.id) FROM dunning_cases c"):
        yield "dunning_case", row[0], "ended" if row[2] else {1: "first_notice", 2: "second_notice"}[row[1]]
    for subject, table, decisions, key, start in (
            ("termination_proposal", "termination_proposals", "termination_proposal_decisions", "proposal_id", "open"),
            ("adjustment_run", "premium_adjustments", "premium_adjustment_decisions", "adjustment_id", "pending")):
        for row in rows(f"SELECT t.id, d.outcome FROM {table} t LEFT JOIN {decisions} d ON d.{key} = t.id"):
            yield subject, row["id"], row["outcome"] or start
    for code, ruleset in rulesets.current().items():
        yield "automation", code, oversight.standing(db, code, ruleset)
        yield "automation_owner", code, "assigned" if oversight.last_owner(db, code) else "none"
    for row in rows("SELECT s.id, r.outcome FROM automation_samples s LEFT JOIN automation_sample_results r ON r.sample_id = s.id"):
        yield "automation_sample", row["id"], row["outcome"] or "open"
    for row in rows("SELECT id FROM automation_reports"):
        yield "automation_report", row["id"], "stored"
    for item in reports.listed(db):
        yield "supervisory_report", item["id"], item["state"]
    for item in governance.resolutions(db):
        yield "board_resolution", item["id"], item["state"]
        if item["state"] == "adopted" and item["kind"] in STAFFING:
            yield "key_function_change", item["id"], "reported" if item["notice"] else "unreported"
    for row in rows("SELECT i.id, EXISTS (SELECT 1 FROM incident_assessments WHERE incident_id = i.id), EXISTS (SELECT 1 FROM incident_closures WHERE incident_id = i.id) FROM incidents i"):
        yield "incident", row[0], "closed" if row[2] else "assessed" if row[1] else "reported"
    for row in rows("SELECT b.id, (SELECT outcome FROM backup_tests WHERE backup_id = b.id ORDER BY id DESC LIMIT 1), EXISTS (SELECT 1 FROM backup_removals WHERE backup_id = b.id) FROM backups b"):
        yield "backup", row[0], "removed" if row[2] else row[1] or "stored"
    for row in rows("SELECT id FROM system_registers"):
        yield "system_register", row["id"], "stored"
    for row in rows("SELECT DISTINCT code FROM service_providers"):
        yield "service_provider", row["code"], "assessed"
    for row in rows("SELECT d.id, a.id AS advice FROM privacy_documents d LEFT JOIN privacy_advice a ON a.document_id = d.id"):
        yield "privacy_document", row["id"], "advised" if row["advice"] else "saved"
    for item in annuities.listed(db, today):
        yield "annuity", item["id"], item["state"]
    for item in experts.listed(db):
        yield "expert", item["id"], "admitted" if item["admitted"] else "ended"
    for row in db.execute("SELECT id FROM expert_commissions").fetchall():
        yield "expert_commission", row[0], experts.find(db, row[0])["state"]
    yield from _health()
    for case in disclosures.listed(db, today):
        yield "disclosure_case", case["id"], case["state"]
    for row in rows("SELECT d.id, o.id AS opinion FROM product_dossiers d LEFT JOIN product_opinions o ON o.dossier_id = d.id"):
        yield "product_dossier", row["id"], "advised" if row["opinion"] else "saved"
    for row in rows("SELECT id FROM product_stops"):
        yield "product_stop", row["id"], "stopped"
    for row in rows("SELECT id, deviating FROM product_metrics"):
        yield "product_metrics", row["id"], "deviating" if row["deviating"] else "normal"
    for row in rows("SELECT kind FROM worklist_deputies"):
        yield "worklist_deputy", row["kind"], "assigned"
    for row in rows("""SELECT c.id, (SELECT COUNT(*) FROM portal_confirmation_entries WHERE code_id = c.id AND outcome = 'confirmed') AS right,
                              (SELECT COUNT(*) FROM portal_confirmation_entries WHERE code_id = c.id AND outcome = 'wrong') AS wrong,
                              EXISTS (SELECT 1 FROM portal_confirmation_codes n WHERE n.customer_id = c.customer_id AND n.channel = c.channel AND n.recorded_at > c.recorded_at) AS newer
                       FROM portal_confirmation_codes c WHERE c.outcome = 'sent'"""):
        yield "portal_confirmation", row["id"], "confirmed" if row["right"] else "locked" if row["wrong"] >= 5 else "replaced" if row["newer"] else "open"
    for row in rows("SELECT id FROM worklist_reminders"):
        yield "worklist_reminder", row["id"], "sent"
    for row in rows("SELECT o.event_id, d.outcome, c.id AS closed FROM event_outbox o LEFT JOIN action_decisions d ON d.event_id = o.event_id "
                    "LEFT JOIN action_decision_closures c ON c.decision_id = d.id"):
        yield "contract_event", row["event_id"], "closed" if row["closed"] else row["outcome"] or "pending"


def snapshot(today):
    """Alle Zustände außerhalb von Vertrag und Schaden, je Gegenstand und Kennung."""
    with closing(store.open_store()) as db:
        result = {(subject, key): state for subject, key, state in _general(db, today)}
    for app in store.list_applications():
        result["application", app["id"]] = "unassigned" if app["status"] == "legacy" else app["status"]
    if auth_path().is_file():
        with closing(sqlite3.connect(auth_path())) as db:
            if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'role_grants'").fetchone():
                for username, role, action in db.execute("SELECT username, role, action FROM role_grants ORDER BY id"):
                    result["account_right", f"{username} {role}"] = action
        for user in auth.list_users():
            result["account", user["username"]] = ("disabled" if user["disabled_at"] else
                                                   "start_password" if user["must_change_password"] else "active")
        with closing(sqlite3.connect(auth_path())) as db:
            for token, revoked, confirmed, roles in db.execute("SELECT s.token_hash, s.revoked_at, s.confirmed_at, u.roles FROM sessions s JOIN users u ON u.username = s.username"):
                result["session", token] = "ended" if revoked else "active" if confirmed or roles == "customer" else "pending"
            for (username,) in db.execute("SELECT username FROM account_events WHERE action = 'factor_reset'"):
                result["second_factor", username] = "none"
            for username, requested in db.execute("SELECT username, reset_requested_by FROM second_factors"):
                result["second_factor", username] = "requested" if requested else "active"
            if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'portal_codes'").fetchone():
                for order, outcome in db.execute("SELECT order_id, outcome FROM portal_codes"):
                    result["portal_code", order] = outcome or "open"
    if calculations_path().is_file():
        with closing(sqlite3.connect(calculations_path())) as db:
            for (key,) in db.execute("SELECT id FROM premium_calculations"):
                result["premium_calculation", key] = "stored"
    for act in legal_store.overview(today)["acts"]:
        result["legal_source", act["id"]] = "current" if act["current"] else "none"
    with legal_store.reading() as db:
        for row in db.execute("SELECT v.decision_id, MAX(v.id), EXISTS (SELECT 1 FROM legal_decision_withdrawals w WHERE w.version_id = v.id) "
                              "FROM legal_decision_versions v GROUP BY v.decision_id") if db else ():
            result["legal_source", row[0]] = "withdrawn" if row[2] else "current"
        for (key,) in db.execute("SELECT id FROM legal_positions") if db else ():
            result["legal_source", key] = "current"
            made = classifications.latest(db, key)
            result["position_classification", key] = "none" if not made else "released" if made["released_at"] else "draft"
        for thread in interpretations.everything(db, today):
            for version in thread["versions"]:
                result["legal_interpretation", version["id"]] = version["state"]["id"]
        for thread in opinions.threads(db, opinion_texts.subjects(), today).values():
            for version in thread:
                result["legal_opinion", version["id"]] = version["state"]["id"]
        if db:
            for number, state in reviews.states(db, review_subjects.catalog(), today).items():
                result["compliance_finding", number] = state
            result |= {("agent_order", number): state for number, state in agent_repository.order_states(db).items()}
            result |= prediction_repository.states(db)
            result |= {("compliance_review", row[0]): "stored" for row in db.execute("SELECT id FROM legal_reviews")}
            result |= {("process_draft", row[0]): "stored" for row in db.execute("SELECT code FROM legal_review_subjects WHERE kind = 'draft'")}
    models = ai_store.settings(f"{today}T00:00:00+00:00")
    result |= {("ai_switch", code): "on" if enabled else "off" for code, enabled in models["switches"].items()}
    result |= {("ai_path", path): item["state"] for path, item in ai_store.path_reviews("internal", f"{today}T00:00:00+00:00").items()}
    result |= {("ai_assignment", code): "assigned" if chosen else "none" for code, chosen in ai_store.assignments().items()}
    for application in case_sets.APPLICATIONS:
        basis = case_sets.basis(application)
        result |= {("ai_model", (application, *key)): state["id"] for key, state in measurement_store.releases(application, basis).items()}
    with ai_store.reading() as db:
        result |= {("model_check", row["measurement_id"]): row["outcome"] for row in db.execute("SELECT measurement_id, outcome FROM ai_measurement_results ORDER BY start_id")} if db else {}
    with cross_test_store.reading() as db:
        if db:
            last = {row["run_id"]: row["outcome"] for row in db.execute("SELECT run_id, outcome FROM test_run_results ORDER BY id")}
            result |= {("cross_test", run): last.get(run, "none") for (run,) in db.execute("SELECT id FROM test_runs")}
            result |= {("cross_test", item["id"]): "adopted" for item in cross_test_store.completed_runs() if item["adopted"]}
            verdicts = {}
            for case, verdict in db.execute("SELECT case_id, verdict FROM test_verdicts ORDER BY id"):
                verdicts.setdefault(case, []).append(verdict)
            result |= {("test_case", case): "open" if decision(verdicts.get(case, [])) is None else "decided" for (case,) in db.execute("SELECT case_id FROM test_selections")}
    result["ai_budget", "month"] = "set" if models["limit_changes"] else "default"
    register = experiment_store.overview()
    if register["catalogue"]["released"]:
        result["element_catalogue", register["catalogue"]["version"]] = "released"
    for item in register["experiments"]:
        result["experiment", item["id"]] = item["state"]
    with experiment_store.reading() as db:
        if db:
            result |= {("experiment_participation", row[0]): "assigned" for row in db.execute(
                "SELECT DISTINCT p.customer_id FROM experiment_pseudonyms p JOIN experiment_assignments a ON a.pseudonym = p.pseudonym")}
            result |= {("experiment_participation", row[0]): "objected" for row in db.execute(
                "SELECT customer_id FROM experiment_objections WHERE id IN (SELECT MAX(id) FROM experiment_objections GROUP BY customer_id) AND objected = 1")}
    for kind in register["kinds"]:
        result["experiment_kind", kind["id"]] = kind["state"]
    if auth_path().is_file():
        with closing(sqlite3.connect(auth_path())) as db:
            for (number,) in db.execute("SELECT DISTINCT staff_number FROM personnel_records") if db.execute("SELECT 1 FROM sqlite_master WHERE name = 'personnel_records'").fetchone() else ():
                result["personnel_record", number] = "stored"
    with analysis_store.reading() as db:
        for table in ("claim_samples", "benefit_ideas", "benefit_simulations", "tariff_samples", "benefit_price_estimates") if db else ():
            result |= {("product_analysis", (table, row[0])): "stored" for row in db.execute(f"SELECT id FROM {table}")}
    for source in market_store.overview()["sources"]:
        result["market_source", source["id"]] = "blocked" if source["blocked"] else source["review"]["decision"] if source["review"] else "registered"
    with market_store.reading() as db:
        for row in db.execute("SELECT entry, present FROM market_insurers WHERE id IN (SELECT MAX(id) FROM market_insurers GROUP BY entry)") if db else ():
            result["market_insurer", row[0]] = "listed" if row[1] else "unlisted"
        for row in db.execute("SELECT entry, present FROM market_providers WHERE id IN (SELECT MAX(id) FROM market_providers GROUP BY entry)") if db else ():
            result["market_provider", row[0]] = "listed" if row[1] else "unlisted"
        for row in db.execute(f"SELECT id, state FROM ({directory._PAGE_STATES})").fetchall() if db else ():
            result["market_page", row[0]] = row[1]
        for row in db.execute("SELECT s.id, COALESCE(d.decision, 'proposed') FROM market_tariff_suggestions s LEFT JOIN market_tariff_decisions d ON d.suggestion_id = s.id") if db else ():
            result["market_tariff", row[0]] = row[1]
        for row in db.execute("SELECT DISTINCT product_id FROM market_product_providers") if db else ():
            result["market_link", row[0]] = "linked"
        for row in db.execute("SELECT id, id = MAX(id) OVER (PARTITION BY product_id, topic) FROM market_values") if db else ():
            result["market_value", row[0]] = "current" if row[1] else "superseded"
    return result


def compare(before, after, removed=("account", "premium_calculation", "experiment_participation", "claim_hint")):
    """Übergänge zwischen zwei Aufnahmen. Neue Einträge beginnen bei ``none``, sofern der Gegenstand diesen Zustand kennt."""
    for (subject, key), state in after.items():
        start = before.get((subject, key), "none" if "none" in {s.code for s in SUBJECTS[subject].states} else None)
        if start:
            yield subject, start, state
    for (subject, key), state in before.items():
        if (subject, key) not in after and subject in removed:
            yield subject, state, "none"
