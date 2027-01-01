"""Gesundheitsakten in ``health.db``, getrennt vom Vertragsbestand.

Lesen und schreiben kann nur, wer von der Geschäftsleitung zugelassen und für den Schaden zuständig ist. Jeder Zugriff steht im Protokoll, auch ein
abgewiesener. Der Explorer, die Suche, die KI und die allgemeine Schadenakte öffnen diese Datenbank nie.
"""
import hashlib
from contextlib import closing
from uuid import uuid4

from . import clock
from .own_files import OwnDatabase, immutable
from .paths import health_path
from .store import open_store
from ..modules.claims import models, repository
from ..modules.customers import identity
from ..modules.customers.privacy import erasure_journal
from ..modules.documents import attachments, file_checks
from ..modules.injuries import health

INJURY, MAX_DOCUMENTS = "personal_injury", 50
_BY = "recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL"
_CASE = "case_id INTEGER NOT NULL REFERENCES health_cases(id) ON DELETE CASCADE"
_PERSONAL = ("health_cases", "health_members", "health_entries", "health_consents", "health_consent_endings", "health_documents", "health_releases", "health_access")

_V1 = f"""
CREATE TABLE health_staff (id INTEGER PRIMARY KEY, person TEXT NOT NULL, outcome TEXT NOT NULL CHECK (outcome IN ('admitted', 'ended')), reason TEXT NOT NULL, {_BY});
CREATE TABLE health_cases (id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL, position INTEGER NOT NULL, ruleset TEXT NOT NULL, {_BY}, UNIQUE (claim_id, position));
CREATE TABLE health_members (id INTEGER PRIMARY KEY, {_CASE}, person TEXT NOT NULL, outcome TEXT NOT NULL CHECK (outcome IN ('granted', 'revoked')), reason TEXT NOT NULL, {_BY});
CREATE INDEX health_members_case ON health_members(case_id, id);
CREATE TABLE health_entries (id INTEGER PRIMARY KEY, {_CASE}, kind TEXT NOT NULL, content TEXT NOT NULL, {_BY});
CREATE INDEX health_entries_case ON health_entries(case_id);
CREATE TABLE health_consents (
    id INTEGER PRIMARY KEY, {_CASE}, scope TEXT NOT NULL CHECK (scope IN ('single', 'general')), source TEXT NOT NULL, informed_on TEXT NOT NULL, given_on TEXT NOT NULL,
    notice TEXT NOT NULL, {_BY}, CHECK (informed_on <= given_on)
);
CREATE INDEX health_consents_case ON health_consents(case_id);
CREATE TABLE health_consent_endings (consent_id INTEGER PRIMARY KEY REFERENCES health_consents(id) ON DELETE CASCADE, reason TEXT NOT NULL, {_BY});
CREATE TABLE health_documents (
    id TEXT PRIMARY KEY, {_CASE}, origin TEXT NOT NULL CHECK (origin IN ('injured', 'provider')), consent_id INTEGER REFERENCES health_consents(id) ON DELETE CASCADE,
    file_name TEXT NOT NULL, media_type TEXT NOT NULL, size INTEGER NOT NULL, sha256 TEXT NOT NULL, content BLOB NOT NULL, scanner TEXT, ruleset TEXT NOT NULL, {_BY},
    UNIQUE (case_id, sha256), CHECK ((origin = 'provider') = (consent_id IS NOT NULL))
);
CREATE TABLE health_releases (id INTEGER PRIMARY KEY, document_id TEXT NOT NULL REFERENCES health_documents(id) ON DELETE CASCADE, commission TEXT NOT NULL, {_BY}, UNIQUE (document_id, commission));
CREATE TABLE health_access (
    id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL, position INTEGER NOT NULL, action TEXT NOT NULL, outcome TEXT NOT NULL CHECK (outcome IN ('allowed', 'refused')), subject TEXT, {_BY}
);
CREATE INDEX health_access_claim ON health_access(claim_id, id);
CREATE TRIGGER health_document_needs_consent BEFORE INSERT ON health_documents WHEN NEW.origin = 'provider' AND (
    NOT EXISTS (SELECT 1 FROM health_consents WHERE id = NEW.consent_id AND case_id = NEW.case_id) OR EXISTS (SELECT 1 FROM health_consent_endings WHERE consent_id = NEW.consent_id)
    OR EXISTS (SELECT 1 FROM health_consents c JOIN health_documents d ON d.consent_id = c.id WHERE c.id = NEW.consent_id AND c.scope = 'single'))
BEGIN SELECT RAISE(ABORT, 'Ohne gültige Einwilligung keine Unterlage.'); END;
""" + immutable(("health_staff",), "Zulassungen werden nicht geändert.") + "".join(f"""
CREATE TRIGGER {table}_no_update BEFORE UPDATE ON {table}
BEGIN SELECT RAISE(ABORT, 'Einträge der Gesundheitsakte werden nicht geändert.'); END;""" for table in _PERSONAL)

