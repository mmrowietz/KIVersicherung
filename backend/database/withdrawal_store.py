"""Widerruf von Antrag und Vertrag: Eingang, Entscheidung nach Regeln und Folgen, ohne Einwirkung von Mitarbeitenden."""
import re
import unicodedata
from contextlib import closing
from datetime import date, datetime, timedelta
from uuid import uuid4

from . import clock, consequences, settlement
from .rules_store import _application, _termination_request
from .store import open_store
from ..modules.billing import payments, refunds
from ..modules.customers import identity
from ..modules.documents import service as documents
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import WITHDRAWALS
from ..modules.policies import cancellations, holders, tariffs, withdrawals
from ..modules.policies.limits import rule_for
from ..modules.products.catalog import product_version

MATCH_RULESET = "withdrawal-match-demo-v1"
SUPPLEMENT_DAYS = 14
UNMATCHED = "Name und Nummer gehören zu keinem Antrag oder Vertrag."
RECEIVED = ("Ihre Widerrufserklärung ist eingegangen. Passen Name und Nummer zu einem Antrag ohne Vertrag, endet er damit. Zu einem "
            "Vertrag senden wir das Ergebnis an die Anschrift, die wir für ihn gespeichert haben. Erhalten Sie kein Schreiben, "
            f"prüfen Sie bitte Ihre Angaben. Sie können sie {SUPPLEMENT_DAYS} Tage lang berichtigen, der erste Eingang bleibt maßgeblich.")
LIMIT = 100


class UnknownDeclaration(ValueError):
    pass


def _reject_reason(db, policy_id, customer_id, last, received_on, deadline, today):
    if last in ("revoked", "rejected"):
        return "Der Antrag ist bereits widerrufen oder abgelehnt."
    if last == "expired":
        return "Der Antrag ist bereits beendet."
    if policy_id and not withdrawals.is_first_holder(db, policy_id, customer_id, today):
        return "Der Vertrag ist auf eine andere Person übergegangen."
    if deadline and received_on > deadline:
        return f"Die Widerrufsfrist endete am {deadline}."
    return None


def _decide(db, application_id, received_at, recorded, reason="customer_request", actor=None):
    """Prüft den Widerruf und führt bei Erfolg die Folgen aus dem Vorgangskatalog aus."""
    app = db.execute("SELECT * FROM applications WHERE id = ?", (application_id,)).fetchone()
    if not app:
        raise ValueError("Antrag nicht gefunden.")
    data = _application(app, db)
    quote = data["quote"]
    product = product_version(quote["product"], quote["version"])
    terms, catalog = product.termination_terms, product.termination_reasons
    selected = catalog.resolve("withdrawal", reason)
    policy = db.execute("SELECT id FROM issued_policies WHERE application_id = ?", (application_id,)).fetchone()
    policy_id = policy["id"] if policy else None
    last = db.execute("SELECT outcome FROM application_decisions WHERE application_id = ? ORDER BY id DESC LIMIT 1", (application_id,)).fetchone()
    received_on = date.fromisoformat(clock.business_day(received_at))
    proof = withdrawals.evidence(db, policy_id) if policy_id else {}
    deadline = terms.withdrawal_deadline(**proof) if policy_id else None
    problem = _reject_reason(db, policy_id, app["customer_id"], last and last["outcome"], received_on, deadline, clock.business_day(recorded))
    outcome = "rejected" if problem else "accepted"
    message = problem or ("Der Widerruf ist rechtzeitig." if policy_id else "Der Antrag endet, es besteht noch kein Vertrag.")
    covered_until = None
    if policy_id and not problem:
        total, undecided = withdrawals.benefits(db, policy_id)
        agreed = withdrawals.early_start_agreed(db, application_id)
        # Mit Zustimmung zum frühen Beginn oder mit Leistungen bleibt der Schutz bis zum Ende des Eingangstags bestehen.
        # Sonst entfällt der Vertrag ab Beginn.
        end = str(received_on + timedelta(days=1))
        covered_until = end if (agreed or total or undecided) and app["effective_at"] < end else None
    request_id = _termination_request(db, application_id, policy_id, "application_withdrawal", recorded, covered_until or app["effective_at"],
                                      deadline, terms.version, outcome, message, selected, catalog, actor)
    withdrawals.record(db, request_id, application_id, policy_id, outcome, received_at, proof, deadline, covered_until, terms.version, recorded)
    result = {"request_id": request_id, "outcome": outcome, "reason": message, "deadline": deadline and str(deadline),
              "ruleset": terms.version}
    if problem:
        if policy_id and last["outcome"] != "revoked":
            today = clock.business_day(recorded)
            earliest = cancellations.earliest(db, policy_id, tariffs.at(db, policy_id, today), today)
            documents.create_withdrawal_rejection(
                db, policy_id, received_at, message, earliest, settlement.recipient(db, app["customer_id"]), recorded)
        return dict(result, repeated=bool(last) and last["outcome"] == "revoked")
    event = product.business_events.resolve("application_withdrawal", "customer", "application")
    consequences.apply(db, event, consequences.Context(
        policy_id, recorded, {"effective_at": covered_until or app["effective_at"]},
        change={"application": data, "rule": rule_for(quote["product"], quote["version"]), "reason": selected, "reason_catalog": catalog,
                "terms": terms, "request_id": request_id, "received_at": received_at, "covered_until": covered_until}))
    return dict(result, repeated=False)


