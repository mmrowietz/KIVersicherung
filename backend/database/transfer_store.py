"""Übertragung eines Vertrags: Einladung, Zustimmung, Rückzug und Ausführung.

Vor der Ausführung ändert sich am Vertrag nichts. Beitrag und Annahme prüft ein Probelauf derselben Folgen, die auch der echte Wechsel
ausführt. Er wird immer zurückgenommen.
"""
import json
from contextlib import closing
from datetime import date, timedelta
from uuid import uuid4

from . import clock, consequences, holder_store, information_store, settlement
from .policy_store import require_living_holder
from .store import open_store
from ..auth.one_time_codes import digest, matches, new_code, new_salt
from ..modules.billing import installments, payments
from ..modules.customers import death_intake, deaths, identity
from ..modules.customers import repository as customers
from ..modules.customers.service import normalize
from ..modules.documents import customer_letters
from ..modules.followups import journal
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import TRANSFERS
from ..modules.policies import endorsements, holders, renewals, tariffs, transfers
from ..modules.policies.transfers import PROVISIONS, RULES, STATES

REASON = "Übertragung mit Zustimmung beider Seiten"
UNPROVEN = "Vertragsnummer und Code passen nicht zu einer offenen Einladung."
OUTDATED = "Die Unterlagen passen nicht mehr. Bitte lassen Sie sie erneut anzeigen."
CONSENT = "Bitte bestätigen Sie die Unterlagen und Ihre Zustimmung."
REFERRED = "Vielen Dank. Wir prüfen Ihre Angaben und melden uns bei Ihnen."
REVIEWABLE = "Sie können verlangen, dass eine Person Ihren Fall prüft."


class UnknownTransfer(ValueError):
    pass


def _insert(db, table, values, actor, recorded):
    values = {**values, "recorded_by": actor, "recorded_at": recorded, "effective_at": clock.business_day(recorded)}
    db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))


def _step(db, transfer, state, party, reason, actor, recorded, **values):
    _insert(db, "policy_transfer_steps", {"transfer_id": transfer["id"], "state": state, "party": party, "reason": reason,
                                          "ruleset": RULES.version, **values}, actor, recorded)


def _state(db, transfer, today):
    step = transfers.latest(db, transfer["id"])
    return transfers.state(transfer, step, today), step


def _earliest(db, policy_id, today):
    """Erster möglicher Wirksamkeitstag: nach der Widerrufsfrist der neuen Person und der des bisherigen Antrags."""
    contract, product = holder_store._contract(db, policy_id, today)
    after = lambda day, days=1: date.fromisoformat(day) + timedelta(days=days)
    effective = str(max(after(today, RULES.withdrawal_days + 1), after(str(product.termination_terms.transfer_possible_from(contract["applied_at"]))),
                        after(contract["effective_at"])))
    holder_store._check_date(db, policy_id, contract, holder_store._contract(db, policy_id, effective)[1], effective, today)
    return effective


def _quote(db, policy_id, day):
    state = endorsements.state_at(db, policy_id, day)[0]
    return tariffs.calculation(db, state)["quote"]


def _change(db, policy_id, effective, family, children, actor, recorded, customer_id, override=None):
    """Der Wechsel selbst, mit den Prüfungen und Folgen des internen Wechsels."""
    require_living_holder(db, policy_id)
    catalog, request = holder_store.prepare(db, policy_id, effective, family, children, REASON, actor, recorded, customer_id=customer_id,
                                            record_rejection=False, override=override)
    consequences.apply(db, catalog.resolve("policyholder_change", "customer", "change"),
                       consequences.Context(policy_id, recorded, {"effective_at": effective}, change=request))


def _trial(db, policy_id, effective, family, children, actor, recorded, customer_id=None, person=None, override=None):
    """Beitrag nach dem Wechsel, ohne etwas zu speichern. Eine neue Person wird nur für die Probe angelegt."""
    db.execute("SAVEPOINT transfer_trial")
    try:
        if customer_id is None:
            customer_id = customers.create_customer(db, person, clock.business_day(recorded))
        _change(db, policy_id, effective, family, children, actor, recorded, customer_id, override)
        return _quote(db, policy_id, effective)
    finally:
        db.execute("ROLLBACK TO transfer_trial")
        db.execute("RELEASE transfer_trial")


def _name(db, customer_id):
    return settlement.recipient(db, identity.canonical(db, customer_id))


def _letter(db, customer_id, title, lines, recorded):
    customer_letters.transfer_notice(db, _name(db, customer_id), title, lines, recorded)


