"""Tägliche Läufe. Jeder Vertrag wird in einer eigenen Transaktion bearbeitet."""
import threading
from contextlib import closing

from ..automation import rules as event_rules
from ..automation import worker
from . import erasure, rulesets
from ..database import access_store, analysis_store, market_store, personnel_store, product_approval_store, adjustment_store, annuity_store, attachment_store, bank_store, clock, conclusion_store, confirmation_store, conversation_store, delivery_store, disclosure_store, dispute_rule_store, dispute_store, experiment_store, incident_store, it_store, mail_store, oversight_store, proceeding_store, recourse_store, recovery_rule_store, recovery_store, refund_store, renewal_store, report_store, review_store, sanctions_store, settlement, small_claim_store, termination_store, transfer_store, withdrawal_store, worklist_store
from ..database.store import open_store
from ..modules.billing import dunning, refunds
from ..modules.billing import service as billing
from ..modules.claims import small_claims
from ..modules.access import personnel
from ..modules.analytics import as_if
from ..modules.experiments import register as experiment_register
from ..modules.market import tariff_rules
from ..modules.disputes import recoveries
from ..modules.documents import deliveries
from ..modules.followups import rules as followups
from ..modules.law_compliance_reporting.reports import figures as reports
from ..modules.oversight import journal as oversight
from ..modules.oversight import register, sampling
from ..modules.incidents.rules import VERSION as INCIDENT_VERSION
from ..modules.it_operations.rules import VERSION as IT_VERSION
from ..modules.disclosure.rules import VERSION as DISCLOSURE_VERSION
from ..modules.product_approval.rules import VERSION as PRODUCT_VERSION
from ..modules.worklist.register import VERSION as WORKLIST_VERSION
from ..modules.policies import transfers
from ..processes.portal_access import service as portal_access

CONCLUSION_JOB = "application-conclusion"
ACCESS_JOB = "portal-invitations"
RENEWAL_JOB = "contract-renewals"
ADJUSTMENT_JOB = "premium-adjustments"
JOB = "follow-up-invoices"
DUNNING_JOB = "dunning"
PROPOSAL_JOB = "termination-proposals"
REFUND_JOB = "withdrawal-refunds"
EVENT_JOB = "event-decisions"
DELIVERY_JOB = "document-delivery"
MAIL_JOB = "mail-hints"
MAILBOX_JOB = "mailbox"
DISPUTE_JOB = "disputes"
EXPERIMENT_JOB = "experiments"
OVERSIGHT_JOB = register.OVERSIGHT
WORKLIST_JOB = register.WORKLIST
RETRY_JOB = register.DELIVERY_RETRIES
REVIEW_JOB = register.REVIEW_CLOSURE
TRANSFER_JOB = register.TRANSFERS
REMEDY_JOB = register.DISPUTE_REMEDIES
RECOVERY_JOB = register.RECOVERY_PROPOSALS
ERASURE_JOB = register.ERASURE
REPORT_JOB = register.QUARTERLY_REPORTS
BANK_JOB = register.BANK
SANCTIONS_JOB = register.SANCTIONS
SMALL_CLAIM_JOB = register.SMALL_CLAIMS
EXPERIMENT_START_JOB, TARIFF_JOB, STAFF_JOB, IDEA_JOB = register.EXPERIMENT_STARTS, register.TARIFF_ADOPTION, register.STAFF_ACCOUNTS, register.PRODUCT_IDEAS
INCIDENT_JOB = register.INCIDENTS
IT_JOB = register.IT_OPERATIONS
PRODUCT_JOB = register.PRODUCT_MONITORING
DISCLOSURE_JOB = register.DISCLOSURES
ANNUITY_JOB = register.ANNUITIES
RECOURSE_JOB = register.RECOURSE
CHECK_SECONDS = 3600


