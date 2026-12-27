"""Interpretationen: eigene Aussagen zu einer Vorschrift, belegt mit wörtlichen Textstellen aus dem Bestand.

Ein Beleg verweist auf Fassung, Abschnitt und Zeichenbereich der Quelle. Der Wortlaut wird nicht kopiert, damit er mit einem
Rückruf der Quelle verschwindet. Zustände werden beim Lesen aus unveränderlichen Einträgen und den Quellen abgeleitet.
Transaktionen öffnet ``database/legal_store.py``.
"""
import hashlib
import re
from dataclasses import dataclass

from . import citations, decision_repository, repository
from .decisions import LEAD
from .register import act

DIRECTIONS = {"supports": "Stützt", "limits": "Schränkt ein", "contradicts": "Widerspricht"}
STATES = {"proposed": "Vorschlag", "released": "Freigegeben", "recheck": "Erneut zu prüfen", "superseded": "Abgelöst", "rejected": "Abgelehnt"}
OPEN = ("proposed", "released", "recheck")
KINDS = ("decision", "position")
MIN_TEXT, MAX_TEXT, MIN_QUOTE, MAX_QUOTE, MAX_EVIDENCE = 10, 5000, 20, 3000, 20
MIN_MARGINALS = 25  # so viele nummerierte Absätze hat ein Dokument mit echten Randnummern mindestens
HEADNOTES = 10

_TABLES = {"decision": ("legal_decision_versions", "decision_id", "legal_decision_passages", "legal_citations"),
           "position": ("legal_position_versions", "position_id", "legal_position_passages", "legal_position_citations")}


@dataclass(frozen=True)
class Author:
    """Wer eine Interpretation oder einen Befund vorschlägt. Ein Agent nennt Modell und Regelversion."""
    name: str
    kind: str = "person"
    model: str = ""
    ruleset: str = ""

    def __post_init__(self):
        if self.kind not in ("person", "agent") or not self.name or (self.kind == "agent") != bool(self.model and self.ruleset):
            raise ValueError("Ein Agent benötigt Modell und Regelversion, eine Person nicht.")


@dataclass(frozen=True)
class Evidence:
    source: str
    id: str
    place: str
    quote: str
    direction: str


@dataclass(frozen=True)
class Interpretation:
    statement: str
    reasoning: str
    evidence: tuple[Evidence, ...]
    replaces: int | None


def required_text(value, name, smallest, largest):
    value = value.strip() if isinstance(value, str) else ""
    if not smallest <= len(value) <= largest:
        raise ValueError(f"{name} benötigt {smallest} bis {largest} Zeichen.")
    return value


def check(data):
    if not isinstance(data, dict) or set(data) != {"statement", "reasoning", "evidence", "replaces"}:
        raise ValueError("Die Angaben zur Interpretation sind unvollständig.")
    if data["replaces"] is not None and (not isinstance(data["replaces"], int) or isinstance(data["replaces"], bool)):
        raise ValueError("Die ersetzte Fassung ist ungültig.")
    items = data["evidence"]
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_EVIDENCE:
        raise ValueError(f"Eine Interpretation benötigt 1 bis {MAX_EVIDENCE} Belege.")
    evidence = []
    for number, item in enumerate(items, 1):
        if not isinstance(item, dict) or set(item) != {"source", "id", "place", "quote", "direction"} or not all(isinstance(value, str) for value in item.values()):
            raise ValueError(f"Beleg {number} ist unvollständig.")
        if item["source"] not in KINDS or item["direction"] not in DIRECTIONS:
            raise ValueError(f"Beleg {number} nennt eine unbekannte Quelle oder Richtung.")
        evidence.append(Evidence(item["source"], required_text(item["id"], f"Die Kennung in Beleg {number}", 1, 200), re.sub(r"^Rn\.\s*", "", item["place"].strip()),
                                 required_text(item["quote"], f"Das Zitat in Beleg {number}", MIN_QUOTE, MAX_QUOTE), item["direction"]))
    if not any(item.direction == "supports" for item in evidence):
        raise ValueError("Mindestens ein Beleg muss die Aussage stützen.")
    return Interpretation(required_text(data["statement"], "Die Aussage", MIN_TEXT, MAX_TEXT), required_text(data["reasoning"], "Die Begründung", MIN_TEXT, MAX_TEXT),
                          tuple(evidence), data["replaces"])


