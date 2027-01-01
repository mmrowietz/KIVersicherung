"""IT-Vorfälle und Datenpannen: erfassen, erkennen, einstufen, melden, Kunden unterrichten und abschließen, siehe docs/betrieb/vorfaelle.md."""
import hashlib
import json
from contextlib import closing
from datetime import datetime

from . import clock, settlement
from .store import open_store
from ..auth import service as auth
from ..modules.customers import identity
from ..modules.customers.privacy import erasure_journal
from ..modules.documents import customer_letters
from ..modules.governance import journal as governance
from ..modules.incidents import drafts, journal, rules
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import INCIDENTS
from ..modules.policies import holders
from ..modules.policies.periods import months_later

MAX_TITLE, MAX_TEXT, MAX_CONTENT = 160, 2000, 8000
ALL = "all"
_LETTER = {"what": "Was passiert ist", "consequences": "Mögliche Folgen", "measures": "Was wir getan haben", "advice": "Was Sie tun können"}


class UnknownIncident(LookupError):
    pass


def _text(value, label, limit=MAX_TEXT, required=True):
    if value is not None and not isinstance(value, str):
        raise ValueError(f"{label} muss ein Text sein.")
    value = (value or "").strip()
    if required and not value:
        raise ValueError(f"{label} wird benötigt.")
    if len(value) > limit:
        raise ValueError(f"{label} darf höchstens {limit} Zeichen enthalten.")
    return value or None


def _write(action, path):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return action(db, clock.utc_now())


def _open_incident(db, incident_id):
    item = journal.find(db, incident_id)
    if item is None:
        raise UnknownIncident("Vorfall nicht gefunden.")
    if item["state"] == "closed":
        raise ValueError("Der Vorfall ist abgeschlossen. Bitte einen neuen Vorfall melden.")
    return item


def _view(db, incident_id):
    """Vorfall mit offenen Pflichten und einem Entwurf je Meldung, die sich jetzt eintragen lässt."""
    item, now = journal.find(db, incident_id), clock.utc_now()
    if item is None:
        raise UnknownIncident("Vorfall nicht gefunden.")
    officer = governance.holder(db, "data_protection", clock.business_day(now))
    possible = [] if item["state"] == "closed" or not item["assessments"] else rules.possible(item["known_at"], item["assessments"], item["submissions"])
    latest = item["assessments"][-1] if item["assessments"] else None
    return item | {"duties": _duties(item, now), "officer": officer, "can_notify": bool(latest) and item["state"] != "closed" and rules.letters_needed(latest),
                   "can_waive": bool(latest) and item["state"] != "closed" and rules.waiver_allowed(latest) and not journal.letters_done(item),
                   "reports": [{"code": code, "label": rules.REPORTS[code][0], "authority": rules.REPORTS[code][1], "draft": drafts.draft(item, code, officer)} for code in possible]}


def _duties(item, now):
    return [{"code": duty.code, "label": duty.label, "due_at": duty.due_at, "basis": duty.basis, "source": duty.source, "overdue": duty.due_at < now}
            for duty in journal.duties(item)]


def _insert(db, title, description, known_at, occurred_at, actor, recorded):
    year = clock.business_day(recorded)[:4]
    count = db.execute("SELECT COUNT(*) FROM incidents WHERE number LIKE ?", (f"VF-{year}-%",)).fetchone()[0]
    return journal.insert(db, "incidents", {"number": f"VF-{year}-{count + 1:04}", "title": title, "description": description, "known_at": known_at,
                                            "occurred_at": occurred_at, "ruleset": rules.VERSION}, actor, recorded)


