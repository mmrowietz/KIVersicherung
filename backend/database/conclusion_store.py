"""Automatischer Abschluss: führt einen Antrag nach Regeln bis zum Vertrag oder zu einem begründeten Ende.

``_step`` führt den nächsten fälligen Schritt in der Transaktion des Aufrufers aus und nennt seinen Vorgang. ``advance``
wiederholt das, bis nichts mehr fällig ist. Ein Fehler lässt die früheren Schritte bestehen, der Tageslauf setzt dort fort.
"""
from contextlib import closing
from datetime import date, timedelta

from . import application_calculations as calculations
from . import clock, settlement
from .application_store import _application_row, _assess_intake, _complete_identity, _issue
from .calculation_history import record_calculation
from .rules_store import _application, _assess, _decision
from .store import open_store
from ..modules.customers import identity, proofs
from ..modules.customers import repository as customers
from ..modules.customers.privacy import erasure_journal, measures
from ..modules.customers.service import birth_dates_conflict
from ..modules.documents import application_letters as letters
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import CONCLUSION
from ..modules.policies.limits import rule_for
from ..modules.products.pricing import price

RULES = proofs.RULES
WAITING = {"identity_review": "identity", "start_confirmation": "start"}  # Stand des Antrags und Art der Anfrage
UNPROVEN = {"code": "Nummer oder Code passen nicht zusammen, oder die Frist ist abgelaufen.",
            "portal": "Dieser Antrag lässt sich Ihrem Konto nicht zuordnen, oder die Frist ist abgelaufen."}


class NotProven(ValueError):
    pass


def _state(db, application_id):
    if db.execute("SELECT 1 FROM issued_policies WHERE application_id = ?", (application_id,)).fetchone():
        return "issued"
    row = db.execute("SELECT outcome FROM application_decisions WHERE application_id = ? ORDER BY id DESC LIMIT 1", (application_id,)).fetchone()
    return None if row is None else "accepted" if row["outcome"] == "eligible" else row["outcome"]


def _decide(db, row, outcome, reason):
    quote = calculations.latest(db, row["id"])["quote"]
    _decision(db, row["id"], row["effective_at"], row["effective_until"], rule_for(quote["product"], quote["version"]), outcome, reason,
              {"ruleset": RULES.version})


def _close(db, inquiry, outcome, recorded, method=None):
    proofs.close(db, inquiry, outcome, method, recorded)
    letters.discard_codes(db, inquiry["id"])


def _assign(db, row, customer_id, outcome, reason):
    identity.record_decision(db, row["id"], customer_id, outcome, reason, row["effective_at"], RULES.version)
    app = _application(row, db)
    return _complete_identity(db, row["id"], customer_id, row["effective_at"], row["effective_until"], app["inputs"], app["quote"],
                              rule_for(app["quote"]["product"], app["quote"]["version"]))


def _identity_step(db, row, inquiry, today, recorded):
    submitted, intake = identity.request_details(db, row["id"])["submitted"], proofs.intake(db, row["id"])
    matches = identity.candidates(db, submitted)
    exact = [customer_id for customer_id, kind in matches.items() if kind == "exact"]
    complete = [customer_id for customer_id, kind in matches.items() if kind in ("exact", "historical")]
    if len(complete) == 1 and exact:  # Inzwischen eindeutig, etwa nach einer Zusammenführung oder einem weiteren Antrag.
        if inquiry:
            _close(db, inquiry, "obsolete", recorded)
        _assign(db, row, exact[0], "automatic_existing", "Eindeutiger aktueller Volltreffer.")
        return "identity_match"
    if inquiry is None and (complete or intake is None or intake["existing_customer"]):
        fitting = proofs.fitting_candidates(db, row["id"], submitted)
        target = fitting[0] if len(fitting) == 1 and proofs.may_send(db, fitting[0]) else None
        code = proofs.new_code() if target else None
        inquiry_id = proofs.ask(db, row["id"], "identity", target, code, today, recorded)
        if target:
            letters.identity_code(db, row["id"], inquiry_id, RULES.deadline(today), code, settlement.recipient(db, target), recorded)
        return "identity_proof_request"
    if inquiry and today <= inquiry["deadline"]:
        return None
    if inquiry:
        _close(db, inquiry, "expired", recorded)
    if complete:
        _decide(db, row, "expired", "Die Angaben zur Person ließen sich nicht bestätigen. "
                                    "Bitte stellen Sie den Antrag mit Ihren aktuellen Angaben neu.")
    else:
        customer_id = customers.create_customer(db, submitted, min(row["effective_at"], today))
        _assign(db, row, customer_id, "automatic_new", "Ähnlicher Kunde vorhanden, ein Nachweis liegt nicht vor.")
    return "identity_proof_expiry"