_DATABASE = OwnDatabase(health_path, (_V1,), "Die Datenbank der Gesundheitsakten")
reading = _DATABASE.reading


class UnknownCase(LookupError):
    pass


class Refused(PermissionError):
    """Nicht zuständig. Der Versuch steht im Protokoll."""


def writing():
    """Die Datei kann nur der Besitzer lesen."""
    path = health_path()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o600)
    return _DATABASE.writing()


def _insert(db, table, values, actor):
    values = {**values, "recorded_by": actor, "recorded_at": clock.utc_now()}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' * len(values))})", tuple(values.values())).lastrowid


def _latest(db, table, wanted, where="1", params=()):
    """Personen, deren letzter Eintrag ``wanted`` lautet."""
    return sorted(row["person"] for row in db.execute(f"""SELECT person, outcome FROM {table} t WHERE {where} AND id = (
        SELECT MAX(id) FROM {table} WHERE person = t.person AND {where})""", (*params, *params)) if row["outcome"] == wanted)


def staff(db):
    return _latest(db, "health_staff", "admitted") if db else []


def _members(db, case_id):
    """Zuständige, deren Zulassung noch gilt."""
    admitted = set(staff(db))
    return [person for person in _latest(db, "health_members", "granted", "case_id = ?", (case_id,)) if person in admitted]


def _case(db, claim_id, position):
    return db and db.execute("SELECT * FROM health_cases WHERE claim_id = ? AND position = ?", (claim_id, position)).fetchone()


def _enter(claim_id, position, actor, action, subject=None):
    """Prüft die Zuständigkeit und hält den Zugriff fest, bevor etwas gelesen oder geschrieben wird."""
    with writing() as db:
        case = _case(db, claim_id, position)
        if case is None:
            raise UnknownCase("Gesundheitsakte nicht gefunden.")
        allowed = actor in _members(db, case["id"])
        _insert(db, "health_access", {"claim_id": claim_id, "position": position, "action": action, "outcome": "allowed" if allowed else "refused", "subject": subject}, actor)
    if not allowed:
        raise Refused("Diese Gesundheitsakte lesen nur die dafür Zuständigen. Der Versuch ist gespeichert.")
    return case["id"]


def admit(person, outcome, reason, actor, suitable):
    """Die Geschäftsleitung lässt Personen zu oder beendet die Zulassung. ``suitable`` sind aktive Konten mit Zugang zur internen Steuerung."""
    if outcome not in ("admitted", "ended"):
        raise ValueError("Bitte „Zulassen“ oder „Beenden“ wählen.")
    reason = models.text(reason, "Die Begründung", models.MAX_SHORT, required=True)
    if person == actor:
        raise ValueError("Über die eigene Zulassung entscheidet eine andere Person.")
    with writing() as db:
        known = person in staff(db)
        if outcome == "admitted" and (known or person not in suitable):
            raise ValueError("Diese Person ist schon zugelassen." if known else "Diese Person hat kein aktives Konto für die interne Steuerung.")
        if outcome == "ended" and not known:
            raise ValueError("Diese Person ist nicht zugelassen.")
        _insert(db, "health_staff", {"person": person, "outcome": outcome, "reason": reason}, actor)


def _injury(claim_id, position, path):
    with closing(open_store(path)) as db:
        claim = repository.get(db, claim_id)
        item = next((entry for entry in claim["items"] if entry["position"] == position), None)
        if item is None or item["damage_kind"] != INJURY:
            raise ValueError("Eine Gesundheitsakte gehört zu einem Personenschaden.")
        return claim


def open_case(claim_id, position, actor, path=None):
    """Legt die Akte an. Das kann nur, wer zugelassen ist und den Schaden prüft. Diese Person ist zuerst allein zuständig."""
    claim = _injury(claim_id, position, path)
    with writing() as db:
        admitted = actor in staff(db)
        if admitted and claim["reviewer"] == actor:
            if _case(db, claim_id, position):
                raise ValueError("Zu diesem Teilschaden gibt es schon eine Gesundheitsakte.")
            number = _insert(db, "health_cases", {"claim_id": claim_id, "position": position, "ruleset": health.VERSION}, actor)
            _insert(db, "health_members", {"case_id": number, "person": actor, "outcome": "granted", "reason": "Akte angelegt"}, actor)
        _insert(db, "health_access", {"claim_id": claim_id, "position": position, "action": "open", "outcome": "allowed" if admitted and claim["reviewer"] == actor else "refused", "subject": None}, actor)
    if not admitted:
        raise Refused("Gesundheitsakten bearbeiten nur Personen, die die Geschäftsleitung dafür zugelassen hat.")
    if claim["reviewer"] != actor:
        raise ValueError("Bitte den Schaden zuerst selbst in Prüfung nehmen.")


