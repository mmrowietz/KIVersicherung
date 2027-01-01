"""Falsche Angaben im Antrag, Gefahrerhöhung und Wegfall des Risikos, siehe docs/vertrag/anzeigepflicht.md."""
import hashlib
from contextlib import closing
from dataclasses import asdict
from datetime import date

from . import clock, consequences, settlement
from .cancellation_journal import current_cancellation
from .clock import effective_date
from .policy_store import _check_own_period, agree_to_end, open_cancellation, require_living_holder
from .rules_store import _reference_calculation, _termination_request
from .store import open_store
from .termination_store import active_on, contract_terms
from ..modules.customers import identity
from ..modules.disclosure import journal, letters, risk_end, rules
from ..modules.documents import service as documents
from ..modules.policies import endorsements, holders, renewals, tariffs
from ..modules.policies.periods import year_end_from
from ..modules.products.age import age_on, parse_birth_date

TERMINATION = {(rules.STATEMENT, rules.RESCIND): "disclosure_rescission", (rules.STATEMENT, rules.CONTEST): "disclosure_contest",
               (rules.STATEMENT, rules.NOTICE): "disclosure_termination", (rules.INCREASE, rules.NOTICE): "risk_increase_termination",
               (rules.INCREASE, rules.NOW): "risk_increase_termination"}


class UnknownCase(LookupError):
    pass


def _text(value, label, *, required=True):
    if value is not None and not isinstance(value, str):
        raise ValueError(f"{label} muss ein Text sein.")
    value = (value or "").strip()
    if required and not value:
        raise ValueError(f"{label} wird benötigt.")
    if len(value) > rules.MAX_TEXT:
        raise ValueError(f"{label} darf höchstens {rules.MAX_TEXT} Zeichen enthalten.")
    return value


def _actual(kind, values):
    """Geprüfte richtige Angaben: entweder das Geburtsdatum oder der Haushalt, weil beides getrennt berechnet wird."""
    if not isinstance(values, dict) or not values or not (set(values) == {"birth_date"} and kind == rules.STATEMENT or set(values) <= set(rules.INCREASE_FIELDS)):
        raise ValueError("Ein Fall betrifft entweder das Geburtsdatum im Antrag oder Familienstand und Kinderzahl.")
    if "birth_date" in values:
        parse_birth_date(values["birth_date"])
    if "family" in values and values["family"] not in ("Single", "Couple"):
        raise ValueError("Ungültiger Familienstand.")
    if "children" in values and (type(values["children"]) is not int or not 0 <= values["children"] <= 10):
        raise ValueError("Ungültige Kinderzahl.")
    return values


def _issue(db, policy_id):
    row = db.execute("SELECT effective_at, recorded_at FROM policy_versions WHERE policy_id = ? AND change_key = 'issue' ORDER BY id LIMIT 1", (policy_id,)).fetchone()
    if row is None:
        raise ValueError("Police nicht gefunden.")
    return row["effective_at"], clock.business_day(row["recorded_at"])


def _premium(version, inputs, adjustments):
    try:
        result = tariffs.price(version, inputs, adjustments)
    except ValueError:  # Der Tarif bietet für diese Merkmale keinen Beitrag.
        return None, None
    return result["premium"], result["currency"]


def _examine(db, policy_id, day, actual, concluded_on, notified):
    """Bisherige Angaben und Feststellung mit Tarif und Annahmeregeln, die an ``day`` galten."""
    version, state = tariffs.at(db, policy_id, day), endorsements.state_at(db, policy_id, day)[0]
    stated = {field: endorsements.used_birth_date(db, policy_id, day) if field == "birth_date" else state["risk_" + field] for field in actual}
    actual = {field: value for field, value in actual.items() if stated[field] != value}
    if not actual:
        raise ValueError("Diese Angaben stehen schon so im Vertrag.")
    before = {field: state["risk_" + field] for field in endorsements.RISK}
    after = {**before, **({"age": age_on(actual["birth_date"], day)} if "birth_date" in actual else actual)}
    outcome, reason, _ = version.acceptance_rules.evaluate(after)
    adjustments = state.get("premium_adjustments", ())
    (old, currency), (new, _) = _premium(version, before, adjustments), _premium(version, after, adjustments)
    return {field: stated[field] for field in actual}, actual, rules.Finding(
        concluded_on, notified, outcome == "accepted" and new is not None, reason, old, new, currency)