def find_quote(quote, text):
    """Beginn und Ende der wörtlichen Fundstelle. Nur Leerraum und Zeilenumbrüche dürfen abweichen, Wörter müssen vollständig sein."""
    found = re.search(r"(?<!\w)" + r"\s+".join(map(re.escape, quote.split())) + r"(?!\w)", text)
    return found and found.span()


def _newest(db, kind, source_id):
    versions, column, _, _ = _TABLES[kind]
    withdrawn = "EXISTS (SELECT 1 FROM legal_decision_withdrawals w WHERE w.version_id = v.id)" if kind == "decision" else "0"
    return db.execute(f"SELECT v.id, v.recorded_at, {withdrawn} AS withdrawn FROM {versions} v WHERE v.{column} = ? ORDER BY v.id DESC LIMIT 1", (source_id,)).fetchone()


def _resolve(db, item, number):
    """Kennung aus Bestandskennung, ECLI, Aktenzeichen oder Nummer des Dokuments."""
    names = ("decision_id", "ecli", "file_numbers") if item.source == "decision" else ("position_id", "reference")
    versions, column, _, _ = _TABLES[item.source]
    condition = " OR ".join(f"v.{name} = :id" for name in names)
    found = [row[0] for row in db.execute(f"SELECT DISTINCT v.{column} FROM {versions} v WHERE ({condition}) AND v.id = (SELECT MAX(n.id) FROM {versions} n "
                                          f"WHERE n.{column} = v.{column})", {"id": item.id})]
    if len(found) != 1:
        raise ValueError(f"Beleg {number}: Die Quelle ist {'nicht eindeutig' if found else 'nicht im Bestand'}.")
    return found[0]


def locate(db, item, number):
    newest = _newest(db, item.source, _resolve(db, item, number))
    if newest["withdrawn"]:
        raise ValueError(f"Beleg {number}: Die Quelle hat die Entscheidung zurückgezogen.")
    place = "AND (number = :place OR section = :place)" if item.place else ""
    for row in db.execute(f"SELECT position, text FROM {_TABLES[item.source][2]} WHERE version_id = :id {place} ORDER BY position", {"id": newest["id"], "place": item.place}):
        span = find_quote(item.quote, row["text"])
        if span:
            digest = hashlib.sha256(row["text"][slice(*span)].encode()).hexdigest()
            return newest["id"], row["position"], span[0], span[1] - span[0], digest
    where = f"an der Stelle „{item.place}“" if item.place else "innerhalb einer Randnummer"
    raise ValueError(f"Beleg {number}: Das Zitat steht {where} nicht wörtlich in der gespeicherten Quelle.")


def propose(db, act_id, key, item, *, author, now, today):
    """Speichert einen Vorschlag, wenn jeder Beleg wörtlich in der neuesten Fassung seiner Quelle steht. Liefert die Kennung der Fassung."""
    act(act_id)
    if repository.wording_at(db, act_id, key, today) is None:
        raise LookupError("Vorschrift nicht gefunden.")
    if item.replaces is None:
        thread = None
    else:
        thread = db.execute("SELECT i.id, (SELECT MAX(n.id) FROM legal_interpretation_versions n WHERE n.interpretation_id = i.id) AS newest FROM legal_interpretations i "
                            "JOIN legal_interpretation_versions v ON v.interpretation_id = i.id WHERE v.id = ? AND i.act_id = ? AND i.key = ?", (item.replaces, act_id, key)).fetchone()
        if thread is None:
            raise LookupError("Interpretation nicht gefunden.")
        if thread["newest"] != item.replaces:
            raise ValueError("Inzwischen gibt es eine neuere Fassung. Bitte die Seite neu laden.")
    places = [locate(db, evidence, number) for number, evidence in enumerate(item.evidence, 1)]
    thread_id = thread["id"] if thread else db.execute("INSERT INTO legal_interpretations (act_id, key, recorded_at) VALUES (?, ?, ?)", (act_id, key, now)).lastrowid
    version_id = db.execute("INSERT INTO legal_interpretation_versions (interpretation_id, statement, reasoning, author_kind, actor, model, ruleset, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                            (thread_id, item.statement, item.reasoning, author.kind, author.name, author.model, author.ruleset, now)).lastrowid
    db.executemany("INSERT INTO legal_interpretation_evidence (version_id, number, direction, decision_version_id, position_version_id, passage, start, length, quote_hash) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   [(version_id, number, evidence.direction, *((source, None) if evidence.source == "decision" else (None, source)), *place)
                    for number, (evidence, (source, *place)) in enumerate(zip(item.evidence, places), 1)])
    return version_id