def report(title, description, known_at, occurred_at, actor, path=None):
    """Nimmt einen Verdacht auf. Ab ``known_at`` laufen die Fristen."""
    title, description = _text(title, "Der Titel", MAX_TITLE), _text(description, "Die Beschreibung")
    known, occurred = clock.local_moment(known_at), clock.local_moment(occurred_at) if occurred_at else None

    def action(db, recorded):
        if known > recorded or occurred and occurred > known:
            raise ValueError("Die Zeitpunkte müssen in dieser Folge liegen: eingetreten, bekannt geworden, jetzt.")
        return _view(db, _insert(db, title, description, known, occurred, actor, recorded))
    return _write(action, path)


def assess(incident_id, criteria, major, risk, reason, actor, path=None):
    """Speichert eine Einstufung. Die Regel schlägt vor, entschieden hat die Person."""
    if not isinstance(criteria, list) or len(set(map(str, criteria))) != len(criteria) or not all(isinstance(code, str) and code in rules.CRITERIA for code in criteria):
        raise ValueError("Unbekanntes Merkmal.")
    if not isinstance(major, bool) or risk not in tuple(rules.RISKS):
        raise ValueError("Bitte Einstufung und Risiko für Betroffene angeben.")
    reason = _text(reason, "Eine Begründung")
    criteria = [code for code in rules.CRITERIA if code in criteria]
    proposed, proposal = rules.propose(criteria)

    def action(db, recorded):
        _open_incident(db, incident_id)
        journal.insert(db, "incident_assessments", {"incident_id": incident_id, "criteria": json.dumps(criteria), "proposed": int(proposed), "proposal": proposal,
                                                    "major": int(major), "risk": risk, "reason": reason, "ruleset": rules.VERSION}, actor, recorded)
        return _view(db, incident_id)
    return _write(action, path)


def add_measure(incident_id, text, actor, path=None):
    text = _text(text, "Die Maßnahme")

    def action(db, recorded):
        _open_incident(db, incident_id)
        journal.insert(db, "incident_measures", {"incident_id": incident_id, "text": text}, actor, recorded)
        return _view(db, incident_id)
    return _write(action, path)


def submit(incident_id, report_code, submitted_at, content, reference, late_reason, actor, path=None):
    """Hält die Abgabe einer Meldung mit ihrem Wortlaut fest. Die App sendet selbst nichts."""
    submitted, content = clock.local_moment(submitted_at), _text(content, "Der Wortlaut", MAX_CONTENT)
    reference, late_reason = _text(reference, "Das Zeichen der Behörde", MAX_TITLE, False), _text(late_reason, "Der Grund der Verspätung", required=False)
    if drafts.MISSING in content:
        raise ValueError(f"Der Text enthält noch offene Stellen: {drafts.MISSING}. Ist etwas nicht bekannt, schreiben Sie das dazu.")

    def action(db, recorded):
        item = _open_incident(db, incident_id)
        if not item["assessments"] or report_code not in rules.possible(item["known_at"], item["assessments"], item["submissions"]):
            raise ValueError("Diese Meldung ist jetzt nicht vorgesehen.")
        authority = rules.REPORTS[report_code][1]
        earliest = max([item["known_at"], *(entry["submitted_at"] for entry in item["submissions"] if rules.REPORTS[entry["report"]][1] == authority)])
        if not earliest <= submitted <= recorded:
            raise ValueError("Der Zeitpunkt der Abgabe liegt nach der Kenntnis und der vorigen Meldung und nicht in der Zukunft.")
        due_at = next((duty.due_at for duty in journal.duties(item) if duty.code == report_code), None)
        if due_at and submitted > due_at and not late_reason:
            raise ValueError("Die Frist war abgelaufen. Bitte den Grund der Verspätung angeben, die Behörde verlangt ihn.")
        journal.insert(db, "incident_submissions", {
            "incident_id": incident_id, "report": report_code, "submitted_at": submitted, "due_at": due_at, "content": content,
            "content_sha256": hashlib.sha256(content.encode()).hexdigest(), "reference": reference, "late_reason": late_reason, "ruleset": rules.VERSION}, actor, recorded)
        return _view(db, incident_id)
    return _write(action, path)


def _everyone(db):
    return {identity.canonical(db, row["id"]) for row in db.execute("SELECT id FROM customers").fetchall()}