def open_case(policy_id, data, actor, path=None):
    """Legt einen Fall an. Die Regel schließt ihn sofort, wenn kein Recht besteht, sonst geht die Anhörung an den Kunden."""
    if not isinstance(data, dict) or set(data) != {"kind", "cause", "actual", "occurred_on", "known_on", "evidence", "deception"}:
        raise ValueError("Die Angaben sind unvollständig oder enthalten unbekannte Felder.")
    kind, cause = data["kind"], data["cause"] or None
    if kind not in tuple(rules.KINDS) or (cause not in tuple(rules.CAUSES) if kind == rules.INCREASE else cause is not None):
        raise ValueError("Bitte die Art des Falls wählen, bei einer Gefahrerhöhung auch ihre Ursache.")
    actual, evidence = _actual(kind, data["actual"]), _text(data["evidence"], "Die Quelle der Kenntnis")
    deception = _text(data["deception"], "Der Hinweis auf Arglist", required=False) or None
    if deception and kind != rules.STATEMENT:
        raise ValueError("Arglist kommt nur bei Angaben im Antrag in Betracht.")
    known_on = effective_date(data["known_on"])
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        start, concluded_on = _issue(db, policy_id)
        require_living_holder(db, policy_id)
        held = holders.tenure_at(holders.tenures(db, policy_id), today)
        if kind == rules.STATEMENT:
            if held["from"] > start:
                raise ValueError("Die Angaben im Antrag stammen von einem früheren Versicherungsnehmer. Dieser Fall ist nicht vorgesehen.")
            day = occurred_on = start
        else:
            day = occurred_on = effective_date(data["occurred_on"])
            if occurred_on < held["from"] or not active_on(db, policy_id, occurred_on):
                raise ValueError("An diesem Tag bestand kein Vertrag mit dem heutigen Versicherungsnehmer.")
        if known_on > today or kind == rules.INCREASE and known_on < occurred_on:
            raise ValueError("Der Tag der Kenntnis liegt nach heute oder vor der Erhöhung.")
        if any(case["kind"] == kind for case in journal.open_ones(db, today, policy_id)):
            raise ValueError("Zu diesem Vertrag ist schon ein solcher Fall offen.")
        application_id = db.execute("SELECT application_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]
        stated, actual, finding = _examine(db, policy_id, day, actual, concluded_on, journal.notified(db, application_id))
        case_id = journal.open_case(db, {
            "policy_id": policy_id, "customer_id": held["customer_id"], "kind": kind, "cause": cause, "stated": stated, "actual": actual, "occurred_on": occurred_on,
            "known_on": known_on, "evidence": evidence, "deception": deception, "due_on": rules.due_on(known_on)}, finding, actor, recorded)
        problem = rules.obstacle(kind, known_on, finding, deception)
        until = None if problem else rules.answer_until(rules.deadlines(kind, known_on, finding, deception), today)
        if until:
            case = journal.find(db, case_id, today)
            document_id = documents.create_disclosure_document(db, policy_id, "disclosure", *letters.hearing(case, until), settlement.holder(db, policy_id), recorded)
            journal.add(db, "disclosure_hearings", {"case_id": case_id, "document_id": document_id, "answer_until": until}, "system", recorded)
        else:
            _close(db, case_id, "no_right" if problem else "expired",
                   problem or "Bis zum Ablauf der Frist bleibt keine Zeit, den Kunden anzuhören und zu entscheiden.", "system", recorded)
        return _details(db, case_id, today)


def _close(db, case_id, outcome, reason, actor, recorded, **values):
    return journal.add(db, "disclosure_results", {"case_id": case_id, "outcome": outcome, "reason": reason, **values}, actor, recorded)


def _find(db, case_id, today, customer_id=None):
    case = journal.find(db, case_id, today)
    if case is None or customer_id is not None and not holders.same(db, case["customer_id"], customer_id):
        raise UnknownCase("Fall nicht gefunden.")
    return case


def _require_open(case):
    if case["state"] == "closed":
        raise ValueError("Dieser Fall ist abgeschlossen.")


def answer(case_id, position, content, actor, path=None, *, customer_id=None):
    """Stellungnahme des Kunden, im Portal oder von Mitarbeitenden aus einem Schreiben erfasst. Jede Fassung bleibt gespeichert."""
    if position not in tuple(rules.POSITIONS):
        raise ValueError("Bitte angeben, ob die Feststellung stimmt.")
    content = _text(content, "Die Stellungnahme", required=position == "disputed")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        case = _find(db, case_id, today, customer_id)
        _require_open(case)
        journal.add(db, "disclosure_answers", {"case_id": case_id, "channel": "internal" if customer_id is None else "customer", "position": position,
                                               "content": content}, actor, recorded)
        return _own(_find(db, case_id, today)) if customer_id is not None else _details(db, case_id, today)


def decide(case_id, fault, measure, reason, actor, path=None):
    """Bewertung des Verschuldens und gewählte Folge. Braucht sie die Schriftform, wirkt sie erst mit dem unterschriebenen Schreiben."""
    reason = _text(reason, "Die Begründung")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        case = _find(db, case_id, today)
        _require_open(case)
        if case["state"] == "hearing":
            raise ValueError(f"Der Kunde kann noch bis zum {case['hearing']['answer_until']} Stellung nehmen.")
        if fault not in rules.faults(case["kind"]):
            raise ValueError("Bitte das Verschulden bewerten.")
        option = next((item for item in _options(case, fault, today) if item.measure == measure), None)
        if option is None:
            raise ValueError("Diese Folge ist bei dieser Bewertung nicht oder nicht mehr zulässig.")
        decision_id = journal.add(db, "disclosure_decisions", {
            "case_id": case_id, "fault": fault, "measure": measure, "basis": option.basis, "written": int(option.written), "retroactive": int(option.retroactive),
            "act_until": option.act_until, "reason": reason, "ruleset": rules.VERSION}, actor, recorded)
        case = _find(db, case_id, today)
        if option.written:
            _preview(db, case, recorded)  # Lässt sich die Folge nicht ausführen, entsteht auch keine Entscheidung.
        else:
            _finish(db, case, decision_id, actor, recorded)
        return _details(db, case_id, today)


def sign(case_id, fingerprint, actor, path=None):
    """Bestätigt Unterschrift und Versand des gezeigten Schreibens. Erst damit wirkt die Entscheidung auf den Vertrag (§ 21 Abs. 1 VVG, § 126 BGB)."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        case = _find(db, case_id, today)
        if case["state"] != "signature":
            raise ValueError("Zu diesem Fall ist kein Schreiben zu unterschreiben.")
        if today > case["decision"]["act_until"]:
            raise ValueError("Das Schreiben kann nicht mehr rechtzeitig zugehen. Das Recht ist abgelaufen.")
        if _finish(db, case, case["decision"]["id"], actor, recorded)["sha256"] != fingerprint:
            raise ValueError("Das Schreiben hat sich geändert, etwa weil ein neuer Tag begonnen hat. Bitte neu laden und das neue Schreiben unterschreiben.")
        return _details(db, case_id, today)


def _options(case, fault, today):
    return rules.options(case["kind"], case["cause"], case["known_on"], case["finding"], fault, today)


def _premium_on(db, policy_id, day):
    return tariffs.calculation(db, endorsements.state_at(db, policy_id, day)[0])["quote"]["premium"]


def _period_start(db, policy_id, start, today):
    """Beginn des laufenden Versicherungsjahres."""
    begin, day = date.fromisoformat(start), date.fromisoformat(today)
    terms = [date.fromisoformat(item) for item in renewals.term_starts(db, policy_id)]
    while (following := year_end_from(begin, begin, terms)) <= day:
        begin = following
    return str(begin)


def _letter(title, lines):
    return {"title": title, "lines": lines, "sha256": hashlib.sha256("\n".join([title, *lines]).encode()).hexdigest()}


def _adjust(db, case, chosen, actor, recorded, today):
    policy_id, values = case["policy_id"], case["actual"]
    start = _issue(db, policy_id)[0]
    effective = case["occurred_on"] if case["kind"] == rules.INCREASE else start if chosen["retroactive"] else _period_start(db, policy_id, start, today)
    shown, written = max(today, effective), {}
    before = _premium_on(db, policy_id, shown)
    version_id = None
    if "birth_date" in values and identity.version_at(db, case["customer_id"])["birth_date"] != values["birth_date"]:
        version_id = identity.correct_birth_date(db, case["customer_id"], values["birth_date"], f"Fall {case['id']}: falsche Angabe im Antrag", actor)

    def compose(connection):
        after = _premium_on(connection, policy_id, shown)
        written["until"] = rules.terminable_until(today) if rules.may_terminate(before, after) else None
        written["letter"] = _letter(*letters.decision(case, chosen, case["answers"], day=None, effective=effective, premiums=(before, after), terminable_until=written["until"]))
        return "disclosure", written["letter"]["title"], written["letter"]["lines"]
    event = tariffs.at(db, policy_id, effective).business_events.resolve("disclosure_adjustment", "insurer", "change")
    change = {"values": values, "reason": f"Fall {case['id']}: richtige Angabe", "customer_version_id": version_id, "compose": compose}
    consequences.apply(db, event, consequences.Context(policy_id, recorded, {"effective_at": effective}, change=change))
    return written["letter"], {"contract_day": effective, "change_id": change["result"]["change_id"], "document_id": change["document_id"],
                               "terminable_until": written["until"]}


def _terminate(db, case, chosen, actor, recorded, today):
    policy_id = case["policy_id"]
    start, snapshot, catalog = contract_terms(db, policy_id)
    day = max(start, rules.contract_day(chosen["measure"], today))
    if not active_on(db, policy_id, day):
        raise ValueError("Der Vertrag endet schon vorher. Bitte „Keine Folgen“ wählen.")
    event = catalog.resolve(TERMINATION[case["kind"], chosen["measure"]], "insurer")
    _, customer_id, previous = open_cancellation(db, policy_id, day)
    application_id = db.execute("SELECT application_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]
    request_id = _termination_request(db, application_id, policy_id, event.code, recorded, day, chosen["act_until"], rules.VERSION, "accepted",
                                      "Kunde angehört, Verschulden bewertet, Frist gewahrt.", event, catalog, actor)
    letter = _letter(*letters.decision(case, chosen, case["answers"], day=day))
    change = {"compose": lambda connection: ("cancellation", letter["title"], letter["lines"])}
    consequences.apply(db, event, consequences.Context(policy_id, recorded, dict(
        _reference_calculation(db, snapshot), customer_id=customer_id, status="cancelled", effective_at=day, recorded_at=recorded, cancellation_reason=event.label,
        cancellation_reason_code=event.code, reason_catalog_version=catalog.version, termination_ruleset=rules.VERSION, cancelled_by="insurer"), previous, change=change))
    return letter, {"contract_day": day, "request_id": request_id, "document_id": change["document_id"]}


def _finish(db, case, decision_id, actor, recorded):
    """Führt die Entscheidung aus und schließt den Fall. Liefert das Schreiben."""
    chosen, today = case["decision"], clock.business_day(recorded)
    if chosen["measure"] == rules.WAIVE:
        letter = _letter(*letters.waived())
        values = {"document_id": documents.create_disclosure_document(db, case["policy_id"], "disclosure", letter["title"], letter["lines"],
                                                                      settlement.holder(db, case["policy_id"]), recorded)}
    else:
        letter, values = (_adjust if chosen["measure"] == rules.ADJUST else _terminate)(db, case, chosen, actor, recorded, today)
    _close(db, case["id"], rules.RESULT_OF[chosen["measure"]], rules.MEASURES[chosen["measure"]], actor, recorded, decision_id=decision_id, **values)
    return letter


def _preview(db, case, recorded):
    """Schreiben, wie es heute hinausginge. Die Ausführung wird zurückgerollt, damit Anzeige und Ausführung dieselbe Rechnung verwenden."""
    db.execute("SAVEPOINT disclosure_preview")
    try:
        return _finish(db, case, case["decision"]["id"], case["decision"]["recorded_by"], recorded)
    finally:
        db.execute("ROLLBACK TO disclosure_preview")
        db.execute("RELEASE disclosure_preview")


def _details(db, case_id, today):
    case = _find(db, case_id, today)
    holder = settlement.recipient(db, case["customer_id"])
    result = dict(_described(case), customer_name=f"{holder['first_name']} {holder['last_name']}", options=[], letter=None, letter_problem=None)
    if case["state"] in ("decision", "signature"):
        result["options"] = [{"fault": fault, "label": label, "measures": [dict(asdict(item), label=rules.MEASURES[item.measure]) for item in _options(case, fault, today)]}
                             for fault, label in rules.faults(case["kind"]).items()]
    if case["state"] == "signature":
        if today > case["decision"]["act_until"]:
            result["letter_problem"] = "Das Recht ist abgelaufen. Der nächste Tageslauf schließt den Fall."
        else:
            try:
                result["letter"] = _preview(db, case, clock.utc_now())
            except ValueError as error:
                result["letter_problem"] = str(error)
    return result


def _described(case):
    finding = case["finding"]
    return {**{key: case[key] for key in ("id", "policy_id", "kind", "cause", "stated", "actual", "occurred_on", "known_on", "evidence", "deception", "due_on", "state",
                                          "act_until", "last_day", "hearing", "answers", "decisions", "result", "recorded_by", "recorded_at", "ruleset")},
            "finding": dict(asdict(finding), increase=None if finding.increase is None else str(round(finding.increase, 1))),
            "kind_label": rules.KINDS[case["kind"]], "state_label": journal.STATES[case["state"]],
            "outcome_label": case["result"] and rules.OUTCOMES[case["result"]["outcome"]]}


def details(case_id, path=None):
    with closing(open_store(path)) as db:
        try:
            return _details(db, case_id, clock.today())
        finally:
            db.rollback()


def overview(path=None):
    with closing(open_store(path)) as db:
        today = clock.today()
        return {"cases": [_described(case) for case in journal.listed(db, today)], "ruleset": rules.VERSION, "kinds": rules.KINDS, "causes": rules.CAUSES,
                "fields": rules.FIELDS, "faults": rules.FAULTS, "measures": rules.MEASURES, "positions": rules.POSITIONS, "max_text": rules.MAX_TEXT}


def _own(case):
    """Was der Kunde sieht: Umstände, Fristen und Ergebnis, nicht die Hinweise auf Arglist und nicht, wer entschieden hat."""
    finding = case["finding"]
    return {**{key: case[key] for key in ("id", "policy_id", "kind", "stated", "actual", "occurred_on", "known_on", "evidence")}, "kind_label": rules.KINDS[case["kind"]],
            "open": case["state"] != "closed", "answer_until": case["hearing"] and case["hearing"]["answer_until"],
            "insurable": finding.insurable, "premium_before": finding.premium_before, "premium_after": finding.premium_after, "currency": finding.currency,
            "answers": [{key: item[key] for key in ("channel", "position", "content", "effective_at")} for item in case["answers"]],
            "outcome_label": case["result"] and rules.OUTCOMES[case["result"]["outcome"]]}


def own_cases(policy_id, customer_id, path=None):
    """Fälle mit Anhörung zu diesem Vertrag aus der Zeit dieses Kunden. Ohne Anhörung hat der Fall keine Folge für ihn."""
    with closing(open_store(path)) as db:
        today = clock.today()
        return {"cases": [_own(case) for case in journal.listed(db, today, policy_id) if case["hearing"] and holders.same(db, case["customer_id"], customer_id)],
                "reasons": risk_end.REASONS, "positions": rules.POSITIONS, "max_text": rules.MAX_TEXT}


def _end(db, policy_id, code, day, deadline, recorded, actor, reason, customer_id):
    cancellation = current_cancellation(db, policy_id)
    if cancellation and cancellation["effective_at"] <= day:
        raise ValueError("Das Vertragsende steht bereits fest.")
    _check_own_period(db, policy_id, customer_id, day, ending=True)
    return agree_to_end(db, policy_id, code, day, deadline, recorded, actor, reason)


def terminate_after_adjustment(policy_id, actor, path=None, *, customer_id=None):
    """Kündigung ohne Frist, nachdem eine Anpassung den Beitrag um mehr als 10 Prozent erhöht hat (§ 19 Abs. 6, § 25 Abs. 2 VVG)."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        right = journal.termination_right(db, policy_id, today)
        if right is None:
            raise ValueError("Für diesen Vertrag besteht kein Kündigungsrecht nach einer Anpassung.")
        day = risk_end.first_day(_issue(db, policy_id)[0], today)
        return _end(db, policy_id, "customer_after_disclosure", day, right["terminable_until"], recorded, actor,
                    "Die Anpassung erhöht den Beitrag um mehr als 10 Prozent, die Frist ab der Mitteilung ist eingehalten.", customer_id)


def report_risk_end(policy_id, kind, facts, actor, path=None, *, customer_id=None):
    """Meldung, dass das Risiko weggefallen ist oder doppelt versichert war. Eine Regel entscheidet sofort, auch eine Ablehnung wird gespeichert."""
    facts = risk_end.normalize(kind, facts)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        start, concluded_on = _issue(db, policy_id)
        day, reason = risk_end.assess(kind, facts, concluded_on, start, today)
        holder_id = holders.holder_at(db, policy_id, today)
        if day:
            _end(db, policy_id, kind, day, risk_end.received_by(day), recorded, actor, reason, customer_id)
        else:
            _check_own_period(db, policy_id, customer_id, today if today >= start else start)
            _, _, catalog = contract_terms(db, policy_id)
            event, earliest = catalog.resolve(kind, "customer"), risk_end.first_day(start, today)
            application_id = db.execute("SELECT application_id FROM issued_policies WHERE id = ?", (policy_id,)).fetchone()[0]
            _termination_request(db, application_id, policy_id, kind, recorded, earliest, risk_end.received_by(earliest), risk_end.VERSION, "rejected", reason, event,
                                 catalog, actor)
        request_id = db.execute("SELECT request_id FROM change_reviews WHERE policy_id = ? AND change_code = ? AND recorded_at = ?", (policy_id, kind, recorded)).fetchone()[0]
        outcome = "accepted" if day else "rejected"
        journal.add(db, "risk_end_reports", {"policy_id": policy_id, "customer_id": holder_id, "kind": kind, "channel": "internal" if customer_id is None else "customer",
                                             "facts": journal.encode(facts), "outcome": outcome, "reason": reason, "contract_day": day, "request_id": request_id,
                                             "ruleset": risk_end.VERSION}, actor, recorded)
        return {"outcome": outcome, "reason": reason, "contract_day": day}


def supervise(today=None, path=None):
    """Schließt Fälle, deren letztes Recht abgelaufen ist. Ergebnis wie bei allen Läufen: geprüft, geschlossen, fehlgeschlagen."""
    today = today or clock.today()
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        cases = journal.open_ones(db, today)
        expired = [case for case in cases if today > case["last_day"]]
        for case in expired:
            _close(db, case["id"], "expired", f"Bis zum {case['last_day']} ist keine Erklärung hinausgegangen. Die Rechte sind erloschen (§§ 21, 24 VVG, § 124 BGB).",
                   "system", clock.utc_now())
        return len(cases), len(expired), 0


def waiting(db, today):
    """Was im Arbeitskorb steht: Fälle mit dem letzten Tag für eine Erklärung. Während der Anhörung wartet niemand."""
    for case in journal.open_ones(db, today):
        if case["state"] != "hearing":
            yield case, ("Das Schreiben ist zu unterschreiben und abzusenden." if case["state"] == "signature" else
                         "Der Kunde hat geantwortet. Eine Person bewertet das Verschulden." if case["answers"] else
                         "Der Kunde hat nicht geantwortet. Eine Person bewertet das Verschulden.")