# --- Bisheriger Versicherungsnehmer ---

def _own_policy(db, policy_id, customer_id, today):
    holder = identity.canonical(db, holders.holder_at(db, policy_id, today))
    if not holders.same(db, holder, customer_id):
        raise UnknownTransfer("Vertrag nicht gefunden.")
    return holder


def holder_overview(policy_id, customer_id, path=None):
    with closing(open_store(path)) as db:
        today = clock.today()
        account = payments.account(db, policy_id, today, identity.canonical(db, customer_id))
        try:
            require_living_holder(db, policy_id)
            effective, reason = _earliest(db, policy_id, today), None
        except ValueError as error:
            effective, reason = None, str(error)
        found = []
        for transfer in transfers.of_policy(db, policy_id):
            if not holders.same(db, transfer["previous_customer_id"], customer_id):
                continue
            state, step = _state(db, transfer, today)
            found.append({"reference": transfer["id"], "state": state, "state_label": STATES[state], "valid_until": transfer["valid_until"],
                          "takes_effect": step["takes_effect"] if step else None, "recorded_at": transfer["recorded_at"]})
        return {"policy_id": policy_id, "takes_effect_from": effective, "reason": reason, "open": account["balance"],
                "currency": account["currency"], "transfers": found, "pending": any(item["state"] in transfers.PENDING for item in found)}


