"""Arbeitskorb: liest bei jedem Aufruf alle offenen Fälle aus den Fachbeständen.

Der Korb speichert keine Fälle. Entfällt der Grund, verschwindet der Fall von selbst. Gespeichert werden nur die Vertretung je Art und die Erinnerungen.
"""
from contextlib import closing
from datetime import date, timedelta

from . import bank_store, claim_store, clock, experiment_store, governance_store, legal_store, market_store, receivables, recovery_statement
from .store import open_store
from ..auth import service as auth
from ..jobs import rulesets
from ..modules.bank import journal as bank
from ..modules.billing import refunds
from ..modules.claims import payments as claim_payments, repository as claims, small_claim_journal, small_claims
from ..modules.customers import conversations, deaths
from ..modules.disclosure.rules import KINDS as DISCLOSURE_KINDS
from ..modules.disputes import journal as disputes, proceedings, recoveries
from ..modules.followups import journal as rule_journal
from ..modules.governance.register import FUNCTIONS
from ..modules.governance import journal as governance
from ..modules.incidents import journal as incidents
from ..modules.incidents.drafts import moment_text
from ..modules.law_compliance_reporting.reports import journal as reports, quarters
from ..modules.oversight import journal as oversight, register as processes, sampling
from ..modules.policies import adjustments, periods
from ..modules.reasons import journal as reasons
from ..modules.sanctions import journal as sanctions
from ..modules.worklist.register import KINDS, LAW, OWN, REMINDER_DAYS, VERSION

ENTRY_DAYS = 5     # So lange darf ein unklarer Umsatz höchstens offen bleiben
ACCOUNT_DAYS = 14  # So lange hat der Kunde Zeit, ein Konto zu nennen, bevor eine Person nachfasst
NOTICE_DAYS = 40  # Letzter Tag für die Mitteilung einer Beitragsanpassung, siehe premium_adjustment.py


class UnknownKind(ValueError):
    pass


def _case(kind, key, title, reason, *, due=None, basis=None, source=None, href=None, assignee=None):
    return {"kind": kind, "key": str(key), "title": title, "reason": reason, "due_on": due, "basis": basis, "source": source,
            "assignee": assignee, "href": href or KINDS[kind].page}


def _add_days(day, days):
    return str(date.fromisoformat(day) + timedelta(days=days))


def _claims(db, today):
    referred = small_claim_journal.last_reasons(db)
    for claim in claims.recent(db, None, 1000)[0]:
        link = f"#/claims/{claim['id']}"
        if claim["status"] not in ("decided", "closed"):
            day = clock.business_day(claim["recorded_at"])
            yield _case("claim", claim["id"], f"Schaden {claim['number']}", " ".join(("Über die Deckung entscheidet eine Person.", *referred.get(claim["id"], ()))),
                        due=str(periods.month_after_receipt(date.fromisoformat(day))), basis="§ 14 Abs. 2 VVG: danach kann ein Abschlag verlangt werden",
                        source=LAW, href=link)
    for item in claim_store._advance_requests(db):
        yield _case("claim-advance", item["claim_id"], f"Schaden {item['number']}", "Der Kunde hat einen Abschlag verlangt.",
                    basis="§ 14 Abs. 2 VVG: ohne Verzug zu beantworten", source=LAW, href=f"#/claims/{item['claim_id']}")
    for item in claim_payments.pending(db):
        yield _case("claim-payment", f"{item['claim_id']}-{item['position']}", f"Schaden {item['number']}, Nr. {item['position']}",
                    "Die Zahlung braucht eine zweite Person.", href=f"#/claims/{item['claim_id']}")
    for item in proceedings.defences(db):
        if item["state"] != "ended":
            yield _case("defence", item["id"], item["number"], f"Abwehr vor {item['body']} führt eine Person.", assignee=item["assignee"],
                        href=f"#/claims/{item['claim_id']}")


