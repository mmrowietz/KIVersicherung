"""Beschlüsse der Geschäftsleitung und Besetzung der Schlüsselfunktionen, siehe docs/betrieb/schluesselfunktionen.md."""
import json
from contextlib import closing

from . import clock
from .store import open_store
from ..auth import service as auth
from ..modules.billing.payments import text_input
from ..modules.governance import journal
from ..modules.governance.register import (APPOINTMENT, APPROVALS, DISMISSAL, ELSEWHERE, FUNCTIONS, KINDS, MAX_CONTENT, MAX_TITLE, MISSING, STAFFING, VERSION, conflicts)


class UnknownResolution(LookupError):
    pass


def _accounts():
    """Vergebene Rollen je aktivem Konto ohne Kundenkonten. Auch ein noch nicht freigegebenes Recht zählt."""
    return {user["username"]: set(user["roles"].split(",")) for user in auth.list_users()
            if not user["disabled_at"] and "customer" not in user["roles"].split(",")} if auth.auth_path().is_file() else {}


def _long(value, label, limit):
    if not isinstance(value, str) or not (value := value.strip()):
        raise ValueError(f"{label} wird benötigt.")
    if len(value) > limit:
        raise ValueError(f"{label} darf höchstens {limit} Zeichen enthalten.")
    return value


def _require_suitable(details, accounts):
    for label, name in (("Person", details["person"]), ("Vertretung", details["deputy"])):
        if name is None:
            continue
        if name not in accounts:
            raise ValueError(f"{label}: {name} hat kein aktives Konto.")
        if found := conflicts(details["function"], accounts[name]):
            raise ValueError(f"{label} {name}: {' '.join(found)}")


def _function(payload):
    if payload.get("function") not in tuple(FUNCTIONS):
        raise ValueError("Diese Schlüsselfunktion gibt es nicht.")
    return payload["function"]


def _staffing(kind, payload, items, today):
    """Angaben zu einer Besetzung oder Abberufung und der Titel des Beschlusses."""
    function = _function(payload)
    starts_on = clock.effective_date(payload.get("starts_on"))
    if starts_on < today:
        raise ValueError("Der Beginn darf nicht in der Vergangenheit liegen.")
    title = FUNCTIONS[function].title
    if kind == DISMISSAL:
        current = next((entry for entry in journal.terms(items, today)[function] if entry["state"] != "ended"), None)
        if current is None:
            raise ValueError("Diese Funktion ist nicht besetzt.")
        return {"function": function, "person": current["person"], "deputy": current["deputy"], "starts_on": starts_on}, f"Abberufung: {title}"
    person, deputy = text_input(payload.get("person"), "Die Person", required=True), text_input(payload.get("deputy"), "Die Vertretung")
    if person == deputy:
        raise ValueError("Person und Vertretung müssen verschieden sein.")
    details = {"function": function, "person": person, "deputy": deputy, "starts_on": starts_on}
    _require_suitable(details, _accounts())
    return details, f"Besetzung: {title}"


def propose(payload, actor, path=None):
    """Legt einen Beschluss zur Abstimmung vor. ``content`` ist der Wortlaut, bei einer Besetzung der Nachweis der Eignung."""
    kind = payload.get("kind")
    if kind not in tuple(KINDS):
        raise ValueError("Diese Art von Beschluss gibt es nicht.")
    allowed = {"kind", "content"} | ({"function", "starts_on"} | ({"person", "deputy"} if kind == APPOINTMENT else set()) if kind in STAFFING else {"title"})
    if set(payload) - allowed:
        raise ValueError("Die Angaben enthalten unbekannte Felder.")
    content = _long(payload.get("content"), "Der Nachweis der Eignung" if kind == APPOINTMENT else "Der Wortlaut", MAX_CONTENT)
    if MISSING in content:
        raise ValueError(f"Im Wortlaut fehlen noch Angaben, markiert mit „{MISSING}“.")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        items, today = journal.resolutions(db), clock.business_day(recorded)
        if kind in STAFFING:
            details, title = _staffing(kind, payload, items, today)
            if any(item["state"] == "open" and item["kind"] in STAFFING and item["details"]["function"] == details["function"] for item in items):
                raise ValueError("Zu dieser Funktion wartet schon ein Beschluss auf die Abstimmung.")
        else:
            details, title = {}, _long(payload.get("title"), "Der Titel", MAX_TITLE)
        return journal.find(db, submit(db, kind, title, content, details, actor, recorded))