def _consents(db, case_id):
    return [dict(row) | {"problem": health.usable(row)} for row in db.execute("""SELECT c.*, e.reason AS end_reason, e.recorded_at AS ended_at,
        (SELECT COUNT(*) FROM health_documents WHERE consent_id = c.id) AS documents FROM health_consents c LEFT JOIN health_consent_endings e ON e.consent_id = c.id
        WHERE c.case_id = ? ORDER BY c.id""", (case_id,))]


def read(claim_id, position, actor):
    """Inhalt der Akte. Schon das Öffnen ist ein Zugriff."""
    case_id = _enter(claim_id, position, actor, "read")
    with reading() as db:
        return {"claim_id": claim_id, "position": position, "members": _members(db, case_id), "consents": _consents(db, case_id), "notice": health.NOTICE,
                "entries": [dict(row, kind_label=health.ENTRIES[row["kind"]]) for row in db.execute("SELECT * FROM health_entries WHERE case_id = ? ORDER BY id", (case_id,))],
                "documents": [dict(row, origin_label=health.ORIGINS[row["origin"]], released_for=[found[0] for found in db.execute("SELECT commission FROM health_releases WHERE document_id = ? ORDER BY id", (row["id"],))])
                              for row in db.execute("SELECT id, origin, consent_id, file_name, media_type, size, recorded_by, recorded_at FROM health_documents WHERE case_id = ? ORDER BY recorded_at, id", (case_id,))]}


def add_entry(claim_id, position, kind, content, actor):
    values = health.read_entry(kind, content)
    case_id = _enter(claim_id, position, actor, "entry")
    with writing() as db:
        _insert(db, "health_entries", {"case_id": case_id, **values}, actor)


def add_consent(claim_id, position, scope, source, informed_on, given_on, actor):
    values = health.read_consent(scope, source, informed_on, given_on, clock.today())
    case_id = _enter(claim_id, position, actor, "consent")
    with writing() as db:
        _insert(db, "health_consents", {"case_id": case_id, **values, "notice": health.NOTICE}, actor)


def _consent(db, case_id, consent_id):
    found = next((item for item in _consents(db, case_id) if item["id"] == consent_id), None)
    if found is None:
        raise ValueError("Diese Einwilligung gibt es nicht.")
    return found


def withdraw_consent(claim_id, position, consent_id, reason, actor):
    """Ab sofort keine Unterlagen mehr von dieser Stelle. Vorhandene bleiben, soweit sie für Rechtsansprüche nötig sind."""
    reason = models.text(reason, "Wie der Widerruf einging", models.MAX_SHORT, required=True)
    case_id = _enter(claim_id, position, actor, "withdrawal")
    with writing() as db:
        if _consent(db, case_id, consent_id)["ended_at"]:
            raise ValueError("Diese Einwilligung ist schon widerrufen.")
        _insert(db, "health_consent_endings", {"consent_id": consent_id, "reason": reason}, actor)


def set_member(claim_id, position, person, outcome, reason, actor, management=False):
    """Zuständige ändert, wer selbst zuständig ist. Die Geschäftsleitung kann das auch, liest dadurch aber nichts."""
    if outcome not in ("granted", "revoked"):
        raise ValueError("Bitte „Eintragen“ oder „Entfernen“ wählen.")
    reason = models.text(reason, "Die Begründung", models.MAX_SHORT, required=True)
    if management:
        with writing() as db:
            case = _case(db, claim_id, position)
            if case is None:
                raise UnknownCase("Gesundheitsakte nicht gefunden.")
            case_id = case["id"]
            if person == actor and outcome == "granted":
                raise ValueError("Sich selbst trägt niemand als zuständig ein.")
            _insert(db, "health_access", {"claim_id": claim_id, "position": position, "action": "members", "outcome": "allowed", "subject": person}, actor)
    else:
        case_id = _enter(claim_id, position, actor, "members", person if isinstance(person, str) else None)
    with writing() as db:
        known = person in _members(db, case_id)
        if outcome == "granted" and (known or person not in staff(db)):
            raise ValueError("Diese Person ist schon zuständig." if known else "Diese Person ist nicht für Gesundheitsakten zugelassen.")
        if outcome == "revoked" and not known:
            raise ValueError("Diese Person ist nicht zuständig.")
        _insert(db, "health_members", {"case_id": case_id, "person": person, "outcome": outcome, "reason": reason}, actor)