def _disputes(db, today):
    running = proceedings.alerts(db, proceedings.running(db), today)
    for item in disputes.open_ones(db):
        yield _case("dispute", item["id"], item["number"], "Über den Einspruch entscheidet eine unbeteiligte Person.", due=item["due_on"],
                    basis="Frist der Einspruchsregel", source=OWN, href=f"#/disputes/{item['id']}", assignee=item.get("assignee"))
    for owner, alerts in running.items():
        first = alerts[0]
        unread = first["state"] == "unread"
        yield _case("proceeding", owner, first["label"], "In einem Schreiben sind mögliche Fristen nicht geprüft." if unread else "Eine Frist in einem Verfahren braucht Aufmerksamkeit.",
                    due=first["due_on"], basis="Prüfung bis zum nächsten Werktag, früher bei einer kürzeren Frist" if unread else "Frist aus dem Verfahren", source=OWN if unread else LAW, href="#/disputes")


def _conversations(db, today):
    for item in conversations.waiting(db):
        yield _case("mailbox", item["id"], item["subject"], "Eilig: mögliche Kündigung, Widerruf, Einspruch, Gerichtssache oder Beschwerde." if item["urgent"] else "Der Kunde wartet auf eine Antwort.", due=item["due_on"],
                    basis="Frist der Postfachregel", source=OWN, href=f"#/mailbox/{item['id']}", assignee=item.get("assignee"))


def _limitation_day(limitations):
    """Frühester Tag der Verjährung, vor dem gewarnt wird."""
    return min((entry["on"] for entry in limitations if entry["warn"]), default=None)


def _recoveries(db, today):
    for item in recoveries.running(db):
        if item["state"] in recoveries.WAITING:
            day = _limitation_day(recovery_statement.limitation(db, part, today) for part in item["items"])
            yield _case("recovery", item["id"], item["number"], "Freigeben oder einreichen.", href=f"#/recoveries/{item['id']}",
                        due=day, basis=day and "§ 195 BGB: danach verjährt die Forderung", source=day and LAW)
    for entry in receivables.available(db, today):
        day = _limitation_day(part["limitation"] for part in entry["items"])
        if day:
            owner = entry["recourse_id"] and f"recourse-{entry['recourse_id']}" or entry["claim_id"] or f"{entry['policy_id']}-{entry['customer_id']}"
            yield _case("recovery", f"limitation-{owner}", f"Forderung zu Vertrag {entry['policy_id']}", "Die Forderung verjährt bald.",
                        due=day, basis="§ 195 BGB: danach verjährt die Forderung", source=LAW, href="#/recoveries")


def _adjustments(db, today):
    for item in adjustments.overview(db):
        if not item["outcome"]:
            yield _case("adjustment", item["id"], f"{item['product_id']} {item['percent']} % ab {item['effective_at']}",
                        "Zwei Personen der Geschäftsleitung beschließen.", due=_add_days(item["effective_at"], -NOTICE_DAYS),
                        basis="§ 40 VVG: letzter Tag für die Mitteilung", source=LAW)


def _sql(db, kind, query, title, reason):
    for row in db.execute(query).fetchall():
        yield _case(kind, row["key"], title(row), reason)


def _identity(db, today):
    yield from _sql(db, "identity", """
        SELECT a.id AS key FROM applications a
        JOIN application_decisions d ON d.id = (SELECT MAX(id) FROM application_decisions WHERE application_id = a.id)
        WHERE d.outcome = 'identity_review' AND NOT EXISTS (SELECT 1 FROM issued_policies p WHERE p.application_id = a.id)
    """, lambda row: f"Antrag {row['key']}", "Die Identität ist offen. Ein Nachweis steht aus, eine Person kann klären.")
    for row in db.execute("""
        SELECT d.id, d.contract_number, d.recorded_at FROM withdrawal_declarations d
        WHERE (SELECT outcome FROM withdrawal_results WHERE declaration_id = d.id ORDER BY id DESC LIMIT 1) = 'unmatched'
    """).fetchall():
        day = clock.business_day(row["recorded_at"])
        yield _case("withdrawal", row["id"], f"Widerruf vom {day}", "Keinem Vertrag zugeordnet.", due=_add_days(day, 14),
                    basis="§ 357a BGB: Erstattung binnen 14 Tagen", source=LAW)


