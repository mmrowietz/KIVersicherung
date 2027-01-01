"""Sanktionsprüfung: Liste abrufen, Namen prüfen und Treffer klären. Ohne aktuelle Prüfung entsteht kein Zahlungsauftrag."""
import os
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from . import clock
from .store import open_store
from ..modules.claims import models
from ..modules.customers import identity
from ..modules.customers.privacy.inventory import ERASED
from ..modules.oversight import journal as oversight
from ..modules.oversight import register
from ..modules.sanctions import journal, list_file, matching

ACTOR = "Regel"
RULESET = matching.RULESET
SOURCE = "KIV_SANCTIONS_LIST"  # Pfad einer anderen Liste, sonst gilt die mitgelieferte erfundene
BATCH = 200


class UnknownHit(ValueError):
    pass


@dataclass(frozen=True)
class Payee:
    """Wer geprüft wird. ``subject`` trennt gleichnamige Personen, damit ein Ausschluss nur für eine gilt."""
    subject: str
    names: tuple
    birth_date: str | None = None
    customer_id: str | None = None
    claim_id: str | None = None  # Empfänger einer Schadenzahlung, der nicht der Kunde ist


class Held(ValueError):
    """Die Zahlung darf das System nicht verlassen. ``payees`` werden nach dem Abbruch des Vorgangs noch einmal geprüft und gespeichert."""

    def __init__(self, message, payees=()):
        super().__init__(message)
        self.payees = payees


def _read():
    """Inhalt der Liste. Später holt hier ein Abruf die Liste der EU."""
    return list_file.read(Path(os.environ.get(SOURCE) or list_file.DEMO).read_bytes())


def refresh(path=None, actor=ACTOR):
    """Holt die Liste und hält den Abruf fest. Liefert, ob sie sich geändert hat."""
    content = _read()
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        return journal.adopt(db, content, list_file.FORMAT, actor, clock.utc_now())


def ensure_current(path=None):
    """Vor jeder Zahlung: Der letzte Abruf muss von heute sein. Ein Fehler hält die Zahlung an."""
    with closing(open_store(path)) as db:
        known = journal.current_list(db)
    if known is None or known["refreshed_on"] != clock.today():
        try:
            refresh(path)
        except (OSError, ValueError) as error:
            raise Held(f"Die Sanktionsliste lässt sich nicht abrufen. Bis dahin wird nichts ausgezahlt. ({error})") from None


_last = {}  # Zwischenspeicher für die geltende Liste. Prüfsumme und erste Nummer bestimmen ihre Einträge eindeutig.


def _search(db, current):
    first = db.execute("SELECT MIN(id) FROM sanctions_entries WHERE list_id = ?", (current["id"],)).fetchone()[0]
    key = current["sha256"], first
    if key not in _last:
        _last.clear()
        _last[key] = matching.Index(journal.entries(db, current["id"]))
    return _last[key]


def customer(db, customer_id, *other_names):
    """Ein Kunde mit Name und Geburtsdatum, dazu etwa ein abweichender Kontoinhaber."""
    root = identity.canonical(db, customer_id)
    current = identity.version_at(db, root) or {}
    name = f"{current.get('first_name', '')} {current.get('last_name', '')}".strip()
    return Payee(f"customer:{root}", tuple(dict.fromkeys(filter(None, (name, *other_names)))), current.get("birth_date"), root)


def _examine(db, payee, purpose, current, recorded):
    found = {}
    for name in payee.names:
        for entry, listed, rule in _search(db, current).search(name):
            found.setdefault(entry["id"], (name, entry, listed, rule))
    blocked = purpose == "payment" and bool(payee.customer_id) and journal.frozen(db, payee.customer_id, current["id"])
    return journal.record_check(db, purpose, payee, journal.person_key(payee.subject, payee.names, payee.birth_date), list(found.values()), blocked, current["id"], ACTOR, recorded)


def _usable_list(db, recorded):
    if not oversight.may_run(db, register.SANCTIONS, RULESET):
        raise Held("Die Sanktionsprüfung ist angehalten oder nicht freigegeben. Bis dahin wird nichts ausgezahlt.")
    current = journal.current_list(db)
    if current is None or current["refreshed_on"] != clock.business_day(recorded):
        raise Held("Die Sanktionsliste ist nicht von heute. Bis zum nächsten Abruf wird nichts ausgezahlt.")
    return current