def _evidence(db, version_id, act_id, key):
    result = []
    for row in db.execute("SELECT * FROM legal_interpretation_evidence WHERE version_id = ? ORDER BY number", (version_id,)).fetchall():
        kind = "decision" if row["decision_version_id"] else "position"
        source_id = row[f"{kind}_version_id"]
        cites = db.execute(f"SELECT 1 FROM {_TABLES[kind][3]} WHERE version_id = ? AND act_id = ? AND key = ? AND rule_version = ? AND unclear = '' LIMIT 1",
                           (source_id, act_id, key, citations.VERSION)).fetchone()
        result.append(quoted(db, kind, source_id, row["passage"], row["start"], row["length"])
                      | {"cites": bool(cites), "direction": {"id": row["direction"], "label": DIRECTIONS[row["direction"]]}})
    return result


def quoted(db, kind, source_id, position, start, length):
    """Quelle und Wortlaut einer gespeicherten Belegstelle. Nach einem Rückruf fehlt der Wortlaut."""
    versions, column, passages, _ = _TABLES[kind]
    source = db.execute(f"SELECT * FROM {versions} WHERE id = ?", (source_id,)).fetchone()
    passage = db.execute(f"SELECT section, number, substr(text, ?, ?) AS quote FROM {passages} WHERE version_id = ? AND position = ?", (start + 1, length, source_id, position)).fetchone()
    name = f"{source['court']} {source['file_numbers']} vom {source['decided_on']}" if kind == "decision" else source["title"]
    return {"source": kind, "id": source[column], "name": name, "language": source["language"], "version_id": source_id,
            "place": (passage["number"] or passage["section"]) if passage else "", "place_label": _place(db, kind, source_id, passage), "quote": passage["quote"] if passage else None}


def _place(db, kind, source_id, passage):
    """Fundstelle zum Anzeigen. Wenige Nummern in einer Aufsichtsposition sind Aufzählungen und keine Randnummern, dann bleibt sie leer."""
    if not passage:
        return ""
    if kind == "position":
        numbered = db.execute("SELECT COUNT(*) FROM legal_position_passages WHERE version_id = ? AND number <> ''", (source_id,)).fetchone()[0]
        if 0 < numbered < MIN_MARGINALS:
            return ""
    return f"Rn. {passage['number']}" if passage["number"] else passage["section"]


def broken(db, item):
    """Warum ein Beleg nicht mehr trägt. Dann ist eine neue Fassung der Interpretation nötig."""
    newest = _newest(db, item["source"], item["id"])
    if newest["withdrawn"] or item["quote"] is None:
        return f"Die Quelle hat den Beleg zurückgezogen: {item['name']}."
    if newest["id"] == item["version_id"]:
        return ""
    texts = db.execute(f"SELECT text FROM {_TABLES[item['source']][2]} WHERE version_id = ?", (newest["id"],))
    return "" if any(find_quote(item["quote"], row["text"]) for row in texts) else f"Das Zitat steht nicht mehr wörtlich in der neuesten Fassung: {item['name']}."


def renewed(db, item, since):
    """Ob es seit ``since`` eine neue Fassung der belegten Quelle gibt."""
    return _newest(db, item["source"], item["id"])["recorded_at"] > since