def _named(db, numbers, today):
    """Kunden zu Kundennummern oder Vertragsnummern."""
    found, unknown = set(), []
    for number in {number.strip().casefold() for number in numbers if number.strip()}:
        if db.execute("SELECT 1 FROM customers WHERE id = ?", (number,)).fetchone():
            found.add(identity.canonical(db, number))
        elif db.execute("SELECT 1 FROM issued_policies WHERE id = ?", (number,)).fetchone():
            found.add(identity.canonical(db, holders.holder_at(db, number, today)))
        else:
            unknown.append(number)
    if unknown:
        raise ValueError(f"Unbekannte Nummern: {', '.join(sorted(unknown)[:5])}")
    return found


def notify_customers(incident_id, recipients, parts, actor, path=None):
    """Schreibt den betroffenen Kunden, jedem höchstens einmal je Vorfall. Gelöschte Kunden erhalten nichts."""
    if recipients != ALL and not (isinstance(recipients, list) and recipients and all(isinstance(number, str) for number in recipients)):
        raise ValueError("Bitte alle Kunden oder einzelne Kunden- oder Vertragsnummern angeben.")
    parts = {key: _text(parts.get(key), label) for key, label in _LETTER.items()}

    def action(db, recorded):
        item, today = _open_incident(db, incident_id), clock.business_day(recorded)
        if not item["assessments"] or not rules.letters_needed(item["assessments"][-1]):
            raise ValueError("Nach der letzten Einstufung ist keine Unterrichtung der Kunden nötig.")
        known = {identity.canonical(db, row["customer_id"]) for row in db.execute("SELECT customer_id FROM incident_recipients WHERE incident_id = ?", (incident_id,)).fetchall()}
        chosen = _everyone(db) if recipients == ALL else _named(db, recipients, today)
        chosen = sorted(customer for customer in chosen - known if not erasure_journal.customer_erased(db, customer))
        if not chosen:
            raise ValueError("Alle genannten Kunden sind schon unterrichtet oder gelöscht.")
        notice = journal.insert(db, "incident_notices", {"incident_id": incident_id, "waiver": None, "reason": None, "content": json.dumps(parts, ensure_ascii=False)}, actor, recorded)
        for customer in chosen:
            customer_letters.incident_notice(db, settlement.reachable(db, customer)[0], [f"{label}: {parts[key]}" for key, label in _LETTER.items()], recorded)
            journal.insert(db, "incident_recipients", {"incident_id": incident_id, "customer_id": customer, "notice_id": notice}, actor, recorded)
        return _view(db, incident_id)
    return _write(action, path)


def waive_notice(incident_id, ground, reason, actor, path=None):
    """Hält fest, warum betroffene Kunden nicht unterrichtet werden (Art. 34 Abs. 3 DSGVO)."""
    if ground not in tuple(rules.WAIVERS):
        raise ValueError("Dieser Grund steht nicht in Art. 34 Abs. 3 DSGVO.")
    reason = _text(reason, "Eine Begründung")

    def action(db, recorded):
        item = _open_incident(db, incident_id)
        if not item["assessments"] or not rules.waiver_allowed(item["assessments"][-1]) or journal.letters_done(item):
            raise ValueError("Nach der letzten Einstufung ist keine Ausnahme nötig oder zulässig.")
        journal.insert(db, "incident_notices", {"incident_id": incident_id, "waiver": ground, "reason": reason, "content": "{}"}, actor, recorded)
        return _view(db, incident_id)
    return _write(action, path)


def close(incident_id, cause, actor, path=None):
    cause = _text(cause, "Die Ursache und was sie künftig verhindert")

    def action(db, recorded):
        item = _open_incident(db, incident_id)
        if open_duties := journal.duties(item):
            raise ValueError(f"Vor dem Abschluss fehlt noch: {', '.join(duty.label for duty in open_duties)}.")
        journal.insert(db, "incident_closures", {"incident_id": incident_id, "cause": cause}, actor, recorded)
        return _view(db, incident_id)
    return _write(action, path)