def require_clear(db, payees, recorded):
    """Prüft alle Beteiligten einer Zahlung und liefert die Nummer der Prüfung des ersten, des Empfängers."""
    current = _usable_list(db, recorded)
    checks = [_examine(db, payee, "payment", current, recorded) for payee in payees]
    if any(check["outcome"] == "held" for check in checks):
        raise Held("Die Zahlung ist angehalten. Ein Name stimmt mit der Sanktionsliste überein, eine Person mit der Rolle legal klärt das heute.", tuple(payees))
    return checks[0]["id"]


def note(held, path=None):
    """Hält Prüfung und Treffer einer angehaltenen Zahlung fest, deren Vorgang zurückgerollt wurde."""
    if held.payees:
        with closing(open_store(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            recorded = clock.utc_now()
            current = _usable_list(db, recorded)
            for payee in held.payees:
                _examine(db, payee, "payment", current, recorded)


def guarded(path, action):
    """Führt einen Vorgang mit Auszahlung aus. Wird er angehalten, bleibt nichts davon außer dem Treffer."""
    ensure_current(path)
    try:
        return action()
    except Held as held:
        note(held, path)
        raise


def _roots(db):
    return [row[0] for row in db.execute("""SELECT c.id FROM customers c WHERE NOT EXISTS (
        SELECT 1 FROM customer_merges m LEFT JOIN customer_merge_reversals r ON r.merge_id = m.id WHERE m.source_id = c.id AND r.id IS NULL) ORDER BY c.id""")]


def screen_customers(path=None):
    """Tageslauf: ruft die Liste ab und prüft alle Kunden, deren heutige Angaben noch nicht mit ihr verglichen sind."""
    try:
        changed = refresh(path)
    except (OSError, ValueError) as error:
        print(f"Sanktionsliste: {type(error).__name__}: {error}")
        return 0, 0, 1
    checked = new = failed = 0
    with closing(open_store(path)) as db:
        roots = _roots(db)
        for start in range(0, len(roots), BATCH):
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    recorded = clock.utc_now()
                    current = _usable_list(db, recorded)
                    for root in roots[start:start + BATCH]:
                        payee = customer(db, root)
                        if payee.names in ((), (ERASED,)) or journal.checked(db, journal.person_key(payee.subject, payee.names, payee.birth_date), current["id"]):
                            continue
                        new += len(_examine(db, payee, "screening", current, recorded)["new_hits"])
                        checked += 1
            except Exception as error:  # Die übrigen Kunden werden trotzdem geprüft.
                failed += 1
                print(f"Sanktionsprüfung: {type(error).__name__}: {error}")
    return checked + changed, new, failed


def overview(db):
    return {"list": journal.current_list(db), "ruleset": RULESET, "authority": journal.AUTHORITY, "hits": journal.hits(db)}


def _change(hit_id, action, path):
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        found = journal.hits(db, hit_id=hit_id)
        if not found:
            raise UnknownHit("Diesen Treffer gibt es nicht.")
        action(db, found[0], clock.utc_now())
        return journal.hits(db, hit_id=hit_id)[0]


def decide_hit(hit_id, outcome, reason, actor, path=None):
    """Ein bestätigter Treffer bleibt angehalten. Er lässt sich nachträglich ausschließen und umgekehrt, jede Entscheidung bleibt gespeichert."""
    if outcome not in journal.OUTCOMES:
        raise ValueError("Bitte den Treffer bestätigen oder ausschließen.")
    reason = models.text(reason, "Eine Begründung", models.MAX_SHORT, required=True)

    def action(db, hit, recorded):
        if hit["outcome"] == outcome:
            raise ValueError(f"Der Treffer ist bereits {journal.OUTCOMES[outcome]}.")
        if hit["report"] and outcome == "excluded":
            raise ValueError("Der Treffer ist schon gemeldet. Bitte zuerst die Behörde unterrichten und den Fall dort klären.")
        journal.decide(db, hit_id, outcome, reason, actor, recorded)
    return _change(hit_id, action, path)


def report_hit(hit_id, submitted_on, actor, path=None):
    """Hält fest, dass eine Person den bestätigten Treffer gemeldet hat. Die App sendet selbst nichts."""
    submitted_on = clock.effective_date(submitted_on)

    def action(db, hit, recorded):
        if hit["outcome"] != "confirmed":
            raise ValueError("Gemeldet wird nur ein bestätigter Treffer.")
        if hit["report"]:
            raise ValueError("Die Meldung ist bereits eingetragen.")
        if not hit["effective_at"] <= submitted_on <= clock.business_day(recorded):
            raise ValueError("Der Tag der Meldung liegt zwischen dem Treffer und heute.")
        journal.report(db, hit_id, submitted_on, actor, recorded)
    return _change(hit_id, action, path)
