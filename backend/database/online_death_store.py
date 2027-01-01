"""Öffentliche Todesfallmeldung: Eingang, Urkunde, Prüfliste und Ergebnis.

Die öffentlichen Antworten sind für passende und unpassende Angaben gleich.
"""
from contextlib import closing
from uuid import uuid4

from . import clock, settlement
from .clock import effective_date
from .store import open_store
from ..modules.billing.payments import text_input
from ..modules.customers import death_intake, deaths, identity
from ..modules.customers.death_intake import OPEN, PROVISIONS, RULES
from ..modules.customers.service import ADDRESS_FIELDS, normalize_address
from ..modules.documents import attachments, customer_letters, file_checks, files
from ..modules.followups import journal
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import DEATH_PROTECTION
from ..modules.policies import holders

RECEIVED = ("Ihre Meldung ist eingegangen. Passen die Angaben zu einem Vertrag, ruhen Mahnungen und Lastschriften sofort. "
            "Bitte laden Sie die Sterbeurkunde hoch. Eine Person prüft sie und meldet sich bei Ihnen.")
FILE_RECEIVED = "Vielen Dank, Ihre Datei ist eingegangen."
LIMIT_REACHED = "Heute sind online keine weiteren Meldungen möglich. Bitte melden Sie sich schriftlich."
OUTCOMES = {"confirmed": "Todesfall erfasst", "dismissed": "Ohne Folgen abgeschlossen"}
_FIELDS = {"contract_number", "last_name", "birth_date", "date_of_death", "relation", "contact"}


class UnknownReport(ValueError):
    pass


def _insert(db, table, values, actor, recorded):
    values = {**values, "recorded_by": actor, "recorded_at": recorded, "effective_at": clock.business_day(recorded)}
    db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))


def _holder(db, contract_number, last_name, birth_date, today):
    """Vertrag und Versicherungsnehmer, wenn alle Angaben passen."""
    policy = db.execute("SELECT id FROM issued_policies WHERE id = ?", (contract_number.casefold(),)).fetchone()
    if policy is None:
        return None, None
    holder = identity.canonical(db, holders.holder_at(db, policy["id"], today))
    current = identity.version_at(db, holder)
    fits = (current and current["last_name"].casefold() == last_name.casefold() and birth_date in identity.known_birth_dates(db, holder))
    return (policy["id"], holder) if fits else (None, None)


def report(payload, path=None):
    if not isinstance(payload, dict) or set(payload) != _FIELDS:
        raise ValueError("Vertragsnummer, Angaben zur verstorbenen Person, Todestag und Ansprechpartner werden benötigt.")
    contract_number = text_input(payload["contract_number"], "Die Vertragsnummer", required=True)
    last_name = text_input(payload["last_name"], "Der Nachname", required=True)
    relation = text_input(payload["relation"], "Ihr Verhältnis zur Person", required=True)
    birth_date, date_of_death = effective_date(payload["birth_date"]), effective_date(payload["date_of_death"])
    contact = normalize_address(payload["contact"])
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        today = clock.business_day(recorded)
        if date_of_death > today or date_of_death < birth_date:
            raise ValueError("Der Todestag muss zwischen Geburtsdatum und heute liegen.")
        if db.execute("SELECT COUNT(*) FROM online_death_reports WHERE effective_at = ?", (today,)).fetchone()[0] >= RULES.daily_limit:
            raise ValueError(LIMIT_REACHED)
        policy_id, holder = _holder(db, contract_number, last_name, birth_date, today)
        held = bool(holder) and not deaths.active(db, holder) and oversight.may_run(db, DEATH_PROTECTION, RULES.version)
        report_id = str(uuid4())
        _insert(db, "online_death_reports", {
            "id": report_id, "contract_number": contract_number, "last_name": last_name, "birth_date": birth_date,
            "date_of_death": date_of_death, **{"contact_" + field: contact[field] for field in ADDRESS_FIELDS}, "relation": relation,
            "customer_id": holder, "policy_id": policy_id, "held": int(held), "ruleset": RULES.version}, "public", recorded)
        if held:
            journal.record(db, DEATH_PROTECTION, RULES.version, "death_report", report_id, "protected",
                           "Mahnungen und Lastschriften ruhen bis zur Prüfung.", {}, PROVISIONS, recorded,
                           customer_id=holder, policy_id=policy_id)
            customer_letters.death_reported(db, settlement.recipient(db, holder), recorded)
    return {"reference": report_id, "message": RECEIVED}