def add_document(claim_id, position, consent_id, name, data, actor):
    """Prüft Typ, Inhalt und Einwilligung. Eine beanstandete Datei wird nicht gespeichert. ``consent_id`` fehlt bei Unterlagen der verletzten Person selbst."""
    details = attachments.read(name, data)
    case_id = _enter(claim_id, position, actor, "upload")
    try:
        outcome, reason, scanner = file_checks.check(details["media_type"], data)
    except file_checks.CheckUnavailable:
        raise ValueError("Der Virenscanner antwortet nicht. Bitte später erneut versuchen.") from None
    if outcome != "released":
        raise ValueError(reason)
    with writing() as db:
        if consent_id is not None and (problem := _consent(db, case_id, consent_id)["problem"]):
            raise ValueError(problem)
        if db.execute("SELECT COUNT(*) FROM health_documents WHERE case_id = ?", (case_id,)).fetchone()[0] >= MAX_DOCUMENTS:
            raise ValueError(f"Hier sind höchstens {MAX_DOCUMENTS} Unterlagen möglich.")
        if db.execute("SELECT 1 FROM health_documents WHERE case_id = ? AND sha256 = ?", (case_id, details["sha256"])).fetchone():
            raise ValueError("Diese Datei ist hier bereits gespeichert.")
        _insert(db, "health_documents", {"id": str(uuid4()), "case_id": case_id, "origin": "injured" if consent_id is None else "provider", "consent_id": consent_id, **details,
                                         "content": data, "scanner": scanner, "ruleset": file_checks.RULESET}, actor)


def _document(db, case_id, document_id):
    row = db.execute("SELECT * FROM health_documents WHERE case_id = ? AND id = ?", (case_id, document_id)).fetchone()
    if row is None:
        raise UnknownCase("Unterlage nicht gefunden.")
    return row


def download(claim_id, position, document_id, actor):
    """``(Inhalt, Typ, neutraler Name)``."""
    case_id = _enter(claim_id, position, actor, "download", document_id)
    with reading() as db:
        row = _document(db, case_id, document_id)
        if hashlib.sha256(row["content"]).hexdigest() != row["sha256"]:
            raise ValueError("Die Datei passt nicht zu ihrer Prüfsumme und wird nicht ausgegeben.")
        return row["content"], row["media_type"], f"unterlage-{clock.business_day(row['recorded_at'])}-{row['id'][:8]}.{file_checks.extension(row['media_type'])}"


def require_releasable(claim_id, position, document_ids, actor):
    """Nur Zuständige wählen Unterlagen für ein medizinisches Gutachten aus."""
    case_id = _enter(claim_id, position, actor, "release")
    with reading() as db:
        for document_id in document_ids:
            _document(db, case_id, document_id)


def release(document_ids, commission, actor):
    with writing() as db:
        for document_id in document_ids:
            _insert(db, "health_releases", {"document_id": document_id, "commission": commission}, actor)


def status(claim_id):
    """Ob es Akten gibt und wer zuständig ist, ohne Inhalt. Dafür ist kein Zugriff auf Gesundheitsdaten nötig."""
    with reading() as db:
        return {row["position"]: {"members": _members(db, row["id"]), "opened_on": clock.business_day(row["recorded_at"])} for row in db.execute(
            "SELECT * FROM health_cases WHERE claim_id = ? ORDER BY position", (claim_id,)).fetchall()} if db else {}


def unattended():
    """Akten, die gerade niemand öffnen kann."""
    with reading() as db:
        return [(row["claim_id"], row["position"]) for row in db.execute("SELECT * FROM health_cases ORDER BY id").fetchall() if not _members(db, row["id"])] if db else []


def admissions():
    with reading() as db:
        return {"staff": staff(db), "history": [dict(row) for row in db.execute("SELECT * FROM health_staff ORDER BY id DESC")] if db else []}


def access_log(limit=500):
    """Protokoll der Zugriffe für Geschäftsleitung, Revision und Datenschutz. Es nennt keine Gesundheitsdaten."""
    with reading() as db:
        return [dict(row, action_label=health.ACTIONS[row["action"]]) for row in db.execute("SELECT * FROM health_access ORDER BY id DESC LIMIT ?", (limit,))] if db else []


def discard_erased(path=None):
    """Folge eines freigegebenen Löschlaufs: Akten zu Schäden, deren Vertragsdaten gelöscht sind, samt Protokoll."""
    with reading() as db:
        claims = {row["claim_id"] for row in db.execute("SELECT claim_id FROM health_cases UNION SELECT claim_id FROM health_access").fetchall()} if db else set()
    if not claims:
        return 0
    with closing(open_store(path)) as contracts:
        gone = []
        for claim_id in claims:
            claim = repository.get(contracts, claim_id)
            if erasure_journal.contract_erased(contracts, claim["policy_id"], identity.members(contracts, claim["customer_id"])):
                gone.append((claim_id,))
    with writing() as db:
        db.executemany("DELETE FROM health_cases WHERE claim_id = ?", gone)
        db.executemany("DELETE FROM health_access WHERE claim_id = ?", gone)
    return len(gone)