def invite(policy_id, customer_id, actor, path=None):
    """Der Code steht nur in dieser Antwort. Gespeichert ist seine Prüfsumme."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        holder = _own_policy(db, policy_id, customer_id, today)
        require_living_holder(db, policy_id)
        _earliest(db, policy_id, today)
        if any(_state(db, item, today)[0] in transfers.PENDING for item in transfers.of_policy(db, policy_id)):
            raise ValueError("Für diesen Vertrag läuft bereits eine Übertragung. Ziehen Sie diese zuerst zurück.")
        code, salt, reference = new_code(), new_salt(), str(uuid4())
        valid_until = str(date.fromisoformat(today) + timedelta(days=RULES.code_days))
        _insert(db, "policy_transfers", {"id": reference, "policy_id": policy_id, "previous_customer_id": holder, "salt": salt.hex(),
                                         "code_hash": digest(code, salt), "valid_until": valid_until, "ruleset": RULES.version}, actor, recorded)
        _letter(db, holder, "Übertragung Ihres Vertrags eingeleitet", [
            f"Sie haben die Übertragung der Police {policy_id} eingeleitet. Die Einladung gilt bis {valid_until}.",
            "Ohne Zustimmung der neuen Person ändert sich nichts. Waren Sie das nicht, ziehen Sie die Einladung im Portal zurück."], recorded)
    return {"reference": reference, "code": code, "contract_number": policy_id, "valid_until": valid_until}


def withdraw_by_holder(policy_id, customer_id, actor, path=None):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        found = False
        for transfer in transfers.of_policy(db, policy_id):
            state, step = _state(db, transfer, today)
            if state in transfers.REVOCABLE and holders.same(db, transfer["previous_customer_id"], customer_id):
                _step(db, transfer, "withdrawn", "previous", "Vom bisherigen Versicherungsnehmer zurückgezogen.", actor, recorded)
                if step and step["customer_id"]:
                    _letter(db, step["customer_id"], "Übertragung zurückgezogen", [
                        f"Die Übertragung der Police {policy_id} findet nicht statt. Für Sie entsteht kein Vertrag."], recorded)
                found = True
        if not found:
            raise UnknownTransfer("Es läuft keine Übertragung.")
    return holder_overview(policy_id, customer_id, path)


# --- Neue Person ---

def _by_code(contract_number, code, path):
    """Die Einladung zu Vertragsnummer und Code. Ein Fehlversuch wird gespeichert."""
    if not isinstance(contract_number, str) or not isinstance(code, str):
        raise ValueError(UNPROVEN)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        found = transfers.of_policy(db, contract_number.strip().casefold())
        transfer = found[-1] if found else None
        if transfer and db.execute("SELECT COUNT(*) FROM policy_transfer_attempts WHERE transfer_id = ?",
                                   (transfer["id"],)).fetchone()[0] >= RULES.attempts:
            transfer = None
        if transfer and not matches(code.strip(), bytes.fromhex(transfer["salt"]), transfer["code_hash"]):
            _insert(db, "policy_transfer_attempts", {"transfer_id": transfer["id"]}, "public", recorded)
            transfer = None
        if transfer and _state(db, transfer, clock.business_day(recorded))[0] == "expired":
            transfer = None
    if transfer is None:
        raise ValueError(UNPROVEN)
    return dict(transfer)


def _public(db, transfer, today):
    """Was die neue Person sieht. Vom bisherigen Versicherungsnehmer steht nichts darin."""
    state, step = _state(db, transfer, today)
    effective = step["takes_effect"] if step and step["takes_effect"] else None
    if state in transfers.ANSWERABLE:
        effective = _earliest(db, transfer["policy_id"], today)
    quote = _quote(db, transfer["policy_id"], today if not effective else max(today, effective))
    return {"contract_number": transfer["policy_id"], "state": state, "state_label": STATES[state], "takes_effect": effective,
            "product": quote["product"], "version": quote["version"], "reason": step["reason"] if step and state in ("rejected", "closed") else None,
            "premium": step["premium"] if step else None, "currency": step["currency"] if step else None}


def look(contract_number, code, path=None):
    transfer = _by_code(contract_number, code, path)
    with closing(open_store(path)) as db:
        return _public(db, transfer, clock.today())


def _person(db, payload, customer_id):
    """Angaben der neuen Person: entweder selbst angegeben oder aus dem eigenen Kundendatensatz."""
    wanted = {"family", "children"} | ({"person"} if customer_id is None else set())
    if not isinstance(payload, dict) or not wanted <= set(payload) <= wanted | {"information", "accepted"}:
        raise ValueError("Die Angaben sind unvollständig oder enthalten unbekannte Angaben.")
    if payload["family"] not in ("Single", "Couple") or type(payload["children"]) is not int or not 0 <= payload["children"] <= 10:
        raise ValueError("Bitte Familienstand und Kinderzahl angeben.")
    if customer_id is not None:
        return None
    person = normalize(payload["person"])
    if not person["birth_date"]:
        raise ValueError("Das Geburtsdatum wird benötigt.")
    return person


def _answerable(db, transfer, today, customer_id):
    if _state(db, transfer, today)[0] not in transfers.ANSWERABLE:
        raise ValueError("Zu dieser Einladung liegt bereits eine Antwort vor.")
    if customer_id is not None and holders.same(db, transfer["previous_customer_id"], customer_id):
        raise ValueError("Sie sind bereits Versicherungsnehmer dieses Vertrags.")


def _values(payload, person, customer_id, effective, information_id):
    """Angaben zur neuen Person, wie sie am Schritt stehen."""
    values = {"family": payload["family"], "children": payload["children"], "takes_effect": effective, "information_id": information_id,
              "customer_id": customer_id}
    if person:
        values["person"] = json.dumps(person, ensure_ascii=False, sort_keys=True)
    return values


def _reject(db, transfer, reason, actor, recorded, values):
    _step(db, transfer, "rejected", "rule", reason, actor, recorded, **values)
    _decided(db, transfer, "rejected", reason, values["customer_id"], recorded)
    return {"status": "rejected", "message": f"{reason} {REVIEWABLE}"}


def preview(contract_number, code, payload, customer_id=None, path=None):
    """Beitrag, Wirksamkeitstag und Unterlagen vor der Zustimmung."""
    transfer = _by_code(contract_number, code, path)
    policy_id = transfer["policy_id"]
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        _answerable(db, transfer, today, customer_id)
        person = _person(db, payload, customer_id)
        effective = _earliest(db, policy_id, today)
        try:
            quote = _trial(db, policy_id, effective, payload["family"], payload["children"], "public", recorded, customer_id, person)
        except holder_store.NotAccepted as error:
            values = _values(payload, person, customer_id and identity.canonical(db, customer_id), effective, None)
            return _reject(db, transfer, str(error), "public", recorded, values)
        end, frequency = renewals.agreed_end(db, policy_id), installments.terms_at(db, policy_id, effective)["frequency"]
    information = information_store.provide(quote, effective, end, frequency, path)
    return {"information": {"reference": information["reference"], "content": information["content"]}, "takes_effect": effective,
            "premium": quote["premium"], "currency": quote["currency"], "period": quote["period"],
            "withdrawal_until": str(date.fromisoformat(effective) - timedelta(days=1)),
            "open_items": f"Offene Beträge aus der Zeit vor dem {effective} bleiben beim bisherigen Versicherungsnehmer. "
                          "Ab diesem Tag zahlen Sie den Beitrag."}


def consent(contract_number, code, payload, customer_id=None, path=None, actor="public"):
    """Zustimmung der neuen Person. Sie kann bis zur Ausführung zurückgezogen werden."""
    transfer = _by_code(contract_number, code, path)
    policy_id = transfer["policy_id"]
    if not isinstance(payload, dict) or payload.get("accepted") is not True or not isinstance(payload.get("information"), str):
        raise ValueError(CONSENT)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        _answerable(db, transfer, today, customer_id)
        person = _person(db, payload, customer_id)
        effective = _earliest(db, policy_id, today)
        shown = db.execute("SELECT * FROM application_information WHERE id = ?", (payload["information"],)).fetchone()
        if shown is None or shown["start_at"] != effective:
            raise ValueError(OUTDATED)
        values = _values(payload, person, customer_id and identity.canonical(db, customer_id), effective, shown["id"])
        # Ob es die Person schon gibt, darf die Antwort nicht verraten. Das prüft eine Person.
        if person and identity.candidates(db, person):
            _step(db, transfer, "referred", "rule", "Die Identität ist zu prüfen.", actor, recorded, **values)
            return {"status": "referred", "message": REFERRED}
        try:
            quote = _trial(db, policy_id, effective, payload["family"], payload["children"], actor, recorded, customer_id, person)
        except holder_store.NotAccepted as error:
            return _reject(db, transfer, str(error), actor, recorded, values)
        if quote["premium"] != shown["premium"]:
            raise ValueError(OUTDATED)
        if not oversight.may_run(db, TRANSFERS, RULES.version):
            _step(db, transfer, "referred", "rule", "Die Regel ist angehalten oder nicht freigegeben.", actor, recorded, **values)
            return {"status": "referred", "message": REFERRED}
        if person:
            values["customer_id"] = customers.create_customer(db, person, today)
            values["person"] = None
        _accept(db, transfer, "new", REASON, actor, recorded, quote, values)
        _decided(db, transfer, "accepted", "Die Annahmeregeln sind erfüllt.", values["customer_id"], recorded)
    return {"status": "consented", "takes_effect": effective,
            "message": f"Ihre Zustimmung ist gespeichert. Der Vertrag geht am {effective} auf Sie über. Bis dahin können Sie zurücktreten."}


def _decided(db, transfer, outcome, summary, customer_id, recorded):
    journal.record(db, TRANSFERS, RULES.version, "policy_transfer", transfer["id"], outcome, summary, {}, PROVISIONS, recorded,
                   customer_id=customer_id, policy_id=transfer["policy_id"])


def _accept(db, transfer, party, reason, actor, recorded, quote, values, overridden=False):
    _step(db, transfer, "consented", party, reason, actor, recorded, premium=quote["premium"], currency=quote["currency"],
          overridden=int(overridden), **values)
    policy_id, effective = transfer["policy_id"], values["takes_effect"]
    _letter(db, values["customer_id"], "Ihre Zustimmung zur Vertragsübernahme", [
        f"Police {policy_id} geht am {effective} auf Sie über. Ihr Jahresbeitrag: {quote['premium']} {quote['currency']}.",
        f"Bis zum {date.fromisoformat(effective) - timedelta(days=1)} können Sie Ihre Zustimmung widerrufen, mit Vertragsnummer und Code "
        "auf unserer Seite oder im Kundenportal."], recorded)
    _letter(db, transfer["previous_customer_id"], "Zustimmung zur Übertragung liegt vor", [
        f"Die neue Person hat zugestimmt. Police {policy_id} geht am {effective} über. Bis dahin können Sie die Übertragung zurückziehen.",
        "Offene Beträge aus Ihrer Zeit bleiben von Ihnen zu zahlen."], recorded)


def request_review(contract_number, code, path=None):
    """Nach einer Ablehnung entscheidet auf Wunsch eine Person."""
    transfer = _by_code(contract_number, code, path)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        state, step = _state(db, transfer, clock.business_day(recorded))
        if state != "rejected":
            raise ValueError("Es liegt keine Ablehnung vor.")
        _step(db, transfer, "referred", "new", "Prüfung durch eine Person verlangt.", "public", recorded,
              **{key: step[key] for key in ("customer_id", "person", "family", "children", "takes_effect", "information_id")})
    return {"status": "referred", "message": REFERRED}


def _revoke(db, transfer, actor, recorded):
    state = _state(db, transfer, clock.business_day(recorded))[0]
    if state not in transfers.REVOCABLE:
        raise ValueError("Diese Übertragung lässt sich nicht mehr zurückziehen.")
    _step(db, transfer, "withdrawn", "new", "Von der neuen Person zurückgezogen.", actor, recorded)
    _letter(db, transfer["previous_customer_id"], "Übertragung zurückgezogen", [
        f"Die neue Person übernimmt Police {transfer['policy_id']} nicht. Ihr Vertrag bleibt unverändert."], recorded)


def withdraw_by_code(contract_number, code, path=None):
    transfer = _by_code(contract_number, code, path)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        _revoke(db, transfer, "public", clock.utc_now())
    return {"status": "withdrawn", "message": "Ihre Zustimmung ist zurückgezogen. Für Sie entsteht kein Vertrag."}


def _incoming(db, customer_id):
    """Übertragungen, deren letzter Schritt mit neuer Person zu diesem Kunden gehört."""
    members = identity.members(db, identity.canonical(db, customer_id))
    marks = ", ".join("?" for _ in members)
    return db.execute(f"""SELECT t.* FROM policy_transfers t WHERE t.id IN (
        SELECT transfer_id FROM policy_transfer_steps WHERE customer_id IN ({marks})) ORDER BY t.recorded_at DESC, t.id""",
                      tuple(members)).fetchall()


def own_incoming(customer_id, path=None):
    with closing(open_store(path)) as db:
        today = clock.today()
        return {"transfers": [dict(_public(db, item, today) if _state(db, item, today)[0] not in transfers.ANSWERABLE else
                                   {"contract_number": item["policy_id"], "state": _state(db, item, today)[0],
                                    "state_label": STATES[_state(db, item, today)[0]]}, reference=item["id"])
                              for item in _incoming(db, customer_id)]}


def withdraw_own(reference, customer_id, actor, path=None):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        transfer = next((item for item in _incoming(db, customer_id) if item["id"] == reference), None)
        if transfer is None:
            raise UnknownTransfer("Übertragung nicht gefunden.")
        _revoke(db, transfer, actor, clock.utc_now())
    return own_incoming(customer_id, path)


# --- Person im Innendienst ---

def _case(db, transfer, today):
    state, step = _state(db, transfer, today)
    person = json.loads(step["person"]) if step and step["person"] else None
    candidates = [dict({key: value for key, value in _name(db, customer_id).items()}, match=kind)
                  for customer_id, kind in identity.candidates(db, person).items()] if person and state == "referred" else []
    steps = db.execute("SELECT state, party, reason, recorded_by, recorded_at FROM policy_transfer_steps WHERE transfer_id = ? ORDER BY id",
                       (transfer["id"],)).fetchall()
    return {"reference": transfer["id"], "policy_id": transfer["policy_id"], "state": state, "state_label": STATES[state],
            "previous": _name(db, transfer["previous_customer_id"]), "person": person,
            "customer": _name(db, step["customer_id"]) if step and step["customer_id"] else None, "candidates": candidates,
            **{key: step[key] if step else None for key in ("family", "children", "takes_effect", "premium", "currency")},
            "steps": [dict(item, state_label=STATES[item["state"]]) for item in steps]}


def referred(db, today):
    """Übertragungen, über die eine Person entscheiden muss."""
    return [item for item in db.execute("SELECT * FROM policy_transfers ORDER BY recorded_at, id").fetchall() if _state(db, item, today)[0] == "referred"]


def overview(path=None, limit=100):
    """Fälle bei einer Person zuerst, danach die übrigen laufenden und zuletzt abgeschlossenen."""
    with closing(open_store(path)) as db:
        today = clock.today()
        found = db.execute("SELECT * FROM policy_transfers ORDER BY recorded_at DESC, id LIMIT ?", (limit,)).fetchall()
        cases = [_case(db, item, today) for item in found]
        return {"cases": sorted(cases, key=lambda case: case["state"] != "referred")}


def resolve(reference, decision, reason, actor, customer_id=None, create_new=False, path=None):
    """Eine Person nimmt an, auch gegen die Regel, oder schließt ab. Die Widerrufsfrist beginnt damit neu."""
    reason = payments.text_input(reason, "Eine Begründung", required=True)
    if decision not in ("accept", "reject"):
        raise ValueError("Bitte annehmen oder ablehnen.")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        transfer = db.execute("SELECT * FROM policy_transfers WHERE id = ?", (reference,)).fetchone()
        state, step = _state(db, transfer, today) if transfer else (None, None)
        if state != "referred":
            raise UnknownTransfer("Offener Fall nicht gefunden.")
        customer_id = customer_id or step["customer_id"]
        if decision == "reject":
            _step(db, transfer, "closed", "staff", reason, actor, recorded, customer_id=step["customer_id"])
            if step["customer_id"]:
                _letter(db, step["customer_id"], "Vertragsübernahme abgelehnt", [reason, "Für Sie entsteht kein Vertrag."], recorded)
        else:
            if customer_id is None:
                person = normalize(json.loads(step["person"]))
                if identity.candidates(db, person) and create_new is not True:
                    raise ValueError("Es gibt passende Kunden. Bitte einen wählen oder die Neuanlage ausdrücklich bestätigen.")
                customer_id = customers.create_customer(db, person, today)
            elif not db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone():
                raise ValueError("Kunde nicht gefunden.")
            customer_id = identity.canonical(db, customer_id)
            if holders.same(db, transfer["previous_customer_id"], customer_id):
                raise ValueError("Der bisherige Versicherungsnehmer kann den Vertrag nicht übernehmen.")
            effective = _earliest(db, transfer["policy_id"], today)
            quote = _trial(db, transfer["policy_id"], effective, step["family"], step["children"], actor, recorded, customer_id, override=reason)
            _accept(db, transfer, "staff", reason, actor, recorded, quote,
                    {"customer_id": customer_id, "family": step["family"], "children": step["children"], "takes_effect": effective,
                     "information_id": step["information_id"]}, overridden=True)
    return overview(path)


# --- Tageslauf ---

def _execute(db, transfer, step, today, recorded):
    policy_id, effective = transfer["policy_id"], max(step["takes_effect"], today)
    db.execute("SAVEPOINT transfer_execution")
    try:
        _change(db, policy_id, effective, step["family"], step["children"], journal.ACTOR, recorded, step["customer_id"],
                override=step["reason"] if step["overridden"] else None)
        if _quote(db, policy_id, effective)["premium"] != step["premium"]:
            raise ValueError("Der Beitrag weicht von der Zustimmung ab.")
    except ValueError as error:
        db.execute("ROLLBACK TO transfer_execution")
        db.execute("RELEASE transfer_execution")
        _step(db, transfer, "referred", "rule", str(error), journal.ACTOR, recorded,
              **{key: step[key] for key in ("customer_id", "family", "children", "takes_effect", "information_id")})
        _decided(db, transfer, "referred", str(error), step["customer_id"], recorded)
        return
    db.execute("RELEASE transfer_execution")
    _step(db, transfer, "executed", "rule", "Der Vertrag ist übergegangen.", journal.ACTOR, recorded, customer_id=step["customer_id"],
          takes_effect=effective, premium=step["premium"], currency=step["currency"])
    _decided(db, transfer, "implemented", "Der Vertrag ist übergegangen.", step["customer_id"], recorded)


def run(today=None, path=None):
    """Beendet abgelaufene Einladungen und führt fällige Übertragungen aus. Liefert Zahl der geprüften, geänderten und Fehler."""
    today = today or clock.today()
    checked = changed = failed = 0
    with closing(open_store(path)) as db:
        found = db.execute("""SELECT * FROM policy_transfers t WHERE NOT EXISTS (SELECT 1 FROM policy_transfer_steps s
            WHERE s.transfer_id = t.id AND s.state IN ('withdrawn', 'expired', 'executed', 'closed'))""").fetchall()
        for transfer in found:
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    state, step = _state(db, transfer, today)
                    due = state == "consented" and step["takes_effect"] <= today
                    if not (due or state == "expired") or not oversight.may_run(db, TRANSFERS, RULES.version):
                        continue
                    checked += 1
                    recorded = clock.utc_now()
                    if state == "expired":
                        _step(db, transfer, "expired", "rule", "Die Einladung ist abgelaufen.", journal.ACTOR, recorded)
                        changed += 1
                        continue
                    previous = identity.canonical(db, transfer["previous_customer_id"])
                    # Bei ungeklärter oder erfasster Todesfallmeldung bleibt der Vertrag, wie er ist.
                    if death_intake.held_since(db, previous) or deaths.active(db, previous):
                        continue
                    _execute(db, transfer, step, today, recorded)
                    changed += 1
            except Exception as error:  # Ein fehlerhafter Fall hält die übrigen nicht auf.
                failed += 1
                print(f"Übertragung {transfer['id']}: {type(error).__name__}, wird wiederholt.")
    return checked, changed, failed
