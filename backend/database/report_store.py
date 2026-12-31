"""Interner Quartalsbericht: Entwürfe erstellen, prüfen, freigeben oder zurückgeben, siehe docs/recht/quartalsbericht.md."""
from contextlib import closing

from . import clock
from .store import open_store
from ..modules.billing.payments import text_input
from ..modules.law_compliance_reporting.reports import draft, export, figures, journal, quarters
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import QUARTERLY_REPORTS
from ..modules.products.catalog import VERSIONS

SYSTEM = "system"


class UnknownReport(LookupError):
    pass


def _lines():
    return {version.product.id: version.product.line for version in VERSIONS.values()}


def _last_complete(recorded):
    return quarters.of_day(clock.business_day(recorded)).previous()


def _write(action, path):
    """Zahlen und Bericht entstehen in einer Schreibtransaktion, damit kein Eintrag zwischen Kenntnisstand und Berechnung fällt."""
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return action(db, clock.utc_now())


def _store(db, quarter, actor, recorded):
    versions = [item for item in journal.listed(db) if item["quarter"] == quarter.code]
    content = draft.build(db, quarter, recorded, _lines(), journal.of_quarter(db, quarter.previous().code))
    if versions and versions[0]["state"] in ("draft", "approved") and versions[0]["ruleset"] == figures.RULESET \
            and draft.values(journal.content(db, versions[0]["id"])) == draft.values(content):
        raise ValueError("Seit der letzten Fassung hat sich keine Zahl geändert.")
    text = draft.encoded(content)
    version = versions[0]["version"] + 1 if versions else 1
    number = journal.insert(db, "supervisory_reports", {"quarter": quarter.code, "version": version, "known_at": recorded, "ruleset": figures.RULESET,
                                                        "content": text, "content_sha256": draft.digest(text)}, actor, recorded)
    return {"id": number, "quarter": quarter.code, "version": version}


def draft_due(path=None):
    """Erstellt die Entwürfe aller beendeten Quartale nach dem letzten Bericht. Ohne Bericht beginnt er mit dem letzten Quartal.

    Liefert die Zahl der geprüften, neuen und gescheiterten Einträge. Es zählt der heutige Tag, weil der Kenntnisstand immer jetzt ist.
    """
    with closing(open_store(path)) as db:
        now = clock.utc_now()
        last, known = _last_complete(now), journal.listed(db)
        first = quarters.parse(known[0]["quarter"]).next() if known else last
        due = [quarter for quarter in quarters.between(first, last) if figures.has_contracts(db, quarter, now)]
    created = 0
    for quarter in due:
        try:
            created += _write(lambda db, recorded: _draft_once(db, quarter, recorded), path)
        except Exception as error:  # Ein gescheiterter Bericht hält den übrigen Tageslauf nicht auf. Spätere Quartale warten auf ihn.
            print(f"Quartalsbericht {quarter.code} fehlgeschlagen: {type(error).__name__}: {error}")
            return len(due), created, 1
    return len(due), created, 0


def _draft_once(db, quarter, recorded):
    if not oversight.may_run(db, QUARTERLY_REPORTS, figures.RULESET) or journal.of_quarter(db, quarter.code):
        return 0  # Inzwischen angehalten oder von einer Person erstellt
    _store(db, quarter, SYSTEM, recorded)
    return 1


def create(code, actor, path=None):
    """Neue Fassung mit heutigem Kenntnisstand, auf Wunsch einer Person."""
    quarter = quarters.parse(code)

    def action(db, recorded):
        if quarter > _last_complete(recorded):
            raise ValueError("Das Quartal ist noch nicht beendet.")
        if not figures.has_contracts(db, quarter, recorded):
            raise ValueError("Bis zum Ende dieses Quartals gab es keinen Vertrag.")
        return _store(db, quarter, actor, recorded)
    return _write(action, path)


def _find(db, report_id):
    found = next((item for item in journal.listed(db) if item["id"] == report_id), None)
    if found is None:
        raise UnknownReport("Bericht nicht gefunden.")
    return found


def decide(report_id, outcome, reason, actor, path=None):
    """Gibt die neueste Fassung frei oder zurück. Die Rolle prüft die Schnittstelle."""
    if outcome not in journal.OUTCOMES:
        raise ValueError("Bitte „Freigeben“ oder „Zurückgeben“ wählen.")
    reason = text_input(reason, "Eine Begründung", required=outcome == "returned")

    def action(db, recorded):
        found = _find(db, report_id)
        if not found["latest"]:
            raise ValueError("Zu diesem Quartal gibt es eine neuere Fassung.")
        if found["outcome"]:
            raise ValueError("Über diese Fassung ist bereits entschieden.")
        journal.insert(db, "supervisory_report_decisions", {"report_id": report_id, "outcome": outcome, "reason": reason}, actor, recorded)
        return {"id": report_id, "state": outcome}
    return _write(action, path)


def _with_labels(report):
    content = report["content"]
    return report | {"label": quarters.parse(report["quarter"]).label, "sections": figures.SECTIONS, "totals": export.totals(content["figures"]),
                     "meanings": {figure.code: figure.meaning for figure in figures.FIGURES}}


def overview(path=None):
    """Alle Fassungen und die Quartale, für die sich ein Entwurf erstellen lässt."""
    with closing(open_store(path)) as db:
        now = clock.utc_now()
        first, last = figures.first_day(db, now), _last_complete(now)
        possible = [quarter for quarter in quarters.between(quarters.of_day(first), last)] if first else []
        return {"reports": [item | {"label": quarters.parse(item["quarter"]).label} for item in journal.listed(db)],
                "quarters": [{"code": quarter.code, "label": quarter.label} for quarter in reversed(possible)]}


def details(report_id, path=None):
    with closing(open_store(path)) as db:
        found = _find(db, report_id)
        return _with_labels(found | {"content": journal.content(db, report_id)})


def recheck(report_id, path=None):
    """Rechnet mit dem gespeicherten und mit dem heutigen Kenntnisstand nach. Speichert nichts."""
    with closing(open_store(path)) as db:
        found, now = _find(db, report_id), clock.utc_now()
        if found["ruleset"] != figures.RULESET:
            raise ValueError("Die Fassung entstand nach einer früheren Regelversion und lässt sich nicht mehr nachrechnen.")
        stored, quarter = journal.content(db, report_id), quarters.parse(found["quarter"])
        same, today = (draft.differences(stored, draft.build(db, quarter, known_at, _lines())) for known_at in (found["known_at"], now))
        return {"id": report_id, "checked_at": now, "intact": draft.digest(draft.encoded(stored)) == found["content_sha256"], "reproduced": not same, "deviations": same, "changes": today}


def csv_file(report_id, path=None):
    report = details(report_id, path)
    return export.file_name(report), export.csv_file(report)