def _blocked(db, row):
    """Grund, aus dem zu diesem Kunden kein Vertrag entsteht. Das Schreiben dazu ruht, solange die Sperre gilt."""
    try:
        measures.require_open(db, row["customer_id"])
    except ValueError as error:
        return str(error)
    current = identity.version_at(db, identity.canonical(db, row["customer_id"]))
    if current and birth_dates_conflict(current["birth_date"], calculations.latest(db, row["id"])["inputs"].get("birth_date")):
        return "Das Geburtsdatum wurde seit dem Antrag berichtigt. Bitte stellen Sie einen neuen Antrag."
    return None


def _accepted_step(db, row, today, recorded, by_staff):
    problem = _blocked(db, row)
    if problem:
        _decide(db, row, "rejected", problem)
        return "application_rejection"
    # Altanträge werden nicht still zu Verträgen. Neue Anträge und bestätigte Altanträge kennen ihren Beginn.
    known = by_staff or proofs.intake(db, row["id"]) or proofs.was_confirmed(db, row["id"])
    if row["effective_at"] < today or not known:
        recipient, code = settlement.recipient(db, row["customer_id"]), proofs.new_code()
        inquiry_id = proofs.ask(db, row["id"], "start", recipient["id"], code, today, recorded)
        letters.start_code(db, row["id"], inquiry_id, RULES.deadline(today), code, recipient, recorded)
        _decide(db, row, "start_confirmation", "Der Kunde muss den Beginn bestätigen.")
        return "start_confirmation_request"
    result, _ = _issue(db, row["id"])
    return "contract_issue" if result else "application_rejection"


def _refusal_step(db, row, state, recorded):
    if letters.has_refusal(db, row["id"]) or state == "rejected" and not proofs.intake(db, row["id"]):
        return None  # Früher abgelehnte Anträge erhalten kein nachträgliches Schreiben.
    if row["customer_id"]:
        if measures.portal_locked(db, row["customer_id"]):
            return None
        recipient = settlement.recipient(db, row["customer_id"])
    else:
        recipient = identity.request_details(db, row["id"])["submitted"]
    reason = db.execute("SELECT reason FROM application_decisions WHERE application_id = ? ORDER BY id DESC LIMIT 1", (row["id"],)).fetchone()[0]
    letters.refusal(db, row["id"], reason, recipient, recorded)
    return "application_refusal"


def _step(db, application_id, today, recorded, by_staff=False):
    if erasure_journal.application_erased(db, application_id):
        return None
    row, state = _application_row(db, application_id), _state(db, application_id)
    inquiry = proofs.open_inquiry(db, application_id)
    if inquiry and WAITING.get(state) != inquiry["kind"]:
        _close(db, inquiry, "obsolete", recorded)
        return "inquiry_closure"
    if state == "submitted":  # Der Ablauf war beim Eingang angehalten.
        app, submitted = _application(row, db), identity.request_details(db, application_id)["submitted"]
        _assess_intake(db, application_id, submitted, identity.candidates(db, submitted), row["effective_at"], row["effective_until"], app["inputs"], app["quote"],
                       rule_for(app["quote"]["product"], app["quote"]["version"]))
        return "application_assessment"
    if state == "identity_review":
        return _identity_step(db, row, inquiry, today, recorded)
    if state == "accepted":
        return _accepted_step(db, row, today, recorded, by_staff)
    if state == "start_confirmation" and today > inquiry["deadline"]:
        _close(db, inquiry, "expired", recorded)
        _decide(db, row, "expired", "Der Beginn wurde nicht rechtzeitig bestätigt.")
        return "start_confirmation_expiry"
    if state in ("rejected", "expired"):
        return _refusal_step(db, row, state, recorded)
    return None