def revoke_application(application_id, reason, path=None, actor=None):
    """Von Mitarbeitenden erfasster Widerruf, etwa aus einem Brief. Es gelten dieselben Regeln."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        result = _decide(db, application_id, recorded, recorded, reason, actor)
        result.pop("repeated")
        return result


def _text(value, label):
    if not isinstance(value, str):
        raise ValueError(f"{label} wird benötigt.")
    value = " ".join(unicodedata.normalize("NFKC", value).split())
    if not 0 < len(value) <= 160:
        raise ValueError(f"{label} muss zwischen 1 und 160 Zeichen enthalten.")
    return value


def _identified(payload):
    return {"first_name": _text(payload.get("first_name"), "Der Vorname"), "last_name": _text(payload.get("last_name"), "Der Nachname"),
            "contract_number": _text(payload.get("contract_number"), "Die Antrags- oder Vertragsnummer")}


def _names(db, application):
    """Alle Namen, unter denen der Kunde dieses Antrags bekannt ist oder war."""
    rows = db.execute("SELECT first_name, last_name FROM identity_requests WHERE application_id = ?", (application["id"],)).fetchall()
    for member in identity.members(db, application["customer_id"]) if application["customer_id"] else ():
        rows += db.execute("SELECT first_name, last_name FROM customer_versions WHERE customer_id = ?", (member,)).fetchall()
    return {(row[0].casefold(), row[1].casefold()) for row in rows if row[0]}


def _match(db, given):
    """Antrag, zu dem Name und Nummer gemeinsam gehören."""
    number = given["contract_number"].casefold()
    row = db.execute("""
        SELECT a.* FROM applications a LEFT JOIN issued_policies p ON p.application_id = a.id WHERE a.id = ? OR p.id = ?
    """, (number, number)).fetchone()
    return row["id"] if row and (given["first_name"].casefold(), given["last_name"].casefold()) in _names(db, row) else None


def _confirmation(reference, given, email, recorded):
    moment = datetime.fromisoformat(recorded).astimezone(clock.BUSINESS_ZONE)
    return "\n".join([
        "Eingangsbestätigung Ihres Widerrufs", "", f"Eingang: {moment:%d.%m.%Y, %H:%M:%S} Uhr", f"Vorgang: {reference}",
        f"Name: {given['first_name']} {given['last_name']}", f"Antrags- oder Vertragsnummer: {given['contract_number']}",
        f"E-Mail für diese Bestätigung: {email}", "", "Erklärung: Hiermit widerrufe ich den genannten Vertrag oder Antrag.", "",
        documents.NOTICE]) + "\n"


def _insert(db, table, values, recorded):
    values = {**values, "recorded_at": recorded, "effective_at": clock.business_day(recorded)}
    db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))


def _receive(given, email, channel, actor, path):
    """Speichert die Erklärung in eigener Transaktion. Sie gilt als eingegangen, auch wenn die Prüfung danach scheitert."""
    reference = str(uuid4())
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        confirmation = _confirmation(reference, given, email, recorded)
        _insert(db, "withdrawal_declarations", {"id": reference, "channel": channel, **given, "email": email, "confirmation": confirmation,
                                                "recorded_by": actor}, recorded)
    return {"reference": reference, "received_at": recorded, "confirmation": confirmation}


def _evaluate(reference, path=None):
    """Entscheidet über eine Erklärung nach ihren letzten Angaben. Eine zugeordnete Erklärung wird nicht erneut geprüft."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if not oversight.may_run(db, WITHDRAWALS, MATCH_RULESET):
            return None
        declaration = db.execute("SELECT * FROM withdrawal_declarations WHERE id = ?", (reference,)).fetchone()
        if db.execute("SELECT 1 FROM withdrawal_results WHERE declaration_id = ? AND outcome <> 'unmatched'", (reference,)).fetchone():
            return None
        given = db.execute("SELECT * FROM withdrawal_supplements WHERE declaration_id = ? ORDER BY id DESC LIMIT 1", (reference,)).fetchone()
        recorded, application_id = clock.utc_now(), _match(db, given or declaration)
        if application_id is None:
            result = {"outcome": "unmatched", "reason": UNMATCHED, "request_id": None, "ruleset": MATCH_RULESET, "deadline": None}
        else:
            result = _decide(db, application_id, declaration["recorded_at"], recorded, actor=declaration["recorded_by"])
            if result.pop("repeated"):
                result["outcome"] = "repeated"
        _insert(db, "withdrawal_results", {"declaration_id": reference, "application_id": application_id,
                                           **{key: result[key] for key in ("outcome", "reason", "request_id", "ruleset")}}, recorded)
        return result