def _terminations(db, today):
    from . import termination_store  # lädt Fachmodule, die selbst auf den Bestand zugreifen

    for item in termination_store.list_proposals(today):
        yield _case("termination", item["id"], f"Police {item['policy_id']}: {item['label']}", "Über eine Kündigung entscheidet eine Person.",
                    due=item["decide_until"], basis="§ 11 VVG: bis dahin muss eine Kündigung zugehen" if item["decide_until"] else None,
                    source=LAW if item["decide_until"] else None)


def _injuries(db, today):
    from . import annuity_store, expert_store, health_store

    for key, title, reason, due, claim_id in annuity_store.problems(db, today):
        yield _case("annuity", key, title, reason, due=due, basis="Eigene Regel: Prüfung spätestens nach zwölf Monaten" if due else None, source=OWN if due else None, href=f"#/injuries/{claim_id}")
    for key, title, reason, due, claim_id in expert_store.problems(db, today):
        yield _case("expert", key, title, reason, due=due, basis="Frist aus dem Auftrag", source=OWN, href=f"#/injuries/{claim_id}")
    for claim_id, position in health_store.unattended():
        yield _case("health-file", f"{claim_id}-{position}", f"Gesundheitsakte zu Schaden {claims.get(db, claim_id)['number']}, Nr. {position}",
                    "Niemand mit gültiger Zulassung ist zuständig. Bitte eine Person eintragen.", href=f"#/injuries/{claim_id}")


def _recourse(db, today):
    from . import recourse_store

    for key, title, reason, due, law, link in recourse_store.problems(db, today):
        yield _case("recourse", key, title, reason, due=due, basis="§ 195 BGB: danach verjährt der Anspruch" if law else "Eigene Frist für die Prüfung" if due else None,
                    source=LAW if law else OWN if due else None, href=link)


def _hints(db, today):
    """Ungeprüfte Auffälligkeiten und Tatsachen, die fast nur Fehlalarme liefern."""
    for item in small_claim_journal.waiting_hints(db):
        yield _case("claim-hint", item["claim_id"], f"Schaden {item['number']}", "Ungeprüfte Auffälligkeit. Bis zur Klärung ist nur die volle Leistung möglich." if item["count"] == 1 else
                    f"{item['count']} ungeprüfte Auffälligkeiten. Bis zur Klärung ist nur die volle Leistung möglich.",
                    due=_add_days(clock.business_day(item["since"]), small_claims.RULES.review_days), basis="Eigene Frist für die Klärung", source=OWN, href=f"#/claims/{item['claim_id']}")
    for item in small_claim_journal.quality(db):
        if item["alarm"]:
            yield _case("hint-quality", item["kind"], f"Auffälligkeit „{item['label']}“",
                        f"{item['harmless_since']} von {item['reviewed_since']} Treffern waren harmlos. Die Geschäftsleitung entscheidet, ob die Regel danach weiter sucht.")


def _disclosures(db, today):
    from . import disclosure_store

    for case, reason in disclosure_store.waiting(db, today):
        yield _case("disclosure-case", case["id"], f"Police {case['policy_id']}: {DISCLOSURE_KINDS[case['kind']]}", reason, due=case["act_until"],
                    basis="§ 21 Abs. 1, § 24 Abs. 3 VVG, § 124 BGB: danach geht keine Erklärung mehr rechtzeitig zu", source=LAW, href=f"#/disclosure-cases/{case['id']}")


def _operations(db, today):
    from . import delivery_store, review_store

    for item in delivery_store.list_deliveries()["deliveries"]:
        yield _case("delivery", item["id"], f"Versand {item['id']}", "Die Zustellung ist gescheitert oder angehalten.")
    for item in review_store.list_reviews()["reviews"]:
        yield _case("event-review", item["id"], item["label"], "Eine Regel gibt das Ereignis an eine Person.")