def submit(db, kind, title, content, details, actor, recorded):
    """Speichert die Vorlage in der Transaktion des Aufrufers und liefert ihre Nummer."""
    return journal.insert(db, "governance_resolutions", {
        "kind": kind, "title": title, "content": content, "details": json.dumps(details, ensure_ascii=False, sort_keys=True),
        "content_sha256": journal.digest(kind, title, content, details), "ruleset": VERSION}, actor, recorded)


def _find(db, resolution_id):
    if (found := journal.find(db, resolution_id)) is None:
        raise UnknownResolution("Beschluss nicht gefunden.")
    return found


def vote(resolution_id, outcome, reason, actor, path=None):
    """Stimme eines Mitglieds der Geschäftsleitung. Die Rolle prüft die Schnittstelle."""
    if outcome not in tuple(journal.OUTCOMES):
        raise ValueError("Bitte „Zustimmen“ oder „Ablehnen“ wählen.")
    reason = text_input(reason, "Eine Begründung", required=outcome == "rejected")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        item = _find(db, resolution_id)
        if item["state"] != "open":
            raise ValueError("Über diesen Beschluss ist bereits entschieden.")
        if any(cast["recorded_by"] == actor for cast in item["votes"]):
            raise ValueError("Den Beschluss braucht eine zweite Person der Geschäftsleitung.")
        if item["kind"] in STAFFING and actor in (item["details"]["person"], item["details"]["deputy"]):
            raise ValueError("Über die eigene Besetzung stimmt niemand selbst ab.")
        if item["content_sha256"] != journal.digest(item["kind"], item["title"], item["content"], item["details"]):
            raise ValueError("Die Prüfsumme passt nicht zum Wortlaut. Bitte den Beschluss neu vorlegen.")
        if outcome == "approved" and item["kind"] == APPOINTMENT:
            _require_suitable(item["details"], _accounts())  # Rollen können sich seit dem Vorschlag geändert haben
        journal.insert(db, "governance_votes", {"resolution_id": resolution_id, "outcome": outcome, "reason": reason}, actor, clock.utc_now())
        return journal.find(db, resolution_id)


def notify(resolution_id, submitted_on, reference, actor, path=None):
    """Hält fest, wann ein Wechsel der Behörde angezeigt wurde. Die App sendet selbst nichts."""
    submitted_on, reference = clock.effective_date(submitted_on), text_input(reference, "Das Zeichen der Behörde")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        item, recorded = _find(db, resolution_id), clock.utc_now()
        if item["state"] != "adopted" or item["kind"] not in STAFFING:
            raise ValueError("Anzuzeigen sind nur beschlossene Besetzungen und Abberufungen.")
        if item["notice"]:
            raise ValueError("Die Anzeige ist bereits eingetragen.")
        if not clock.business_day(item["decided_at"]) <= submitted_on <= clock.business_day(recorded):
            raise ValueError("Der Tag der Anzeige liegt zwischen dem Beschluss und heute.")
        journal.insert(db, "governance_notices", {"resolution_id": resolution_id, "submitted_on": submitted_on, "reference": reference}, actor, recorded)
        return journal.find(db, resolution_id)


def _problems(function, entry, accounts):
    """Widersprüche, die erst nach dem Beschluss entstanden sind, etwa durch eine neue Rolle oder ein gesperrtes Konto."""
    found = []
    for name in filter(None, (entry["person"], entry["deputy"])):
        found += [f"{name}: {text}" for text in (conflicts(function, accounts[name]) if name in accounts else ["Das Konto ist nicht mehr aktiv."])]
    return found


def unfit(db, today):
    """Besetzte Funktionen mit einem Widerspruch, als Paare aus Kennung und Gründen."""
    accounts = None
    for code, entries in journal.terms(journal.resolutions(db), today).items():
        for entry in entries:
            if entry["state"] == "active":
                accounts = _accounts() if accounts is None else accounts
                if found := _problems(code, entry, accounts):
                    yield code, found


def overview(path=None):
    accounts = _accounts()
    with closing(open_store(path)) as db:
        items, today = journal.resolutions(db), clock.today()
    staffed = journal.terms(items, today)
    return {"ruleset": VERSION, "approvals": APPROVALS, "resolutions": items, "elsewhere": [{"title": title, "href": href} for title, href in ELSEWHERE],
            "kinds": [{"code": code, "label": label, "provisions": provisions, "staffing": code in STAFFING} for code, (label, provisions) in KINDS.items()],
            "functions": [{"code": code, "title": function.title, "task": function.task, "provisions": function.provisions, "authority": function.authority,
                           "notice": function.notice, "terms": staffed[code],
                           "problems": [text for entry in staffed[code] if entry["state"] == "active" for text in _problems(code, entry, accounts)],
                           "candidates": sorted(name for name, roles in accounts.items() if not conflicts(code, roles))} for code, function in FUNCTIONS.items()]}