def _news(db, act_id, key, evidence, since, today):
    """Neues seit der letzten menschlichen Prüfung, das die Aussage berühren kann."""
    reasons = [repository.wording_change(db, act_id, key, since, today)]
    for item in evidence:
        if renewed(db, item, since):
            reasons.append(f"Neue Fassung einer belegten Quelle: {item['name']}.")
        elif item["source"] == "position" and db.execute(
                "SELECT 1 FROM legal_adoptions a JOIN legal_position_versions v ON v.reference_key = a.reference_key WHERE v.id = ? AND v.reference_key <> '' AND a.recorded_at > ?",
                (item["version_id"], since)).fetchone():
            reasons.append(f"Die BaFin hat ihre Erklärung zur Übernahme geändert: {item['name']}.")
    reasons.append(decision_repository.news(db, [(act_id, key)], since))
    positions = db.execute(
        "SELECT DISTINCT v.title FROM legal_position_citations c JOIN legal_position_versions v ON v.id = c.version_id WHERE c.act_id = ? AND c.key = ? AND c.rule_version = ? "
        "AND c.unclear = '' AND v.recorded_at > ? AND NOT EXISTS (SELECT 1 FROM legal_position_versions e WHERE e.position_id = v.position_id AND e.recorded_at <= ?) LIMIT 4",
        (act_id, key, citations.VERSION, since, since)).fetchall()
    if positions:
        reasons.append(f"Neue Aufsichtsposition zu dieser Vorschrift: {', '.join(row['title'] for row in positions[:3])}{' und weitere' if len(positions) > 3 else ''}.")
    return list(dict.fromkeys(filter(None, reasons)))


def settle(rows, decided):
    """Zustand je Fassung aus den Entscheidungen, noch ohne Wirkung neuer Quellen. Gilt auch für Befunde."""
    released = max((row["id"] for row in rows if any(item["outcome"] == "released" for item in decided[row["id"]])), default=0)
    states = {row["id"]: decided[row["id"]][-1]["outcome"] if decided[row["id"]] else "proposed" for row in rows}
    return {number: "superseded" if (state == "released" and number < released) or (state == "proposed" and number < rows[-1]["id"]) else state for number, state in states.items()}


def check_decision(item, outcome, seen, broken):
    """Prüft, ob eine Fassung so entschieden werden darf. ``broken`` erklärt, warum eine Freigabe gesperrt ist."""
    if item["state"]["id"] not in OPEN or item["state"]["id"] == outcome:
        raise ValueError(f"Diese Fassung ist bereits im Zustand „{item['state']['label']}“.")
    if outcome == "released" and item["broken"]:
        raise ValueError(broken)
    if outcome == "released" and item["reasons"] != seen:
        raise ValueError("Inzwischen gibt es neue Quellen. Bitte die Seite neu laden.")


def _thread(db, thread, today):
    """Alle Fassungen einer Interpretation mit Zustand, neueste zuerst."""
    rows = db.execute("SELECT * FROM legal_interpretation_versions WHERE interpretation_id = ? ORDER BY id", (thread["id"],)).fetchall()
    decided = {row["id"]: [dict(item) for item in db.execute("SELECT outcome, reason, actor, recorded_at FROM legal_interpretation_decisions WHERE version_id = ? ORDER BY id",
                                                             (row["id"],))] for row in rows}
    states, versions = settle(rows, decided), []
    for row in rows:
        decisions, state = decided[row["id"]], states[row["id"]]
        evidence = _evidence(db, row["id"], thread["act_id"], thread["key"])
        gone = reasons = []
        if state in OPEN:
            gone = list(dict.fromkeys(filter(None, (broken(db, item) for item in evidence))))
            reasons = gone + _news(db, thread["act_id"], thread["key"], evidence, decisions[-1]["recorded_at"] if decisions else row["recorded_at"], today)
            state = "recheck" if state == "released" and reasons else state
        versions.append({name: row[name] for name in ("id", "statement", "reasoning", "author_kind", "actor", "model", "ruleset", "recorded_at")} | {
            "state": {"id": state, "label": STATES[state]}, "evidence": evidence, "reasons": reasons, "broken": bool(gone), "decisions": decisions})
    return {"id": thread["id"], "act": thread["act_id"], "key": thread["key"], "versions": versions[::-1]}