def _try(reference, path):
    """Ein Fehler der Prüfung ändert nichts am Eingang. Der Tageslauf wiederholt sie."""
    try:
        return _evaluate(reference, path)
    except Exception as error:
        print(f"Widerruf {reference}: {type(error).__name__}, Prüfung wird wiederholt.")
        return None


def declare_withdrawal(payload, path=None):
    """Öffentliche Widerrufsfunktion (§ 356a BGB). Die Antwort ist für bekannte und unbekannte Angaben gleich."""
    fields = {"first_name", "last_name", "contract_number", "email"}
    if not isinstance(payload, dict) or set(payload) != fields:
        raise ValueError("Name, Antrags- oder Vertragsnummer und E-Mail werden benötigt.")
    given, email = _identified(payload), _text(payload["email"], "Die E-Mail-Adresse")
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise ValueError("Die E-Mail-Adresse ist ungültig.")
    received = _receive(given, email, "public", None, path)
    _try(received["reference"], path)
    return dict(received, message=RECEIVED)


def supplement_withdrawal(reference, payload, path=None):
    """Berichtigt Name oder Nummer. Eines von beiden muss gleich bleiben, der erste Eingang bleibt maßgeblich."""
    if not isinstance(payload, dict) or set(payload) != {"first_name", "last_name", "contract_number"}:
        raise ValueError("Name und Antrags- oder Vertragsnummer werden benötigt.")
    given = _identified(payload)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        declaration = db.execute("SELECT * FROM withdrawal_declarations WHERE id = ? AND channel = 'public'", (reference,)).fetchone()
        if declaration is None:
            raise UnknownDeclaration("Widerrufserklärung nicht gefunden.")
        recorded = clock.utc_now()
        if date.fromisoformat(clock.business_day(recorded)) > date.fromisoformat(declaration["effective_at"]) + timedelta(days=SUPPLEMENT_DAYS):
            raise ValueError("Die Angaben lassen sich nicht mehr berichtigen. Bitte erklären Sie den Widerruf erneut.")
        same = lambda *fields: all(given[field].casefold() == declaration[field].casefold() for field in fields)
        if not same("contract_number") and not same("first_name", "last_name"):
            raise ValueError("Bitte nur den Namen oder nur die Nummer berichtigen, sonst den Widerruf neu erklären.")
        _insert(db, "withdrawal_supplements", {"declaration_id": reference, **given}, recorded)
    _try(reference, path)
    return {"reference": reference, "received_at": declaration["recorded_at"], "confirmation": declaration["confirmation"], "message": RECEIVED}


def withdraw_own_contract(policy_id, customer_id, actor, path=None):
    """Widerruf im Portal. Der angemeldete Kunde erfährt das Ergebnis sofort."""
    with closing(open_store(path)) as db:
        customer = settlement.recipient(db, customer_id)
    received = _receive({**{key: customer[key] for key in ("first_name", "last_name")}, "contract_number": policy_id}, customer["email"],
                        "portal", actor, path)
    result = _try(received["reference"], path)
    return dict(received, **{key: result[key] for key in ("outcome", "reason", "deadline")} if result else {
        "outcome": "pending", "reason": "Ihr Widerruf ist eingegangen. Die Prüfung wird wiederholt.", "deadline": None},
        refund=policy_withdrawal(policy_id, customer_id, path)["refund"])