def reassess(db, application_id, reason, today, recorded):
    """Prüft einen abgelehnten Antrag nach einem Einspruch erneut nach den geltenden Regeln und führt ihn fort. Liefert den neuen Stand."""
    row = _application_row(db, application_id)
    if _state(db, application_id) != "rejected":
        raise ValueError("Der Antrag ist nicht mehr abgelehnt.")
    if not row["customer_id"]:
        raise ValueError("Der Antrag gehört noch keinem Kunden.")
    problem = _blocked(db, row)
    app = _application(row, db)
    _, outcome, message, _ = _assess(db, row["customer_id"], app["quote"], app["inputs"], row["effective_at"], row["effective_until"])
    if problem or outcome != "accepted":
        raise ValueError(f"Der Antrag lässt sich nach den Regeln nicht annehmen: {problem or message}")
    _decide(db, row, "accepted", reason)
    while _step(db, application_id, today, recorded):
        pass
    if _state(db, application_id) not in ("issued", "start_confirmation"):
        raise ValueError("Der Antrag lässt sich nicht fortführen.")
    return _state(db, application_id)


def advance_once(application_id, path=None, *, by_staff=False):
    """Der nächste fällige Schritt in eigener Transaktion. ``by_staff``: Mitarbeitende haben den Altantrag geprüft."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not by_staff and not oversight.may_run(db, CONCLUSION, RULES.version):
            return None  # Der Antrag bleibt offen, bis der Ablauf weiterläuft oder eine Person ihn abschließt.
        recorded = clock.utc_now()
        return _step(db, application_id, clock.business_day(recorded), recorded, by_staff)


def advance(application_id, path=None, *, by_staff=False):
    """Führt alle fälligen Schritte aus und nennt ihre Vorgänge."""
    return list(iter(lambda: advance_once(application_id, path, by_staff=by_staff), None))


def application_status(application_id, path=None):
    with closing(open_store(path)) as db:
        row = _application_row(db, application_id)
        policy = db.execute("SELECT id FROM issued_policies WHERE application_id = ?", (application_id,)).fetchone()
        decision = db.execute("SELECT reason FROM application_decisions WHERE application_id = ? ORDER BY id DESC LIMIT 1", (application_id,)).fetchone()
        return {"application_id": application_id, "customer_id": row["customer_id"], "status": _state(db, application_id) or "legacy",
                "reason": decision and decision["reason"], "effective_at": row["effective_at"], "policy_id": policy and policy["id"]}


def conclude(application_id, path=None, *, by_staff=False):
    """Schließt einen gespeicherten Antrag ab. Scheitert ein Schritt technisch, bleibt der Antrag für den Tageslauf offen."""
    try:
        advance(application_id, path, by_staff=by_staff)
    except Exception as error:
        print(f"Antrag {application_id}: {type(error).__name__}, Abschluss wird wiederholt.")
    return application_status(application_id, path)


def issue_by_staff(application_id, path=None):
    """Einzelfall in der internen Steuerung. Es gelten dieselben Regeln, nur die Anfrage zu Altanträgen entfällt."""
    with closing(open_store(path)) as db:
        state = _state(db, _application_row(db, application_id)["id"])
    if state not in ("accepted", "submitted"):
        raise ValueError({"issued": "Für diesen Antrag wurde bereits eine Police erstellt.", None: "Die Kundenidentität muss zuerst geklärt werden.",
                          "identity_review": "Die Kundenidentität muss zuerst geklärt werden.",
                          "start_confirmation": "Der Kunde muss zuerst den Beginn bestätigen."}.get(state, "Der Antrag ist beendet."))
    advance(application_id, path, by_staff=True)
    result = application_status(application_id, path)
    if result["status"] == "rejected":
        raise ValueError(result["reason"])
    return result


def _new_start(db, row, inquiry, today, confirmed):
    """Beginn, Eingaben und Beitrag des Vertrags und ob der Kunde ihnen noch zustimmen muss."""
    calculation = calculations.latest(db, row["id"])
    inputs, quote, start = calculation["inputs"], calculation["quote"], row["effective_at"]
    if start < today:
        start = str(date.fromisoformat(today) + timedelta(days=1))
        if row["effective_until"] and row["effective_until"] <= start:
            raise ValueError("Der beantragte Zeitraum ist abgelaufen. Bitte stellen Sie einen neuen Antrag.")
        if inputs.get("birth_date"):  # Altanträge ohne Geburtsdatum behalten ihren Beitrag.
            inputs, quote = price(quote["product"], quote["version"], inputs, start)
    return start, inputs, quote, (start != row["effective_at"] or inquiry["kind"] == "start") and confirmed != start


def _prove(db, row, inquiry, customer_id, method, confirmed, today, recorded):
    """Liefert eine Rückfrage zum Beginn oder ``None``, wenn der Nachweis gespeichert ist."""
    start, inputs, quote, ask = _new_start(db, row, inquiry, today, confirmed)
    if ask:
        record_calculation(inputs, quote)
        return {"status": "confirm_start", "effective_at": start, **{key: quote[key] for key in ("premium", "currency", "period")},
                "message": "Bitte bestätigen Sie Beginn und Beitrag."}
    _close(db, inquiry, "proven", recorded, method)
    if start != row["effective_at"]:
        calculation_id = calculations.insert(db, row["id"], recorded, start, inputs, quote, row["effective_until"])
        db.execute("""
            INSERT INTO application_start_changes (application_id, inquiry_id, calculation_id, previous_start, new_start, recorded_at, effective_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (row["id"], inquiry["id"], calculation_id, row["effective_at"], start, recorded, today))
        db.execute("UPDATE applications SET effective_at = ?, business_valid_from = ? WHERE id = ?", (start, start, row["id"]))
        row = _application_row(db, row["id"])
    if inquiry["kind"] == "identity":
        _assign(db, row, customer_id, "proven_existing", "Der Kunde hat sich "
                + ("im Portal angemeldet." if method == "portal" else "mit dem Code an seine gespeicherte Anschrift ausgewiesen."))
    else:
        rule, outcome, reason, details = _assess(db, row["customer_id"], quote, inputs, start, row["effective_until"])
        _decision(db, row["id"], start, row["effective_until"], rule, outcome, reason, details)
    return None


