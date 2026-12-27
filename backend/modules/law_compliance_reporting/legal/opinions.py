"""Gutachten: Wie viel menschliche Beteiligung verlangt das Gesetz bei einem Prozess? Mit wörtlich geprüften Belegen.

Ein Text wird nur übernommen, wenn jeder Beleg wörtlich in der gespeicherten Quelle steht. Fassungen sind unveränderlich, Zustände
werden beim Lesen abgeleitet. Belege aus Entscheidungen und Aufsichtspositionen stehen nur als Verweis in der Datenbank, damit der
Wortlaut mit einem Rückruf der Quelle verschwindet. Transaktionen öffnet ``database/legal_store.py``.
"""
import hashlib
import json
import re
from dataclasses import asdict, dataclass

from ....database import clock
from . import citations, decision_repository, interpretations, repository
from .interpretations import DIRECTIONS, MAX_QUOTE, MIN_QUOTE, MIN_TEXT, OPEN, Evidence, find_quote, required_text, settle  # noqa: F401 - OPEN gehört zur Schnittstelle

RULESET = "gutachten-v1"
AUTHOR = "Claude"
MAX_TEXT, MAX_SOURCES = 20000, 40
LEVELS = {
    "0": ("Kein Mensch", "Eine Regel erledigt jeden Fall."),
    "1": ("Auf Verlangen", "Eine Regel entscheidet, der Kunde kann eine Person einschalten."),
    "2": ("In bestimmten Fällen", "Das Gesetz verlangt nur für beschriebene Fälle eine Person."),
    "3": ("In jedem Fall", "Jede Entscheidung braucht eine Person."),
    "4": ("Bestimmte Funktion", "Nur Geschäftsleitung, Schlüsselfunktion oder eine zugelassene Person."),
    "open": ("Ungeklärt", "Die Quellen reichen nicht oder widersprechen sich. Der heutige Ablauf bleibt."),
}
CERTAINTY = {"high": "Gut belegt", "medium": "Vertretbar, Gegenargumente möglich", "low": "Unsicher"}
TEXTS = {"question": ("Die Frage", MIN_TEXT), "short_answer": ("Die Kurzantwort", MIN_TEXT), "facts": ("Der Sachverhalt", MIN_TEXT), "counter": ("Die Gegenargumente", MIN_TEXT),
         "minimum": ("Der Mindestbeitrag", 0), "own_rules": ("Die eigenen Regeln", 0), "changes": ("Die Umsetzung", 0), "open_points": ("Die offenen Punkte", 0)}
_FIELDS = {*TEXTS, "written_on", "model", "subject", "certainty", "builds_on", "sections", "ratings", "sources"}
_PLACES = {"provision": {"act", "key"}, "decision": {"id", "place"}, "position": {"id", "place"}}
_MARK = re.compile(r"\[(\d+)\]")