def detect(path=None):
    """Legt bei auffällig vielen gescheiterten Anmeldungen einen Vorfall an, ohne Namen zu speichern. Je Welle entsteht einer."""
    def action(db, recorded):
        if not oversight.may_run(db, INCIDENTS, rules.VERSION):
            return 0
        last = db.execute("""SELECT i.recorded_at, c.incident_id AS closed FROM incidents i LEFT JOIN incident_closures c ON c.incident_id = i.id
            WHERE i.recorded_by = ? ORDER BY i.id DESC LIMIT 1""", (journal.RULE,)).fetchone()
        if last and not last["closed"]:
            return 0
        since = (datetime.fromisoformat(recorded) - rules.LOGIN_WINDOW).isoformat(timespec="microseconds")
        failures, names = auth.failed_logins(max(since, last["recorded_at"]) if last else since)
        if failures < rules.LOGIN_FAILURES:
            return 0
        _insert(db, "Auffällig viele gescheiterte Anmeldungen", f"In der letzten Stunde scheiterten {failures} Anmeldungen mit {names} verschiedenen Benutzernamen. "
                "Zu prüfen ist, ob jemand Passwörter ausprobiert und ob eine Anmeldung gelang.", recorded, None, journal.RULE, recorded)
        return 1
    return 1, _write(action, path), 0


def remind(path=None, now=None):
    """Hält je Pflicht die zuletzt erreichte Erinnerung fest. Nach einer Pause der App entsteht nur diese eine."""
    def action(db, recorded):
        if not oversight.may_run(db, INCIDENTS, rules.VERSION):
            return 0, 0
        checked = sent = 0
        for item in journal.open_ones(db):
            for duty in journal.duties(item):
                checked += 1
                if step := rules.reminder_step(duty, now or recorded):
                    sent += db.execute("""INSERT OR IGNORE INTO incident_reminders (incident_id, duty, due_at, step, ruleset, recorded_by, recorded_at, effective_at)
                        VALUES (?, ?, ?, ?, ?, 'system', ?, ?)""", (item["id"], duty.code, duty.due_at, step, rules.VERSION, recorded, clock.business_day(recorded))).rowcount
        return checked, sent
    return (*_write(action, path), 0)


def _summary(item, now):
    latest = item["assessments"][-1] if item["assessments"] else None
    return {**{key: item[key] for key in ("id", "number", "title", "known_at", "state", "state_label", "recorded_by")}, "duties": _duties(item, now),
            "major": latest["major"] if latest else None, "risk": latest["risk"] if latest else None}


def _recurring(db, today):
    """Anzahl der Vorfälle der letzten sechs Monate. Gleiche Ursachen zusammen können schwerwiegend sein (Art. 8 Abs. 2 VO (EU) 2024/1772)."""
    start = clock.day_start(str(months_later(datetime.fromisoformat(today).date(), -rules.RECURRING_MONTHS)))
    return db.execute("SELECT COUNT(*) FROM incidents WHERE known_at >= ?", (start,)).fetchone()[0]


def _choices():
    return {"ruleset": rules.VERSION, "risks": rules.RISKS, "criteria": [{"code": code, "text": text, "provision": provision} for code, (text, provision) in rules.CRITERIA.items()],
            "waivers": [{"code": code, "text": text, "provision": provision} for code, (text, provision) in rules.WAIVERS.items()]}


def overview(path=None):
    with closing(open_store(path)) as db:
        now = clock.utc_now()
        return {"open": [_summary(item, now) for item in journal.open_ones(db)], "closed": [_summary(item, now) for item in journal.closed_ones(db, 50)],
                "recent": _recurring(db, clock.business_day(now))}


def details(incident_id, path=None):
    with closing(open_store(path)) as db:
        return _view(db, incident_id) | _choices()