def of_provision(db, act_id, key, today):
    act(act_id)
    rows = db.execute("SELECT * FROM legal_interpretations WHERE act_id = ? AND key = ? ORDER BY id DESC", (act_id, key)).fetchall() if db else []
    return [_thread(db, row, today) for row in rows]


def version(db, version_id, today):
    """Eine Fassung mit heutigem Zustand und Vorschrift, sonst ``None``."""
    row = db.execute("SELECT i.* FROM legal_interpretations i JOIN legal_interpretation_versions v ON v.interpretation_id = i.id WHERE v.id = ?", (version_id,)).fetchone()
    return row and next(item for item in _thread(db, row, today)["versions"] if item["id"] == version_id) | {"act": row["act_id"], "key": row["key"]}


def everything(db, today):
    return [_thread(db, row, today) for row in db.execute("SELECT * FROM legal_interpretations ORDER BY id DESC").fetchall()] if db else []


def overview(db, today, state=""):
    """Offene Fassungen aller Interpretationen, zu prüfende zuerst, und ihre Zahl je Zustand."""
    items = [version | {"act": thread["act"], "key": thread["key"], "name": repository.provision_name(db, thread["act"], thread["key"])}
             for thread in everything(db, today) for version in thread["versions"]]
    counts = {code: sum(item["state"]["id"] == code for item in items) for code in STATES}
    order = ("recheck", "proposed", "released", "superseded", "rejected")
    shown = [item for item in items if (item["state"]["id"] == state if state else item["state"]["id"] in OPEN)]
    return {"interpretations": sorted(shown, key=lambda item: order.index(item["state"]["id"])), "counts": counts, "states": STATES}


def decide(db, version_id, outcome, *, reason, seen, actor, now, today):
    """Freigabe, erneute Bestätigung oder Ablehnung. ``seen`` nennt die Anlässe, die der prüfenden Person angezeigt wurden."""
    item = version(db, version_id, today)
    if item is None:
        raise LookupError("Interpretation nicht gefunden.")
    check_decision(item, outcome, seen, "Ein Beleg trägt nicht mehr. Bitte die Interpretation überarbeiten.")
    db.execute("INSERT INTO legal_interpretation_decisions (version_id, outcome, reason, actor, recorded_at) VALUES (?, ?, ?, ?, ?)", (version_id, outcome, reason, actor, now))


def headnotes(db, act_id, key, page):
    """Amtliche Leitsätze und Tenor des Gerichtshofs der EU, deren Absatz die Vorschrift nennt."""
    act(act_id)
    if db is None:
        return {"items": [], "total": 0, "page": page, "size": HEADNOTES}
    source = ("FROM legal_decision_passages p JOIN legal_decision_versions v ON v.id = p.version_id JOIN legal_decisions d ON d.id = v.decision_id "
              "WHERE (p.section = ? OR (p.section = 'Tenor' AND d.source = 'eu')) AND EXISTS (SELECT 1 FROM legal_citations c WHERE c.version_id = p.version_id "
              f"AND c.position = p.position AND c.act_id = ? AND c.key = ? AND c.rule_version = ? AND c.unclear = '') AND {decision_repository.CURRENT}")
    values = (LEAD, act_id, key, citations.VERSION)
    rows = db.execute(f"SELECT v.decision_id AS id, v.court, v.kind, v.decided_on, v.file_numbers, v.language, p.section, p.number, p.text {source} "
                      "ORDER BY v.decided_on DESC, v.id DESC, p.position LIMIT ? OFFSET ?", (*values, HEADNOTES, (page - 1) * HEADNOTES))
    return {"items": [dict(row) | {"place": row["number"] or row["section"]} for row in rows], "total": db.execute(f"SELECT COUNT(*) {source}", values).fetchone()[0],
            "page": page, "size": HEADNOTES}