def _confirm(reference, method, customer_of, effective_at, path):
    """Unbekannte Nummer, falscher Code und abgelaufene Frist ergeben dieselbe Antwort."""
    confirmed = clock.effective_date(effective_at) if effective_at is not None else None
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        row = db.execute("SELECT * FROM applications WHERE id = ?", (reference,)).fetchone() if isinstance(reference, str) else None
        inquiry = proofs.open_inquiry(db, reference) if row else None
        customer_id = None
        if inquiry and today <= inquiry["deadline"] and WAITING.get(_state(db, reference)) == inquiry["kind"]:
            customer_id = customer_of(db, row, inquiry, recorded)
        question = _prove(db, row, inquiry, customer_id, method, confirmed, today, recorded) if customer_id else None
    if customer_id is None:  # Erst nach der Transaktion, damit der Fehlversuch gespeichert ist.
        raise NotProven(UNPROVEN[method])
    return question or conclude(reference, path)


def confirm_by_code(reference, code, effective_at=None, path=None):
    if not isinstance(code, str) or not 0 < len(code) <= 40:
        raise NotProven(UNPROVEN["code"])

    def customer_of(db, row, inquiry, recorded):
        if not proofs.check_code(db, inquiry, code, recorded):
            return None
        customer_id = identity.canonical(db, inquiry["customer_id"])
        return None if measures.portal_locked(db, customer_id) else customer_id
    return _confirm(reference, "code", customer_of, effective_at, path)


def confirm_by_account(reference, customer_id, effective_at=None, path=None):
    """Das angemeldete Konto ersetzt den Code."""
    def customer_of(db, row, inquiry, recorded):
        own = identity.canonical(db, customer_id)
        if inquiry["kind"] == "start":
            return own if identity.canonical(db, row["customer_id"]) == own else None
        return own if own in proofs.fitting_candidates(db, row["id"], identity.request_details(db, row["id"])["submitted"]) else None
    return _confirm(reference, "portal", customer_of, effective_at, path)


def application_letters(application_id, path=None):
    with closing(open_store(path)) as db:
        _application_row(db, application_id)
        return letters.of_application(db, application_id)


def open_applications(db):
    """Anträge ohne Vertrag, bei denen heute ein Schritt fällig sein kann."""
    return [row[0] for row in db.execute("""
        SELECT a.id FROM applications a
        LEFT JOIN application_decisions d ON d.id = (SELECT MAX(id) FROM application_decisions WHERE application_id = a.id)
        LEFT JOIN issued_policies p ON p.application_id = a.id
        WHERE p.id IS NULL AND (d.outcome IN ('submitted', 'identity_review', 'accepted', 'eligible', 'start_confirmation')
                OR (d.outcome = 'expired' OR d.outcome = 'rejected' AND EXISTS (SELECT 1 FROM application_intakes n WHERE n.application_id = a.id))
                    AND NOT EXISTS (SELECT 1 FROM application_letters l WHERE l.application_id = a.id AND l.kind = 'refusal'))
           OR EXISTS (SELECT 1 FROM application_inquiries i WHERE i.application_id = a.id
                      AND NOT EXISTS (SELECT 1 FROM application_inquiry_results r WHERE r.inquiry_id = i.id))
        ORDER BY a.recorded_at, a.id
    """)]