@dataclass(frozen=True)
class Opinion:
    question: str
    short_answer: str
    facts: str
    counter: str
    minimum: str
    own_rules: str
    changes: str
    open_points: str
    written_on: str
    model: str
    subject: str  # Prüfsumme der Vorgänge, für die der Text geschrieben ist
    certainty: str
    builds_on: tuple[str, ...]
    sections: tuple[dict, ...]  # Titel, Text und Zwischenergebnis
    ratings: tuple[dict, ...]  # Vorgang oder eigener Titel, Stufe, Begründung und Vorschriften
    sources: tuple[dict, ...]

    @property
    def hash(self):
        return hashlib.sha256(json.dumps(asdict(self), ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _list(data, name, label, most):
    if not isinstance(data[name], list) or len(data[name]) > most:
        raise ValueError(f"{label} sind keine Liste mit höchstens {most} Einträgen.")
    return data[name]


def _entries(data, name, label, fields, most):
    for number, item in enumerate(_list(data, name, label, most), 1):
        if not isinstance(item, dict) or set(item) != fields or not all(isinstance(value, str) for value in item.values()):
            raise ValueError(f"{label}: Eintrag {number} benötigt genau die Angaben {', '.join(sorted(fields))}.")
    return data[name]


def _named(text, day, label):
    """Eindeutig genannte Vorschriften aus Klartext wie ``§ 38 VVG; Art. 22 DSGVO``."""
    found = citations.in_text(text, day)
    if not found or any(item.unclear for item in found):
        raise ValueError(f"{label} nennt keine eindeutige Vorschrift.")
    return [{"act": item.act_id, "key": item.key, "label": item.label} for item in found]


def check(data):
    """Prüft Aufbau und innere Stimmigkeit. Ob die Zitate stimmen, zeigt erst ``take_over``."""
    if not isinstance(data, dict) or set(data) != _FIELDS:
        raise ValueError(f"Es fehlen oder stören Angaben: {', '.join(sorted(_FIELDS ^ set(data))) if isinstance(data, dict) else 'alle'}.")
    texts = {name: required_text(data[name], label, smallest, MAX_TEXT) if isinstance(data[name], str) else required_text(None, label, 1, MAX_TEXT) for name, (label, smallest) in TEXTS.items()}
    day = clock.effective_date(data["written_on"])
    if data["certainty"] not in list(CERTAINTY):
        raise ValueError("Unbekannte Sicherheit des Ergebnisses.")
    if not all(isinstance(item, str) for item in _list(data, "builds_on", "Die Grundlagen", 10)):
        raise ValueError("Die Grundlagen sind Kennungen von Gutachten.")
    sections = [{"title": required_text(item["title"], "Ein Abschnittstitel", 3, 200), "text": required_text(item["text"], "Ein Abschnitt", MIN_TEXT, MAX_TEXT),
                 "result": required_text(item["result"], "Ein Zwischenergebnis", MIN_TEXT, MAX_TEXT)} for item in _entries(data, "sections", "Die Würdigung", {"title", "text", "result"}, 20)]
    if not sections:
        raise ValueError("Die Würdigung benötigt mindestens einen Abschnitt.")
    ratings = []
    for item in _entries(data, "ratings", "Die Einstufungen", {"event", "title", "level", "reason", "provisions"}, 60):
        name = item["event"] or required_text(item["title"], "Der Titel eines Schritts", 3, 200)
        if item["event"] and item["title"] or item["level"] not in LEVELS:
            raise ValueError(f"{name}: Entweder Vorgang oder Titel, dazu eine bekannte Stufe.")
        provisions = [] if item["level"] == "open" and not item["provisions"] else _named(item["provisions"], day, f"{name}: Die Einstufung")
        ratings.append({"event": item["event"], "title": item["title"].strip(), "level": item["level"], "reason": required_text(item["reason"], f"{name}: Die Begründung", MIN_TEXT, MAX_TEXT), "provisions": provisions})
    names = [item["event"] or item["title"] for item in ratings]
    if len(set(names)) != len(names):
        raise ValueError("Ein Vorgang ist doppelt eingestuft.")
    levels = {item["level"] for item in ratings}
    if levels & {"1", "2", "3", "4"} and len(texts["minimum"]) < MIN_TEXT:
        raise ValueError("Verlangt das Gesetz einen Menschen, fehlt sein Mindestbeitrag.")
    if "open" in levels and len(texts["open_points"]) < MIN_TEXT:
        raise ValueError("Bei einer ungeklärten Einstufung fehlen die offenen Punkte.")
    sources = []
    for number, item in enumerate(_list(data, "sources", "Die Belege", MAX_SOURCES), 1):
        fields = _PLACES.get(item.get("kind")) if isinstance(item, dict) else None
        if fields is None or set(item) != fields | {"kind", "quote", "direction"} or not all(isinstance(value, str) for value in item.values()) or item["direction"] not in DIRECTIONS:
            raise ValueError(f"Beleg {number} ist unvollständig.")
        sources.append(item | {"quote": required_text(item["quote"], f"Das Zitat in Beleg {number}", MIN_QUOTE, MAX_QUOTE)})
    written = [*texts.values(), *(value for item in sections for value in item.values()), *(item["reason"] for item in ratings)]
    if {int(number) for text in written for number in _MARK.findall(text)} != set(range(1, len(sources) + 1)) or not sources:
        raise ValueError("Jeder Beleg muss im Text mit seiner Nummer stehen, und jede Nummer braucht einen Beleg.")
    return Opinion(**texts, written_on=day, model=required_text(data["model"], "Das Modell", 3, 100), subject=required_text(data["subject"], "Die Prüfsumme des Gegenstands", 16, 16),
                   certainty=data["certainty"], builds_on=tuple(data["builds_on"]), sections=tuple(sections), ratings=tuple(ratings), sources=tuple(sources))


def _provision(db, item, number, today):
    wording = repository.provision_at(db, item["act"], item["key"], today)
    if wording is None:
        raise ValueError(f"Beleg {number}: {repository.provision_name(db, item['act'], item['key'])} ist nicht im Bestand.")
    span = find_quote(item["quote"], wording["text"])
    if not span:
        raise ValueError(f"Beleg {number}: Das Zitat steht nicht wörtlich in {repository.provision_name(db, item['act'], item['key'])}.")
    return {"provision_id": wording["id"], "start": span[0], "length": span[1] - span[0], "quote_hash": hashlib.sha256(wording["text"][slice(*span)].encode()).hexdigest()}


def _places(db, opinion, today):
    """Fundstellen aller Belege. Ein fehlender Rechtsakt, eine fehlende Vorschrift oder ein falsches Zitat führt zu ``ValueError``."""
    for rating in opinion.ratings:
        for item in rating["provisions"]:
            if repository.provision_at(db, item["act"], item["key"], today) is None:
                raise ValueError(f"{repository.provision_name(db, item['act'], item['key'])} ist nicht im Bestand.")
    places = []
    for number, item in enumerate(opinion.sources, 1):
        if item["kind"] == "provision":
            places.append(_provision(db, item, number, today))
        else:
            source, passage, start, length, digest = interpretations.locate(db, Evidence(item["kind"], item["id"], re.sub(r"^Rn\.\s*", "", item["place"].strip()), item["quote"], item["direction"]), number)
            places.append({f"{item['kind']}_version_id": source, "passage": passage, "start": start, "length": length, "quote_hash": digest})
    return places


def known(db, code, opinion):
    """Ob diese Fassung schon übernommen ist, auch wenn es inzwischen eine neuere gibt."""
    return bool(db.execute("SELECT 1 FROM legal_opinion_versions WHERE code = ? AND content_hash = ?", (code, opinion.hash)).fetchone())


def obstacle(db, code, opinion, today):
    """Warum ein Text nicht übernommen werden kann, sonst leer."""
    if db is None:
        return "Die Rechtsdatenbank ist noch leer."
    if known(db, code, opinion):
        return ""
    try:
        _places(db, opinion, today)
    except ValueError as error:
        return str(error)
    return ""


def take_over(db, code, opinion, *, now, today):
    """Übernimmt eine neue Fassung als Vorschlag. Liefert ihre Kennung oder ``None``, wenn sie schon bekannt ist."""
    if known(db, code, opinion):
        return None
    places, content = _places(db, opinion, today), asdict(opinion)
    del content["sources"], content["ratings"]
    version_id = db.execute("INSERT INTO legal_opinion_versions (code, content, content_hash, actor, model, ruleset, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                            (code, json.dumps(content, ensure_ascii=False), opinion.hash, AUTHOR, opinion.model, RULESET, now)).lastrowid
    db.executemany("INSERT INTO legal_opinion_ratings (version_id, number, event, title, level, reason, provisions) VALUES (?, ?, ?, ?, ?, ?, ?)",
                   [(version_id, number, item["event"], item["title"], item["level"], item["reason"], json.dumps(item["provisions"], ensure_ascii=False)) for number, item in enumerate(opinion.ratings, 1)])
    db.executemany("INSERT INTO legal_opinion_sources (version_id, number, direction, provision_id, decision_version_id, position_version_id, passage, start, length, quote_hash) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   [(version_id, number, item["direction"], place.get("provision_id"), place.get("decision_version_id"), place.get("position_version_id"), place.get("passage"),
                     place["start"], place["length"], place["quote_hash"]) for number, (item, place) in enumerate(zip(opinion.sources, places), 1)])
    return version_id


def _sources(db, version_id):
    result = []
    for row in db.execute("SELECT * FROM legal_opinion_sources WHERE version_id = ? ORDER BY number", (version_id,)).fetchall():
        head = {"number": row["number"], "direction": {"id": row["direction"], "label": DIRECTIONS[row["direction"]]}}
        if row["provision_id"]:
            item = db.execute("SELECT act_id, key, substr(text, ?, ?) AS quote FROM legal_provision_versions WHERE id = ?", (row["start"] + 1, row["length"], row["provision_id"])).fetchone()
            result.append(head | {"source": "provision", "act": item["act_id"], "key": item["key"], "name": repository.provision_name(db, item["act_id"], item["key"]), "quote": item["quote"]})
        else:
            kind = "decision" if row["decision_version_id"] else "position"
            result.append(head | interpretations.quoted(db, kind, row[f"{kind}_version_id"], row["passage"], row["start"], row["length"]))
    return result


def _reasons(db, version, sources, ratings, subject, since, today):
    """Anlässe für eine erneute Prüfung: zuerst, was eine Freigabe verhindert, danach Hinweise."""
    broken, news = [], []
    if subject != version["subject"]:
        broken.append("Die eingestuften Vorgänge haben sich seit dem Gutachten geändert.")
    cited = [(item["act"], item["key"]) for item in sources if item["source"] == "provision"]
    for item in sources:
        if item["source"] != "provision":
            broken.append(interpretations.broken(db, item))
            if interpretations.renewed(db, item, since):
                news.append(f"Neue Fassung einer belegten Quelle: {item['name']}.")
            continue
        wording = repository.provision_at(db, item["act"], item["key"], today)
        if wording is None or not find_quote(item["quote"], wording["text"]):
            broken.append(f"Das Zitat steht nicht mehr wörtlich in {item['name']}.")
    watched = dict.fromkeys(cited + [(item["act"], item["key"]) for rating in ratings for item in rating["provisions"]])
    news += [repository.wording_change(db, act_id, key, since, today) for act_id, key in watched]
    news.append(decision_repository.news(db, list(dict.fromkeys(cited)), since))
    return list(dict.fromkeys(filter(None, broken))), list(dict.fromkeys(filter(None, news)))


def _thread(db, code, subject, today):
    """Alle Fassungen eines Gutachtens mit Zustand, neueste zuerst."""
    rows = db.execute("SELECT * FROM legal_opinion_versions WHERE code = ? ORDER BY id", (code,)).fetchall()
    decided = {row["id"]: [dict(item) for item in db.execute("SELECT outcome, reason, actor, recorded_at FROM legal_opinion_decisions WHERE version_id = ? ORDER BY id", (row["id"],))] for row in rows}
    states, versions = settle(rows, decided), []
    for row in rows:
        content, sources, state, decisions = json.loads(row["content"]), _sources(db, row["id"]), states[row["id"]], decided[row["id"]]
        ratings = [{"event": item["event"], "title": item["title"], "level": {"id": item["level"], "label": LEVELS[item["level"]][0], "description": LEVELS[item["level"]][1]}, "reason": item["reason"],
                    "provisions": json.loads(item["provisions"])} for item in db.execute("SELECT * FROM legal_opinion_ratings WHERE version_id = ? ORDER BY number", (row["id"],))]
        broken = reasons = []
        if state in OPEN:
            broken, news = _reasons(db, content, sources, ratings, subject, decisions[-1]["recorded_at"] if decisions else row["recorded_at"], today)
            reasons = broken + news
            state = "recheck" if state == "released" and reasons else state
        versions.append(content | {name: row[name] for name in ("id", "actor", "model", "ruleset", "recorded_at")} | {
            "certainty": {"id": content["certainty"], "label": CERTAINTY[content["certainty"]]}, "state": {"id": state, "label": interpretations.STATES[state]},
            "ratings": ratings, "sources": sources, "reasons": reasons, "broken": bool(broken), "decisions": decisions})
    return versions[::-1]


def threads(db, subjects, today):
    """Fassungen je Kennung. ``subjects`` nennt die heutige Prüfsumme des Gegenstands je Kennung."""
    return {row["code"]: _thread(db, row["code"], subjects.get(row["code"]), today) for row in db.execute("SELECT DISTINCT code FROM legal_opinion_versions").fetchall()} if db else {}


def counts(db):
    row = db and db.execute("SELECT COUNT(DISTINCT code) FROM legal_opinion_versions").fetchone()
    return {"written": row[0] if row else 0}


def decide(db, version_id, outcome, subjects, *, reason, seen, actor, now, today):
    """Freigabe, erneute Bestätigung oder Ablehnung. ``seen`` nennt die Anlässe, die der prüfenden Person angezeigt wurden."""
    row = db.execute("SELECT code FROM legal_opinion_versions WHERE id = ?", (version_id,)).fetchone()
    if row is None:
        raise LookupError("Gutachten nicht gefunden.")
    item = next(entry for entry in _thread(db, row["code"], subjects.get(row["code"]), today) if entry["id"] == version_id)
    interpretations.check_decision(item, outcome, seen, "Eine Grundlage trägt nicht mehr. Das Gutachten braucht eine neue Fassung.")
    db.execute("INSERT INTO legal_opinion_decisions (version_id, outcome, reason, actor, recorded_at) VALUES (?, ?, ?, ?, ?)", (version_id, outcome, reason, actor, now))