def _online(db, today):
    """Online-Meldungen eines Todesfalls und Übertragungen, die eine Regel weitergegeben hat."""
    from . import online_death_store, transfer_store

    for item in db.execute(f"SELECT r.id, r.customer_id, r.recorded_at FROM online_death_reports r WHERE {online_death_store.OPEN} ORDER BY r.recorded_at").fetchall():
        yield _case("death-report", item["id"], f"Meldung vom {clock.business_day(item['recorded_at'])}",
                    "Mahnungen und Lastschriften ruhen bis zur Prüfung." if item["customer_id"] else "Die Angaben passen zu keinem Vertrag.")
    for item in transfer_store.referred(db, today):
        yield _case("transfer", item["id"], f"Police {item['policy_id']}", "Eine Person entscheidet über die Übernahme.")


def _bank(db, today):
    """Unklare Umsätze, Abweichungen, Treffer und Guthaben, die keine Regel auszahlen kann."""
    for item in bank.waiting(db):
        yield _case("bank-entry", item["id"], f"{'Eingang' if item['direction'] == 'credit' else 'Abbuchung'} vom {item['booked_on']}",
                    bank.REASONS.get(item["reason"], "Die Regel hat ihn noch nicht ausgewertet. Solange ruhen alle Mahnungen."),
                    due=_add_days(item["since"], ENTRY_DAYS), basis="Solange ruhen Mahnungen an mögliche Zahler", source=OWN)
    for item in bank_store.deviations(db):
        yield _case("bank-deviation", f"{item['kind']}-{item['subject']}", item["label"], item["text"])
    for item in sanctions.hits(db):
        if item["outcome"] is None or item["outcome"] == "confirmed" and not item["report"]:
            yield _case("sanctions-hit", item["id"], f"Treffer {item['id']}", "Der bestätigte Treffer ist noch nicht gemeldet." if item["outcome"] else "Zahlungen an diese Person sind angehalten.",
                        due=item["effective_at"], basis="Klärung am selben Tag", source=OWN)
    for order in refunds.without_account(db, today):
        if _add_days(order["effective_at"], ACCOUNT_DAYS) <= today and not deaths.active(db, order["customer_id"]):
            yield _case("credit", order["id"], f"Guthaben zu Vertrag {order['policy_id']}", "Der Kunde hat kein nutzbares Konto genannt.")
    for policy_id, customer_id in refunds.credits(db):
        if deaths.active(db, customer_id):
            yield _case("credit", f"{policy_id}-{customer_id}", f"Guthaben zu Vertrag {policy_id}", "Nach einer Todesfallmeldung klärt eine Person, wem es zusteht.")


def _releases(db, today):
    for item in reasons.listed(db):
        if item["state"] == "proposed":
            yield _case("reason", item["id"], f"Begründung {item['code']}", "Die Rolle legal gibt frei.")
    for gap in reasons.open_gaps(db):
        yield _case("reason", f"gap-{gap['id']}", "Freitext ohne Katalogeintrag", "Eintrag anlegen oder abschließen.")
    for item in reports.waiting(db):
        yield _case("report", item["id"], f"{quarters.parse(item['quarter']).label}, Fassung {item['version']}",
                    "Die Geschäftsleitung gibt den Entwurf frei oder zurück." if item["state"] == "draft" else "Zurückgegeben. Offene Punkte klären und eine neue Fassung erstellen.",
                    href=f"#/reports/{item['id']}")
    current = rulesets.current()
    for code, process in processes.PROCESSES.items():
        state = oversight.standing(db, code, current[code])
        if state != "running" and not (process.trial and state == "unreleased"):  # Mitrechnen ohne Freigabe ist gewollt, nichts wartet darauf
            yield _case("oversight", code, process.title, {"paused": "Angehalten.", "unassessed": "Folgenabschätzung fehlt."}.get(state, "Neue Regel wartet auf Freigabe."))
    for item in sampling.listed(db):
        if not item["outcome"]:
            yield _case("oversight", f"sample-{item['id']}", item["title"], "Eine Stichprobe ist zu prüfen.")