def _record(db, run_id, policy_id, outcome, detail, recorded, today, invoice_id=None):
    db.execute("""
        INSERT INTO job_run_items (run_id, policy_id, invoice_id, outcome, detail, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (run_id, policy_id, invoice_id, outcome, detail, recorded, today))


def _renewals(db, policy_id, today, recorded):
    return renewal_store.renew_due(db, policy_id, today)


def _adjustments(db, policy_id, today, recorded):
    return adjustment_store.adjust_due(db, policy_id, today)


def _follow_up(db, policy_id, today, recorded):
    return [(invoice["number"], invoice["id"]) for invoice in settlement.follow_up(db, policy_id, today, recorded)]


def _dunning(db, policy_id, today, recorded):
    return [(f"Mahnstufe {notice['stage']}, Verfahren {notice['case_id']}", None)
            for notice in settlement.dunning_notices(db, policy_id, today, recorded)]


def _proposals(db, policy_id, today, recorded):
    return [(f"Kündigungsvorschlag {proposal['id']}, " + (f"Verfahren {proposal['case_id']}" if proposal["case_id"] else
                                                         f"statt der Verlängerung zum {proposal['term_end']}"), None)
            for proposal in termination_store.propose(db, policy_id, today, recorded)]


def _refunds(db, policy_id, today, recorded):
    return refund_store.process(db, policy_id, today, recorded)


def _events(db, policy_id, today, recorded):
    reviews = worker.process_policy(db, policy_id, recorded)
    # Ereignisse von außen können Verträge nennen, die hier nicht geführt werden. Sie stehen nur in der Prüfliste.
    known = db.execute("SELECT 1 FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()
    return [(detail, None) for detail in reviews] if known else []


def _deliveries(db, policy_id, today, recorded):
    return delivery_store.deliver_due(db, policy_id, today, recorded)


class _Held(Exception):
    """Der Ablauf wurde während des Laufs angehalten."""


def _held(job, ruleset, path):
    """Ergebnis eines angehaltenen Laufs. Er gilt als nicht erledigt, der Server versucht ihn stündlich erneut."""
    state = oversight_store.standing(job, ruleset, path)
    return None if state == "running" else {"job": job, "run_id": None, "checked": 0, "created": 0, "failed": 0, "held": state}


def _run(job, ruleset, find, handle, today, path):
    if held := _held(job, ruleset, path):
        return held
    started = clock.utc_now()
    today = clock.effective_date(today or clock.business_day(started))
    created = failed = 0
    stopped = False
    with closing(open_store(path)) as db:
        with db:
            run_id = db.execute("INSERT INTO job_runs (job, ruleset, recorded_at, effective_at) VALUES (?, ?, ?, ?)",
                                (job, ruleset, started, today)).lastrowid
        policies = find(db, today)
        for policy_id in policies:
            recorded = clock.utc_now()
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    if not oversight.may_run(db, job, ruleset):
                        raise _Held
                    results = handle(db, policy_id, today, recorded)
                    for detail, invoice_id in results:
                        _record(db, run_id, policy_id, "created", detail, recorded, today, invoice_id)
                created += len(results)
            except _Held:  # Ohne Ende gilt der Lauf als offen und wird nach der Fortsetzung nachgeholt.
                stopped = True
                break
            except Exception as error:  # Ein fehlerhafter Vertrag darf die übrigen nicht aufhalten.
                failed += 1
                with db:
                    _record(db, run_id, policy_id, "failed", f"{type(error).__name__}: {error}"[:500], recorded, today)
        with db:
            db.execute("UPDATE job_runs SET finished_at = ?, checked = ?, created = ?, failed = ? WHERE id = ?",
                       (None if stopped else clock.utc_now(), len(policies), created, failed, run_id))
    return {"job": job, "run_id": run_id, "checked": len(policies), "created": created, "failed": failed}


def run_conclusions(today=None, path=None):
    """Führt fällige Schritte offener Anträge aus: Fristablauf, Anfragen zu Altanträgen und gescheiterte Abschlüsse."""
    if held := _held(CONCLUSION_JOB, conclusion_store.RULES.version, path):
        return held
    started, steps, failed = clock.utc_now(), 0, 0
    today = clock.effective_date(today or clock.business_day(started))
    with closing(open_store(path)) as db:
        with db:
            run_id = db.execute("INSERT INTO job_runs (job, ruleset, recorded_at, effective_at) VALUES (?, ?, ?, ?)",
                                (CONCLUSION_JOB, conclusion_store.RULES.version, started, today)).lastrowid
        waiting = conclusion_store.open_applications(db)
    for application_id in waiting:
        try:
            steps += len(conclusion_store.advance(application_id, path))
        except Exception as error:  # Protokollzeilen eines Laufs gehören zu Verträgen, hier gibt es noch keinen.
            failed += 1
            print(f"Antrag {application_id}: {type(error).__name__}: {error}")
    with closing(open_store(path)) as db, db:
        db.execute("UPDATE job_runs SET finished_at = ?, checked = ?, created = ?, failed = ? WHERE id = ?",
                   (clock.utc_now(), len(waiting), steps, failed, run_id))
    return {"job": CONCLUSION_JOB, "run_id": run_id, "checked": len(waiting), "created": steps, "failed": failed}


def run_invitations(today=None, path=None):
    """Sendet offene Einladungen erneut und beendet abgelaufene Codes."""
    if held := _held(ACCESS_JOB, access_store.RULES.version, path):
        return held
    started = clock.utc_now()
    today = clock.effective_date(today or clock.business_day(started))
    with closing(open_store(path)) as db, db:
        run_id = db.execute("INSERT INTO job_runs (job, ruleset, recorded_at, effective_at) VALUES (?, ?, ?, ?)",
                            (ACCESS_JOB, access_store.RULES.version, started, today)).lastrowid
    done, failed = portal_access.send_due(path)
    sent = sum(outcome == "sent" for outcome in done.values())
    access_store.expire(path)
    confirmation_store.discard_finished(path)
    with closing(open_store(path)) as db, db:
        db.execute("UPDATE job_runs SET finished_at = ?, checked = ?, created = ?, failed = ? WHERE id = ?",
                   (clock.utc_now(), len(done) + failed, sent, failed, run_id))
    return {"job": ACCESS_JOB, "run_id": run_id, "checked": len(done) + failed, "created": sent, "failed": failed}


def run_renewals(today=None, path=None):
    """Verlängert befristete Verträge vor ihrem Ende oder lässt sie nach abgelehnter Prüfung auslaufen."""
    return _run(RENEWAL_JOB, renewal_store.RULESET, renewal_store.policies_due, _renewals, today, path)


def run_adjustments(today=None, path=None):
    """Setzt freigegebene Beitragsanpassungen um. Jeder Vertrag wird je Anpassung höchstens einmal geändert."""
    return _run(ADJUSTMENT_JOB, adjustment_store.RULESET, adjustment_store.policies_due, _adjustments, today, path)


def run(today=None, path=None):
    """Erstellt fällige Folgerechnungen. Eine Wiederholung erzeugt keine weiteren Rechnungen."""
    return _run(JOB, billing.FOLLOW_UP_RULESET, billing.policies_due_for_follow_up, _follow_up, today, path)


def run_dunning(today=None, path=None):
    """Erstellt fällige Mahnungen. Eine Wiederholung am selben Tag erzeugt keine weiteren."""
    return _run(DUNNING_JOB, dunning.RULES.version, dunning.policies_to_check, _dunning, today, path)


def run_proposals(today=None, path=None):
    """Schlägt nach abgeschlossener Mahnung eine Kündigung vor. Die Entscheidung trifft ein Mensch."""
    return _run(PROPOSAL_JOB, termination_store.PROPOSAL_RULESET, termination_store.policies_to_propose, _proposals,
                today, path)


def run_refunds(today=None, path=None):
    """Wiederholt gescheiterte Prüfungen von Widerrufen und zahlt danach fällige Guthaben aus, nie ohne Sanktionsliste von heute."""
    still_open = withdrawal_store.evaluate_open(path)
    try:
        sanctions_store.ensure_current(path)
    except sanctions_store.Held as error:  # Aufträge entstehen trotzdem, nur ausgezahlt wird nichts.
        print(error)
    result = _run(REFUND_JOB, refunds.RULESET, refund_store.policies_due, _refunds, today, path)
    return dict(result, failed=result["failed"] + still_open)


def run_bank(today=None, path=None):
    """Ordnet offene Umsätze zu und vergleicht Bank und Buchung."""
    return _supervise(BANK_JOB, bank_store.RULESET, (lambda: bank_store.supervise(path), lambda: bank_store.reconcile(path)), today, path)


def run_sanctions(today=None, path=None):
    """Holt die Sanktionsliste und prüft alle Kunden, die noch nicht mit ihr verglichen sind."""
    return _supervise(SANCTIONS_JOB, sanctions_store.RULESET, (lambda: sanctions_store.screen_customers(path),), today, path)


def run_small_claims(today=None, path=None):
    """Prüft bestätigte kleine Schäden nach Regel und löscht alte Auffälligkeiten."""
    return _supervise(SMALL_CLAIM_JOB, small_claims.RULES.version, (lambda: small_claim_store.scan_hints(path), lambda: small_claim_store.supervise(path), lambda: small_claim_store.forget_hints(path)), today, path)


def run_experiment_starts(today=None, path=None):
    """Startet Experimente innerhalb einer freigegebenen Art und prüft deren Abbruchregel."""
    return _supervise(EXPERIMENT_START_JOB, experiment_register.START_RULES.version, (experiment_store.abort_harmful, lambda: experiment_store.start_within_kinds(today)), today, path)


def run_tariff_adoption(today=None, path=None):
    """Übernimmt eindeutige Tarifvorschläge, solange die gemessene Fehlerquote klein ist."""
    return _supervise(TARIFF_JOB, tariff_rules.ADOPTION.version, (market_store.adopt_tariffs,), today, path)


def run_staff_accounts(today=None, path=None):
    """Legt Konten aus der Personaldatei an und sperrt sie am Austrittstag."""
    return _supervise(STAFF_JOB, personnel.RULES.version, (lambda: personnel_store.apply(today),), today, path)


def run_product_ideas(today=None, path=None):
    """Rechnet Leistungsideen neu, wenn sich Schäden, Regeln oder Produkt geändert haben."""
    return _supervise(IDEA_JOB, as_if.RECALCULATION, (analysis_store.recalculate,), today, path)


def run_events(today=None, path=None):
    """Wertet neue Vertragsereignisse aus. Unklare Fälle kommen in die Prüfliste."""
    return _run(EVENT_JOB, event_rules.RULESET, worker.policies_open, _events, today, path)


def _supervise(job, ruleset, checks, today, path):
    """Lauf ohne Bezug zu einzelnen Verträgen. Jede Prüfung liefert die Zahl der geprüften, geänderten und gescheiterten Einträge."""
    # Ein Ablauf auf Probe läuft auch ohne Freigabe. Dann rechnet er nur mit, das prüft er je Fall selbst.
    if not register.PROCESSES[job].trial and (held := _held(job, ruleset, path)):
        return held
    started = clock.utc_now()
    today = clock.effective_date(today or clock.business_day(started))
    with closing(open_store(path)) as db, db:
        run_id = db.execute("INSERT INTO job_runs (job, ruleset, recorded_at, effective_at) VALUES (?, ?, ?, ?)",
                            (job, ruleset, started, today)).lastrowid
    checked, created, failed = map(sum, zip(*(check() for check in checks)))
    with closing(open_store(path)) as db, db:
        db.execute("UPDATE job_runs SET finished_at = ?, checked = ?, created = ?, failed = ? WHERE id = ?",
                   (clock.utc_now(), checked, created, failed, run_id))
    return {"job": job, "run_id": run_id, "checked": checked, "created": created, "failed": failed}


def run_mailbox(today=None, path=None):
    """Prüft offene Dateien erneut, sichert die Zuständigkeit im Postfach und meldet überfällige Anliegen."""
    return _supervise(MAILBOX_JOB, conversation_store.RULES.version,
                      (lambda: attachment_store.recheck(path), lambda: conversation_store.supervise(today, path)), today, path)


def run_disputes(today=None, path=None):
    """Sichert die Zuständigkeit für Einsprüche und Verfahren, meldet überfällige, erinnert an Fristen und lässt ausgeglichene Klagevorschläge verfallen."""
    return _supervise(DISPUTE_JOB, f"{dispute_store.RULES.version}, {proceeding_store.RULES.version}, {recoveries.RULES.version}",
                      (lambda: dispute_store.supervise(today, path), lambda: proceeding_store.supervise(today, path), lambda: recovery_store.supervise(today, path)), today, path)


def run_deliveries(today=None, path=None):
    """Unternimmt je offenem Versandauftrag höchstens einen Versuch am Tag."""
    return _run(DELIVERY_JOB, deliveries.RULESET, delivery_store.policies_due, _deliveries, today, path)


def run_mail_hints(today=None, path=None):
    """Weist auf ungelesene Nachrichten hin, holt gescheiterte Hinweise nach und leert die lokale Ablage."""
    return _supervise(MAIL_JOB, mail_store.RULES.version, (lambda: mail_store.send_due(today, path),), today, path)


def run_experiments(today=None, path=None):
    """Hält das Ende der Laufzeit fest und löscht einzelne Daten nach der Frist."""
    return _supervise(EXPERIMENT_JOB, experiment_store.RULES.version, (lambda: experiment_store.supervise(today),), today, path)


def run_oversight(today=None, path=None):
    """Zieht Stichproben aus automatischen Entscheidungen und erstellt den Monatsbericht für die Geschäftsleitung."""
    return _supervise(OVERSIGHT_JOB, sampling.RULES.version, (lambda: oversight_store.supervise(today, path),), today, path)


def run_worklist(today=None, path=None):
    """Erinnert die Vertretung an Fälle im Arbeitskorb, deren Frist bald endet."""
    def check():
        checked, sent = worklist_store.remind(today, path)
        return checked, sent, 0

    return _supervise(WORKLIST_JOB, WORKLIST_VERSION, (check,), today, path)


def run_retries(today=None, path=None):
    """Gibt gescheiterte Versandaufträge einmal neu frei."""
    return _supervise(RETRY_JOB, followups.RETRIES.version, (lambda: delivery_store.retry_failed(today, path),), today, path)


def run_reviews(today=None, path=None):
    """Schließt Einträge der Prüfliste, deren Dokument inzwischen vorliegt."""
    return _supervise(REVIEW_JOB, followups.REVIEWS, (lambda: review_store.close_completed(today, path),), today, path)


def run_transfers(today=None, path=None):
    """Beendet abgelaufene Einladungen und führt Übertragungen nach der Widerrufsfrist aus."""
    return _supervise(TRANSFER_JOB, transfers.RULES.version, (lambda: transfer_store.run(today, path),), today, path)


def run_remedies(today=None, path=None):
    """Gibt Einsprüchen statt, deren angegriffener Punkt nachweislich erledigt ist."""
    return _supervise(REMEDY_JOB, followups.REMEDIES, (lambda: dispute_rule_store.supervise(today, path),), today, path)


def run_recovery_proposals(today=None, path=None):
    """Schlägt Mahnbescheide für überfällige Beiträge vor."""
    return _supervise(RECOVERY_JOB, followups.RECOVERY_PROPOSALS.version, (lambda: recovery_rule_store.supervise(today, path),), today, path)


def run_erasure(today=None, path=None):
    """Der monatliche Löschlauf. Er zählt immer ab heute, ein nachgeholter Stichtag ändert daran nichts."""
    return _supervise(ERASURE_JOB, rulesets.current()[register.ERASURE], (lambda: erasure.scheduled(path),), today, path)


def run_reports(today=None, path=None):
    """Entwirft den Quartalsbericht. Er zählt immer ab heute, weil er den heutigen Kenntnisstand festhält."""
    return _supervise(REPORT_JOB, reports.RULESET, (lambda: report_store.draft_due(path),), today, path)


def run_incidents(today=None, path=None):
    """Erkennt auffällige Anmeldungen und erinnert an Meldefristen. Läuft stündlich, weil die Fristen in Stunden laufen."""
    return _supervise(INCIDENT_JOB, INCIDENT_VERSION, (lambda: incident_store.detect(path), lambda: incident_store.remind(path)), today, path)


def run_it_operations(today=None, path=None):
    """Sichert alle Daten, prüft wöchentlich eine Sicherung und speichert das Systemverzeichnis. Zählt immer ab heute."""
    return _supervise(IT_JOB, IT_VERSION, (lambda: it_store.run_backups(path), lambda: it_store.record_systems(path)), today, path)


def run_product_monitoring(today=None, path=None):
    """Misst jedes Produkt einmal im Monat. Zählt immer ab heute."""
    return _supervise(PRODUCT_JOB, PRODUCT_VERSION, (lambda: product_approval_store.measure_due(path),), today, path)


def run_disclosures(today=None, path=None):
    """Schließt Fälle zu falschen Angaben und Gefahrerhöhung, deren letzter Tag vorbei ist."""
    return _supervise(DISCLOSURE_JOB, DISCLOSURE_VERSION, (lambda: disclosure_store.supervise(today, path),), today, path)


def run_annuities(today=None, path=None):
    """Zahlt fällige Raten freigegebener Renten."""
    return _supervise(ANNUITY_JOB, annuity_store.RULES.version, (lambda: annuity_store.pay_due(today, path),), today, path)


def run_recourse(today=None, path=None):
    """Prüft nach jeder Zahlung zu einem Schaden, ob ein Dritter mithaftet."""
    return _supervise(RECOURSE_JOB, recourse_store.RULES.version, (lambda: recourse_store.supervise(today, path),), today, path)


# Die Sicherung vor allen anderen: So bleibt der Stand vor den Läufen des Tages erhalten, und kein Fehler danach verhindert sie.
# Verlängerungen zuerst: Danach berechnet die Folgerechnung den neuen Zeitraum nicht noch einmal.
# Anpassungen vor der Folgerechnung, damit diese den neuen Beitrag verwendet.
# Versand nach allen Läufen, die Dokumente erstellen. Er sendet den Hinweis dazu, danach folgen Hinweise auf Nachrichten.
# Die Freigabe zum erneuten Versuch davor, die Prüfliste nach der Auswertung, die Abhilfe vor der Fristenprüfung der Einsprüche.
# Quartalsbericht und Kennzahlen der Produkte nach allen Buchungen des Tages. Die Aufsicht zuletzt, damit sie die Entscheidungen des Tages sieht.
# Umsätze vor den Mahnungen, damit niemand trotz Zahlung gemahnt wird. Die Sanktionsprüfung vor den Auszahlungen und den kleinen Schäden.
# Der Rückgriff nach den Renten und kleinen Schäden, damit er die Zahlungen des Tages kennt.
# Abschlüsse vor allen anderen, damit neue Verträge am selben Tag berücksichtigt werden.
JOBS = ((IT_JOB, run_it_operations), (CONCLUSION_JOB, run_conclusions), (ACCESS_JOB, run_invitations), (RENEWAL_JOB, run_renewals), (ADJUSTMENT_JOB, run_adjustments), (TRANSFER_JOB, run_transfers), (JOB, run), (BANK_JOB, run_bank), (SANCTIONS_JOB, run_sanctions), (SMALL_CLAIM_JOB, run_small_claims), (DUNNING_JOB, run_dunning), (PROPOSAL_JOB, run_proposals),
        (REFUND_JOB, run_refunds), (EVENT_JOB, run_events), (REVIEW_JOB, run_reviews), (RETRY_JOB, run_retries), (DELIVERY_JOB, run_deliveries), (MAIL_JOB, run_mail_hints), (MAILBOX_JOB, run_mailbox),
        (REMEDY_JOB, run_remedies), (DISPUTE_JOB, run_disputes), (RECOVERY_JOB, run_recovery_proposals), (EXPERIMENT_JOB, run_experiments), (ERASURE_JOB, run_erasure),
        (REPORT_JOB, run_reports), (PRODUCT_JOB, run_product_monitoring), (DISCLOSURE_JOB, run_disclosures), (ANNUITY_JOB, run_annuities), (RECOURSE_JOB, run_recourse), (EXPERIMENT_START_JOB, run_experiment_starts), (TARIFF_JOB, run_tariff_adoption), (STAFF_JOB, run_staff_accounts), (IDEA_JOB, run_product_ideas), (INCIDENT_JOB, run_incidents), (WORKLIST_JOB, run_worklist), (OVERSIGHT_JOB, run_oversight))


def run_all(today=None, path=None):
    return [job(today, path) for _, job in JOBS]


def run_if_due(path=None):
    """Startet jeden Lauf, der heute noch nicht abgeschlossen wurde."""
    with closing(open_store(path)) as db:
        done = {row[0] for row in db.execute(
            "SELECT job FROM job_runs WHERE effective_at = ? AND finished_at IS NOT NULL", (clock.today(),))}
    return [job(path=path) for name, job in JOBS if name not in done] or None


def _loop(stop):
    while not stop.is_set():
        try:
            results = run_if_due() or []
            if all(result["job"] != INCIDENT_JOB for result in results):
                results += [result for result in [run_incidents()] if result["created"] or result["failed"]]
            for result in results:
                print(summary(result))
        except Exception as error:  # Der Server bleibt erreichbar, der nächste Versuch folgt nach der Pause.
            print(f"Tageslauf fehlgeschlagen: {type(error).__name__}: {error}")
        stop.wait(CHECK_SECONDS)


def start_background():
    """Prüft beim Serverstart und danach stündlich, ob der Tageslauf fällig ist."""
    stop = threading.Event()
    threading.Thread(target=_loop, args=(stop,), name="daily-jobs", daemon=True).start()
    return stop


def summary(result):
    if result.get("held"):
        return f"Tageslauf: {register.PROCESSES[result['job']].title}, nicht ausgeführt. {oversight.STATES[result['held']]}."
    if result["job"] == OVERSIGHT_JOB:
        return (f"Tageslauf: {result['checked']} automatische Entscheidungen betrachtet, {result['created']} Stichproben und Berichte erstellt, "
                f"{result['failed']} Fehler.")
    if result["job"] == INCIDENT_JOB:
        return f"Vorfälle: {result['checked']} Prüfungen, {result['created']} neue Vorfälle oder Erinnerungen, {result['failed']} Fehler."
    if result["job"] == IT_JOB:
        return f"IT-Betrieb: {result['created']} Schritte erledigt (Sicherung, Probe, Löschung, Verzeichnis), {result['failed']} Fehler."
    if result["job"] == WORKLIST_JOB:
        return f"Tageslauf: {result['checked']} Fälle mit naher Frist, {result['created']} Erinnerungen erstellt, {result['failed']} Fehler."
    if result["job"] in (RETRY_JOB, REVIEW_JOB, TRANSFER_JOB, REMEDY_JOB, RECOVERY_JOB, ERASURE_JOB):
        return (f"Tageslauf: {register.PROCESSES[result['job']].title}: {result['checked']} Fälle geprüft, {result['created']} ausgeführt, "
                f"{result['failed']} Fehler.")
    if result["job"] == BANK_JOB:
        return f"Tageslauf: {result['checked']} Umsätze und Buchungen verglichen, {result['created']} zugeordnet oder als Abweichung gemeldet, {result['failed']} Fehler."
    if result["job"] == SANCTIONS_JOB:
        return f"Tageslauf: {result['checked']} Namen mit der Sanktionsliste verglichen, {result['created']} neue Treffer, {result['failed']} Fehler."
    if result["job"] == SMALL_CLAIM_JOB:
        return f"Tageslauf: {result['checked']} bestätigte Schäden geprüft, {result['created']} zugesagt oder alte Auffälligkeiten gelöscht, {result['failed']} Fehler."
    if result["job"] == EXPERIMENT_START_JOB:
        return f"Tageslauf: {result['checked']} Experimente geprüft, {result['created']} gestartet oder abgeschaltet, {result['failed']} Fehler."
    if result["job"] == TARIFF_JOB:
        return f"Tageslauf: {result['checked']} Tarifvorschläge geprüft, {result['created']} übernommen, {result['failed']} Fehler."
    if result["job"] == STAFF_JOB:
        return f"Tageslauf: {result['checked']} Personen geprüft, {result['created']} Konten angelegt oder gesperrt, {result['failed']} Fehler."
    if result["job"] == IDEA_JOB:
        return f"Tageslauf: {result['checked']} Leistungsideen geprüft, {result['created']} neu berechnet, {result['failed']} Fehler."
    if result["job"] == CONCLUSION_JOB:
        return (f"Tageslauf: {result['checked']} offene Anträge geprüft, {result['created']} Schritte ausgeführt, "
                f"{result['failed']} Fehler.")
    if result["job"] == ACCESS_JOB:
        return (f"Tageslauf: {result['checked']} offene Einladungen geprüft, {result['created']} Schreiben mit Code versendet, "
                f"{result['failed']} Fehler.")
    if result["job"] == MAIL_JOB:
        return (f"Tageslauf: {result['checked']} Kunden mit neuer Post im Portal geprüft, {result['created']} Hinweise per E-Mail erstellt, "
                f"{result['failed']} Fehler.")
    if result["job"] == REPORT_JOB:
        return (f"Tageslauf: {result['checked']} fällige Quartalsberichte geprüft, {result['created']} Entwürfe erstellt, "
                f"{result['failed']} Fehler.")
    if result["job"] == RECOURSE_JOB:
        return f"Tageslauf: {result['checked']} bezahlte Schäden auf einen Rückgriff geprüft, {result['created']} Fälle geändert, {result['failed']} Fehler."
    if result["job"] == ANNUITY_JOB:
        return f"Tageslauf: {result['checked']} fällige Rentenraten, {result['created']} gezahlt, {result['failed']} Fehler oder angehalten."
    if result["job"] == DISCLOSURE_JOB:
        return (f"Tageslauf: {result['checked']} Fälle zu falschen Angaben und Gefahrerhöhung geprüft, {result['created']} nach Fristablauf geschlossen, "
                f"{result['failed']} Fehler.")
    if result["job"] == PRODUCT_JOB:
        return (f"Tageslauf: {result['checked']} Produkte geprüft, für {result['created']} Kennzahlen berechnet, "
                f"{result['failed']} Fehler.")
    if result["job"] == EXPERIMENT_JOB:
        return (f"Tageslauf: {result['checked']} Experimente geprüft, {result['created']} Schritte ausgeführt, "
                f"{result['failed']} Fehler.")
    if result["job"] == DISPUTE_JOB:
        return (f"Tageslauf: {result['checked']} offene Einsprüche geprüft, {result['created']} Schritte ausgeführt, "
                f"{result['failed']} Fehler.")
    if result["job"] == MAILBOX_JOB:
        return (f"Tageslauf: {result['checked']} wartende Anliegen und Dateien geprüft, {result['created']} Schritte ausgeführt, "
                f"{result['failed']} Fehler.")
    kind = {RENEWAL_JOB: "Entscheidungen zur Verlängerung", ADJUSTMENT_JOB: "Entscheidungen zur Beitragsanpassung", JOB: "Rechnungen", DUNNING_JOB: "Mahnungen", PROPOSAL_JOB: "Kündigungsvorschläge",
            REFUND_JOB: "Erstattungen",
            EVENT_JOB: "Einträge der Prüfliste", DELIVERY_JOB: "Zustellversuche"}[result["job"]]
    return (f"Tageslauf: {result['checked']} Verträge geprüft, {result['created']} {kind} erstellt, "
            f"{result['failed']} Fehler.")