def policy_withdrawal(policy_id, customer_id=None, path=None):
    """Stand des Widerrufs zu einem Vertrag: Frist, Entscheidung und Erstattung."""
    with closing(open_store(path)) as db:
        row = db.execute("""
            SELECT p.customer_id, p.application_id FROM issued_policies p WHERE p.id = ?
        """, (policy_id,)).fetchone()
        if row is None:
            raise ValueError("Police nicht gefunden.")
        if customer_id is not None and not holders.same(db, row["customer_id"], customer_id):
            return {"possible": False, "deadline": None, "withdrawn_at": None, "covered_until": None,
                    "early_start_agreed": False, "refund": None}
        today, decision = clock.today(), withdrawals.accepted(db, policy_id)
        quote = _application(db.execute("SELECT * FROM applications WHERE id = ?", (row["application_id"],)).fetchone(), db)["quote"]
        deadline = product_version(quote["product"], quote["version"]).termination_terms.withdrawal_deadline(**withdrawals.evidence(db, policy_id))
        revoked = decision or db.execute("SELECT 1 FROM policy_versions WHERE policy_id = ? AND change_key = 'application_revocation'",
                                         (policy_id,)).fetchone()
        return {"possible": not revoked and withdrawals.is_first_holder(db, policy_id, row["customer_id"], today)
                and (deadline is None or today <= str(deadline)), "deadline": deadline and str(deadline),
                "withdrawn_at": decision and decision["received_at"], "covered_until": decision and decision["covered_until"],
                "early_start_agreed": withdrawals.early_start_agreed(db, row["application_id"]),
                "refund": refunds.overview(db, policy_id, row["customer_id"], today)}


def open_declarations(db):
    """Erklärungen, deren Prüfung beim Eingang scheiterte oder angehalten war."""
    return [row[0] for row in db.execute("""
        SELECT d.id FROM withdrawal_declarations d WHERE (SELECT COUNT(*) FROM withdrawal_results r WHERE r.declaration_id = d.id)
            < 1 + (SELECT COUNT(*) FROM withdrawal_supplements s WHERE s.declaration_id = d.id)
          AND NOT EXISTS (SELECT 1 FROM withdrawal_results r WHERE r.declaration_id = d.id AND r.outcome <> 'unmatched')
        ORDER BY d.recorded_at, d.id
    """)]


def evaluate_open(path=None):
    """Wiederholt offene Prüfungen. Liefert die Zahl der weiter offenen Erklärungen."""
    with closing(open_store(path)) as db:
        if not oversight.may_run(db, WITHDRAWALS, MATCH_RULESET):
            return 0
        open_ones = open_declarations(db)
    return sum(_try(reference, path) is None for reference in open_ones)


LABELS = {"accepted": "Widerrufen", "rejected": "Abgelehnt", "repeated": "Bereits widerrufen", "unmatched": "Keinem Vertrag zugeordnet",
          "pending": "Prüfung wird wiederholt"}


def list_withdrawals(path=None):
    """Neueste Erklärungen mit dem letzten Ergebnis, nur für Mitarbeitende."""
    with closing(open_store(path)) as db:
        rows = db.execute("""
            SELECT d.id, d.channel, d.first_name, d.last_name, d.contract_number, d.recorded_at, r.outcome, r.reason,
                   (SELECT COUNT(*) FROM withdrawal_supplements s WHERE s.declaration_id = d.id) AS supplements
            FROM withdrawal_declarations d LEFT JOIN withdrawal_results r ON r.id = (SELECT MAX(id) FROM withdrawal_results WHERE declaration_id = d.id)
            ORDER BY d.recorded_at DESC, d.id LIMIT ?
        """, (LIMIT,)).fetchall()
        total = db.execute("SELECT COUNT(*) FROM withdrawal_declarations").fetchone()[0]
    return {"total": total, "withdrawals": [dict(row, outcome=row["outcome"] or "pending", outcome_label=LABELS[row["outcome"] or "pending"])
                                            for row in rows]}