def _governance(db, today):
    """Offene Beschlüsse, fehlende Anzeigen an Behörden und Besetzungen, die nicht mehr passen."""
    items = governance.resolutions(db)
    for item in items:
        if item["state"] == "open":
            yield _case("resolution", item["id"], item["title"], "Zwei Personen der Geschäftsleitung stimmen ab.")
    for item in governance.unreported(items):
        function = FUNCTIONS[item["details"]["function"]]
        yield _case("key-function", item["id"], item["title"], f"Der Wechsel ist noch nicht angezeigt: {function.authority}.", due=clock.business_day(item["decided_at"]),
                    basis=f"{function.notice}: unverzüglich anzeigen", source=LAW)
    for code, problems in governance_store.unfit(db, today):
        yield _case("key-function", f"unfit-{code}", FUNCTIONS[code].title, " ".join(problems))


def _incidents(db, today):
    for item in incidents.open_ones(db):
        duties, title, link = incidents.duties(item), f"{item['number']}: {item['title']}", f"#/incidents/{item['id']}"
        for duty in duties:
            yield _case("incident", f"{item['id']}-{duty.code}", title, f"{duty.label} bis {moment_text(duty.due_at)}.", due=clock.business_day(duty.due_at),
                        basis=duty.basis, source=duty.source, href=link)
        if not duties:
            yield _case("incident", item["id"], title, "Alle Meldungen sind erledigt. Ursache festhalten und abschließen.", href=link)


def _data_protection(db, today):
    from . import privacy_record_store

    for key, reason in privacy_record_store.problems(db):
        yield _case("data-protection", key, "Datenschutz-Nachweise", reason)


def _product_approval(db, today):
    from . import product_approval_store

    for key, title, reason, due in product_approval_store.problems(db, today):
        yield _case("product-approval", key, title, reason, due=due, basis="Eigene Frist für die regelmäßige Überprüfung (§ 23 VAG)" if due else None, source=OWN if due else None)


def _it_operations(db, today):
    from . import it_store  # lädt Fachmodule, die selbst auf den Bestand zugreifen

    for key, title, reason, due, basis in it_store.problems(db, today):
        yield _case("it-operations", key, title, reason, due=due, basis=basis, source=LAW if due else None)


def _external(db, today):
    """Eigene Datenbanken: Ohne ersten Eintrag gibt es keine Datei."""
    with legal_store.reading() as legal:
        if legal:
            for table, thread, label in (("legal_opinion", "v.code", "Gutachten"), ("legal_interpretation", "v.interpretation_id", "Interpretation"),
                                         ("legal_finding", "v.finding_id", "Prüfbefund")):
                column = thread.split(".")[1]
                for row in legal.execute(f"""
                    SELECT v.id, {thread} AS thread FROM {table}_versions v
                    WHERE v.id = (SELECT MAX(id) FROM {table}_versions WHERE {column} = {thread})
                      AND NOT EXISTS (SELECT 1 FROM {table}_decisions d WHERE d.version_id = v.id)
                """).fetchall():
                    page = {"legal_opinion": f"#/legal/gutachten/{row['thread']}", "legal_interpretation": "#/legal/interpretationen",
                            "legal_finding": "#/legal/pruefungen"}[table]
                    yield _case("legal-release", f"{table}-{row['id']}", f"{label} {row['thread']}", "Wartet auf die Freigabe.", href=page)
    for item in experiment_store.overview()["experiments"]:
        if item["state"] == "registered":
            yield _case("experiment", item["id"], item["title"], "Ein Experiment wartet auf die Freigabe.")
    for source in market_store.overview()["sources"]:
        if not source["review"]:
            yield _case("market-source", source["id"], source["name"], "Die Nutzungsbedingungen sind noch nicht geprüft.")


