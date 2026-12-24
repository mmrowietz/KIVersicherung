"""Täglicher Lauf. Jeder Vertrag wird in einer eigenen Transaktion bearbeitet."""
import threading
from contextlib import closing

from ..database import clock, settlement
from ..database.store import open_store
from ..modules.billing import service as billing

JOB = "follow-up-invoices"
CHECK_SECONDS = 3600


def _record(db, run_id, policy_id, outcome, detail, recorded, today, invoice_id=None):
    db.execute("""
        INSERT INTO job_run_items (run_id, policy_id, invoice_id, outcome, detail, recorded_at, effective_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (run_id, policy_id, invoice_id, outcome, detail, recorded, today))


def run(today=None, path=None):
    """Erstellt fällige Folgerechnungen. Eine Wiederholung erzeugt keine weiteren Rechnungen."""
    started = clock.utc_now()
    today = clock.effective_date(today or started[:10])
    created = failed = 0
    with closing(open_store(path)) as db:
        with db:
            run_id = db.execute("INSERT INTO job_runs (job, ruleset, recorded_at, effective_at) VALUES (?, ?, ?, ?)",
                                (JOB, billing.FOLLOW_UP_RULESET, started, today)).lastrowid
        policies = billing.policies_due_for_follow_up(db, today)
        for policy_id in policies:
            recorded = clock.utc_now()
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    invoices = settlement.follow_up(db, policy_id, today, recorded)
                    for invoice in invoices:
                        _record(db, run_id, policy_id, "created", invoice["number"], recorded, today, invoice["id"])
                created += len(invoices)
            except Exception as error:  # Ein fehlerhafter Vertrag darf die übrigen nicht aufhalten.
                failed += 1
                with db:
                    _record(db, run_id, policy_id, "failed", f"{type(error).__name__}: {error}"[:500], recorded, today)
        with db:
            db.execute("UPDATE job_runs SET finished_at = ?, checked = ?, created = ?, failed = ? WHERE id = ?",
                       (clock.utc_now(), len(policies), created, failed, run_id))
    return {"run_id": run_id, "checked": len(policies), "created": created, "failed": failed}


def run_if_due(path=None):
    """Startet den Lauf, sofern er heute noch nicht abgeschlossen wurde."""
    with closing(open_store(path)) as db:
        done = db.execute("SELECT 1 FROM job_runs WHERE job = ? AND effective_at = ? AND finished_at IS NOT NULL",
                          (JOB, clock.utc_now()[:10])).fetchone()
    return None if done else run(path=path)


def _loop(stop):
    while not stop.is_set():
        try:
            result = run_if_due()
            if result:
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
    return (f"Tageslauf: {result['checked']} Verträge geprüft, {result['created']} Rechnungen erstellt, "
            f"{result['failed']} Fehler.")
