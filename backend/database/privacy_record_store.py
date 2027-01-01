"""Datenschutz-Nachweise speichern, vom Datenschutz beraten und der Geschäftsleitung vorlegen."""
import hashlib
import json
from contextlib import closing

from . import clock, governance_store
from .paths import contracts_path
from .store import open_store
from ..modules.data_protection import gate, journal, records, rules
from ..modules.governance import journal as governance
from ..modules.governance.register import MISSING
from ..processes import general_events


def _events():
    return [(event.code, event.describe()["category"]) for event in general_events.EVENTS]


def register(db):
    return {"controller": records.CONTROLLER, "officer": governance.holder(db, "data_protection", clock.today()), "measures": list(records.MEASURES),
            "activities": records.register(_events())}


def _register_text(db):
    return json.dumps(register(db), ensure_ascii=False, sort_keys=True, indent=1)


def _sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def mark_new_installation(path=None):
    """Beim ersten Start mit leerem Bestand: Automatische Entscheidungen warten auf die Folgenabschätzung."""
    if path is None and contracts_path().exists():
        return
    with closing(open_store(path)) as db, db:
        db.execute("INSERT OR IGNORE INTO privacy_setup (id, recorded_by, recorded_at, effective_at) VALUES (1, 'system', ?, ?)",
                   (clock.utc_now(), clock.today()))


def save(data, actor, path=None):
    """Speichert eine Fassung. Das Verzeichnis entsteht ganz aus den Katalogen, die Folgenabschätzung aus der Eingabe."""
    subject = data.get("subject")
    if subject not in rules.SUBJECTS or set(data) - {"subject", "content"}:
        raise ValueError("Bitte das Verzeichnis oder die Folgenabschätzung angeben.")
    if subject == rules.REGISTER:
        content, processes = None, []
    else:
        content = data.get("content")
        if not isinstance(content, str) or not (content := content.strip()) or len(content) > rules.MAX_CONTENT:
            raise ValueError(f"Der Wortlaut wird benötigt und darf höchstens {rules.MAX_CONTENT} Zeichen enthalten.")
        if MISSING in content:
            raise ValueError(f"Im Wortlaut fehlen noch Angaben, markiert mit „{MISSING}“.")
        processes = [process.code for process in records.deciding()]
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        recorded = clock.utc_now()
        content = _register_text(db) if content is None else content
        number = governance.insert(db, "privacy_documents", {"subject": subject, "content": content, "sha256": _sha(content),
                                                             "processes": json.dumps(processes), "ruleset": rules.VERSION}, actor, recorded)
        return next(item for item in journal.documents(db) if item["id"] == number)


def _find(db, document_id):
    found = next((item for item in journal.documents(db) if item["id"] == document_id), None)
    if found is None:
        raise ValueError("Dieses Dokument gibt es nicht.")
    return found


def advise(document_id, text, actor, path=None):
    """Rat der oder des Datenschutzbeauftragten (Art. 35 Abs. 2 DSGVO), nur durch die Person im Amt."""
    if not isinstance(text, str) or not (text := text.strip()) or len(text) > rules.MAX_ADVICE:
        raise ValueError("Der Rat wird benötigt.")
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        item = _find(db, document_id)
        if governance.holder(db, "data_protection", clock.today()) != actor:
            raise ValueError("Den Rat gibt die bestellte Person für den Datenschutz.")
        if item["advice"]:
            raise ValueError("Zu diesem Dokument liegt schon ein Rat vor.")
        governance.insert(db, "privacy_advice", {"document_id": document_id, "text": text}, actor, clock.utc_now())
        return _find(db, document_id)


def submit(document_id, actor, path=None):
    """Legt das Dokument nach dem Rat der Geschäftsleitung zur Bestätigung vor."""
    with closing(open_store(path)) as db:
        item = _find(db, document_id)
    if not item["advice"]:
        raise ValueError("Vorher braucht es den Rat des Datenschutzes.")
    if item["resolution"] and item["resolution"]["state"] == "open":
        raise ValueError("Zu diesem Dokument wartet schon ein Beschluss auf die Abstimmung.")
    content = (f"{rules.SUBJECTS[item['subject']]}\nDokument Nr. {item['id']}, Prüfsumme {item['sha256']}.\n"
               "Der Wortlaut steht auf der Seite Datenschutz.\n\nRat des Datenschutzes:\n" + item["advice"]["text"][:3000])
    return governance_store.propose({"kind": journal.KIND, "title": rules.SUBJECTS[item["subject"]][:160], "content": content}, actor, path)


def problems(db):
    """Was im Arbeitskorb stehen soll, als Paare aus Kennung und Text. Gibt es noch kein Dokument, wartet nichts."""
    documents = journal.documents(db)
    found = []
    for subject, label in rules.SUBJECTS.items():
        latest = next((item for item in documents if item["subject"] == subject), None)
        if latest and not latest["confirmed"] and not latest["advice"]:
            found.append((f"{subject}-advice", f"{label}: Der Rat des Datenschutzes fehlt."))
        if subject == rules.REGISTER and (confirmed := journal.confirmed(db, subject)) and confirmed[0]["sha256"] != _sha(_register_text(db)):
            found.append(("register-changed", "Seit der Bestätigung haben sich Verarbeitungen geändert."))
    if gate.required(db):
        covered = {code for item in journal.confirmed(db, rules.ASSESSMENT) for code in json.loads(item["processes"])}
        if {process.code for process in records.deciding()} - covered:
            found.append(("assessment-missing", "Automatische Entscheidungen warten auf eine bestätigte Folgenabschätzung."))
    return found


def overview(user, path=None):
    with closing(open_store(path)) as db:
        current, shown = _register_text(db), register(db)
        documents = journal.documents(db)
        officer = governance.holder(db, "data_protection", clock.today())
        needed = gate.required(db)
        confirmed = journal.confirmed(db, rules.REGISTER)
    for item in documents:
        if item["subject"] == rules.REGISTER:
            item["content"] = ""  # Das Verzeichnis zeigt die Seite aus ``register``
    return {"ruleset": rules.VERSION, "register": shown, "documents": documents, "officer": officer, "can_advise": officer == user,
            "required": needed, "register_current": bool(confirmed and confirmed[0]["sha256"] == _sha(current)),
            "draft": records.assessment_draft(), "subjects": rules.SUBJECTS}