def _erasure(db, today):
    """Ein Löschlauf der Regel, der über der Obergrenze lag, bis es eine neuere Vorschau gibt."""
    row = db.execute("""SELECT r.id FROM erasure_runs r JOIN erasure_run_decisions d ON d.run_id = r.id
        WHERE d.outcome = 'rejected' AND d.recorded_by = ? AND r.id = (SELECT MAX(id) FROM erasure_runs)""", (rule_journal.ACTOR,)).fetchone()
    if row:
        yield _case("erasure", row["id"], f"Löschlauf {row['id']}", "Zu viele Einträge für einen Lauf der Regel. Es wurde nichts gelöscht.")


_COLLECTORS = (_erasure, _identity, _claims, _disputes, _conversations, _recoveries, _bank, _adjustments, _terminations, _disclosures, _injuries, _recourse, _hints, _operations, _releases, _online, _governance, _incidents, _it_operations, _data_protection, _product_approval, _external)


def cases(db, today):
    """Alle offenen Fälle: mit Frist zuerst, die früheste oben."""
    found = [case for collect in _COLLECTORS for case in collect(db, today)]
    for case in found:
        case["overdue"] = bool(case["due_on"] and case["due_on"] < today)
    return sorted(found, key=lambda case: (case["due_on"] is None, case["due_on"] or "", case["kind"], case["key"]))


def _deputies(db):
    return {row["kind"]: row["deputy"] for row in db.execute("SELECT kind, deputy FROM worklist_deputies ORDER BY id")}


def overview(path=None):
    staff = auth.staff_names()
    with closing(open_store(path)) as db:
        today, deputies = clock.today(), _deputies(db)
        reminded = {(row["kind"], row["case_key"], row["due_on"]): row["deputy"] for row in db.execute("SELECT * FROM worklist_reminders")}
        found = cases(db, today)
        for case in found:
            key = (case["kind"], case["key"], case["due_on"])
            case |= {"label": KINDS[case["kind"]].label, "role": KINDS[case["kind"]].role, "reminded": key in reminded, "reminded_to": reminded.get(key)}
        return {"cases": found, "ruleset": VERSION, "staff": staff, "deputies": deputies,
                "kinds": [{"code": code, "label": kind.label, "count": sum(case["kind"] == code for case in found)} for code, kind in KINDS.items()]}


def assign_deputy(kind, deputy, actor, path=None):
    if kind not in KINDS:
        raise UnknownKind("Diese Art von Fall gibt es nicht.")
    if deputy not in auth.staff_names():
        raise ValueError("Die Vertretung braucht ein aktives Konto der internen Steuerung.")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        db.execute("INSERT INTO worklist_deputies (kind, deputy, recorded_by, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?)",
                   (kind, deputy, actor, recorded, clock.business_day(recorded)))
    return overview(path)


def _working_days_left(today, due):
    day, count = date.fromisoformat(today), 0
    while str(day) < due and count <= REMINDER_DAYS:
        day = periods.next_working_day(day + timedelta(days=1))
        count += 1
    return count


def remind(today=None, path=None):
    """Tageslauf: Erinnerung an die Vertretung, je Fall und Frist einmal. Liefert Zahl der geprüften und erinnerten Fälle."""
    today = today or clock.today()
    with closing(open_store(path)) as db:
        if not oversight.may_run(db, processes.WORKLIST, VERSION):
            return 0, 0
        deputies, due = _deputies(db), [case for case in cases(db, today) if case["due_on"] and _working_days_left(today, case["due_on"]) <= REMINDER_DAYS]
        sent = 0
        with db:
            db.execute("BEGIN IMMEDIATE")
            recorded = clock.utc_now()
            for case in due:
                sent += db.execute("""
                    INSERT OR IGNORE INTO worklist_reminders (kind, case_key, due_on, deputy, ruleset, recorded_by, recorded_at, effective_at)
                    VALUES (?, ?, ?, ?, ?, 'system', ?, ?)""", (case["kind"], case["key"], case["due_on"], deputies.get(case["kind"]), VERSION, recorded, today)).rowcount
    return len(due), sent