def attach_certificate(reference, name, data, path=None):
    """Nimmt je Meldung eine Datei an. Eine beanstandete Datei wird nicht gespeichert."""
    details = attachments.read(name, data)
    outcome, reason, scanner = file_checks.check(details["media_type"], data)
    if outcome == "blocked":
        raise ValueError(f"Die Datei wurde nicht angenommen. {reason}")
    file_id = None
    try:
        with closing(open_store(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            open_report = db.execute(f"""SELECT 1 FROM online_death_reports r WHERE r.id = ? AND {OPEN}
                AND NOT EXISTS (SELECT 1 FROM online_death_report_files f WHERE f.report_id = r.id)""", (reference,)).fetchone()
            if open_report:
                file_id = str(uuid4())
                _insert(db, "online_death_report_files", {"file_id": file_id, "report_id": reference, **details, "scanner": scanner,
                                                          "ruleset": file_checks.RULESET}, "public", clock.utc_now())
                files.save(file_id, data)
    except BaseException:
        if file_id:
            files.discard(file_id)
        raise
    return {"message": FILE_RECEIVED}


def _view(db, row):
    file = db.execute("SELECT file_name, media_type, size FROM online_death_report_files WHERE report_id = ?", (row["id"],)).fetchone()
    result = db.execute("SELECT * FROM online_death_report_results WHERE report_id = ?", (row["id"],)).fetchone()
    customer = None
    if row["customer_id"]:
        owner = identity.canonical(db, row["customer_id"])
        current = identity.version_at(db, owner)
        customer = {"customer_id": owner, "birth_date": current["birth_date"], **{field: current[field] for field in ADDRESS_FIELDS}}
    return {**{key: row[key] for key in ("id", "contract_number", "last_name", "birth_date", "date_of_death", "relation", "policy_id",
                                          "recorded_at", "ruleset")},
            "contact": {field: row["contact_" + field] for field in ADDRESS_FIELDS}, "customer": customer, "protected": bool(row["held"]),
            "file": dict(file) if file else None,
            "result": {"outcome": result["outcome"], "label": OUTCOMES[result["outcome"]], "reason": result["reason"],
                       "recorded_by": result["recorded_by"], "recorded_at": result["recorded_at"]} if result else None}


def overview(path=None, limit=100):
    """Offene Meldungen zuerst, die ältesten oben, danach die zuletzt erledigten."""
    with closing(open_store(path)) as db:
        open_rows = db.execute(f"SELECT r.* FROM online_death_reports r WHERE {OPEN} ORDER BY r.recorded_at, r.id LIMIT ?", (limit,)).fetchall()
        done = db.execute("""SELECT r.* FROM online_death_reports r JOIN online_death_report_results x ON x.report_id = r.id
            ORDER BY x.recorded_at DESC, r.id LIMIT 20""").fetchall()
        return {"open": [_view(db, row) for row in open_rows], "done": [_view(db, row) for row in done],
                "total": db.execute(f"SELECT COUNT(*) FROM online_death_reports r WHERE {OPEN}").fetchone()[0]}


def certificate(report_id, path=None):
    """Inhalt und Eintrag der Urkunde, nur für den internen Bereich."""
    with closing(open_store(path)) as db:
        item = db.execute("SELECT * FROM online_death_report_files WHERE report_id = ?", (report_id,)).fetchone()
    if item is None:
        raise UnknownReport("Zu dieser Meldung liegt keine Datei vor.")
    return dict(item), attachments.content({"id": item["file_id"], "sha256": item["sha256"]})


def dismiss(report_id, reason, actor, path=None):
    """Weist eine Meldung zurück. Der Schutz endet damit, Mahnungen und Lastschriften laufen wie zuvor."""
    reason = text_input(reason, "Eine Begründung", required=True)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(f"SELECT r.* FROM online_death_reports r WHERE r.id = ? AND {OPEN}", (report_id,)).fetchone()
        if row is None:
            raise UnknownReport("Offene Meldung nicht gefunden.")
        recorded = clock.utc_now()
        _insert(db, "online_death_report_results", {"report_id": report_id, "outcome": "dismissed", "reason": reason}, actor, recorded)
        if row["held"] and not death_intake.held_since(db, row["customer_id"]):
            customer_letters.death_report_dismissed(db, settlement.recipient(db, identity.canonical(db, row["customer_id"])), recorded)
    return overview(path)


def confirm(db, customer_id, case_id, actor, recorded):
    """Ein erfasster Todesfall erledigt alle offenen Meldungen zu diesem Kunden."""
    members = identity.members(db, customer_id)
    marks = ", ".join("?" for _ in members)
    for row in db.execute(f"SELECT r.id FROM online_death_reports r WHERE r.customer_id IN ({marks}) AND {OPEN}", tuple(members)).fetchall():
        _insert(db, "online_death_report_results", {"report_id": row["id"], "outcome": "confirmed", "reason": "Der Todesfall wurde erfasst.",
                                                    "case_id": case_id}, actor, recorded)
