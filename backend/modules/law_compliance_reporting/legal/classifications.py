"""Eigene Einordnung einer Aufsichtsposition: Entwurf mit Begründung und Freigabe durch die Rolle ``legal``.

Sie ist vom Wortlaut getrennt gespeichert. Jede Änderung ist ein neuer Eintrag. Solange keine juristisch qualifizierte Person
benannt ist, bleibt auch eine freigegebene Einordnung als nicht juristisch geprüft gekennzeichnet.
"""
from dataclasses import dataclass

CHOICES = {
    "adoption": {"adopted": "Übernommen", "partial": "Teilweise übernommen", "rejected": "Nicht übernommen", "open": "Offen"},
    "relation": {"restates": "Gibt das Gesetz wieder", "specifies": "Konkretisiert das Gesetz", "exceeds": "Geht über das Gesetz hinaus",
                 "contradicts": "Widerspricht einem Urteil", "open": "Offen"},
    "stance": {"follow": "Umsetzen", "deviate": "Begründet abweichen", "watch": "Beobachten", "not_applicable": "Nicht anwendbar"},
}
SCOPES = {"line": "Sparten", "product": "Produkte", "process": "Prozesse", "module": "Strukturen"}
MIN_REASONING, MAX_REASONING = 10, 5000


@dataclass(frozen=True)
class Classification:
    version_id: int
    adoption: str
    relation: str
    stance: str
    reasoning: str
    scopes: tuple[tuple[str, str], ...]


def check(data, known):
    """Prüft Eingaben. ``known`` nennt je Art der Betroffenheit die bekannten Kennungen."""
    if not isinstance(data, dict) or set(data) != {"version_id", "adoption", "relation", "stance", "reasoning", "scopes"}:
        raise ValueError("Die Angaben zur Einordnung sind unvollständig.")
    for name, choices in CHOICES.items():
        if not isinstance(data[name], str) or data[name] not in choices:
            raise ValueError("Unbekannte Auswahl in der Einordnung.")
    if not isinstance(data["version_id"], int) or isinstance(data["version_id"], bool):
        raise ValueError("Die Fassung fehlt.")
    reasoning = data["reasoning"].strip() if isinstance(data["reasoning"], str) else ""
    if not MIN_REASONING <= len(reasoning) <= MAX_REASONING:
        raise ValueError(f"Die Begründung benötigt {MIN_REASONING} bis {MAX_REASONING} Zeichen.")
    scopes = data["scopes"]
    if not isinstance(scopes, dict) or set(scopes) - set(SCOPES) or not all(isinstance(codes, list) for codes in scopes.values()):
        raise ValueError("Die Betroffenheit ist ungültig.")
    if any(not isinstance(code, str) or code not in known[kind] for kind, codes in scopes.items() for code in codes):
        raise ValueError("Unbekannte Sparte, unbekanntes Produkt, unbekannter Prozess oder unbekannte Struktur.")
    chosen = tuple(sorted({(kind, code) for kind, codes in scopes.items() for code in codes}))
    if data["stance"] in ("follow", "deviate") and not chosen:
        raise ValueError("Bitte angeben, was betroffen ist.")
    return Classification(data["version_id"], data["adoption"], data["relation"], data["stance"], reasoning, chosen)


_ALL = ("SELECT c.*, v.position_id, r.actor AS released_by, r.recorded_at AS released_at FROM legal_classifications c JOIN legal_position_versions v ON v.id = c.version_id "
        "LEFT JOIN legal_classification_releases r ON r.classification_id = c.id WHERE v.position_id = ? ORDER BY c.id DESC")


def latest(db, position_id):
    return db.execute(_ALL + " LIMIT 1", (position_id,)).fetchone()


def record(db, position_id, item, *, actor, now):
    """Speichert einen Entwurf zur neuesten Fassung und liefert seine Kennung."""
    row = db.execute("SELECT v.id, (SELECT MAX(a.id) FROM legal_adoptions a WHERE a.reference_key = v.reference_key AND v.reference_key <> '') AS adoption_id "
                     "FROM legal_position_versions v WHERE v.position_id = ? ORDER BY v.id DESC LIMIT 1", (position_id,)).fetchone()
    if row is None:
        raise LookupError("Aufsichtsposition nicht gefunden.")
    if row["id"] != item.version_id:
        raise ValueError("Inzwischen gibt es eine neue Fassung. Bitte die Seite neu laden.")
    number = db.execute("INSERT INTO legal_classifications (version_id, adoption_id, adoption, relation, stance, reasoning, actor, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (row["id"], row["adoption_id"], item.adoption, item.relation, item.stance, item.reasoning, actor, now)).lastrowid
    db.executemany("INSERT INTO legal_classification_scopes (classification_id, kind, code) VALUES (?, ?, ?)", [(number, *scope) for scope in item.scopes])
    return number


def release(db, position_id, classification_id, *, actor, now):
    """Gibt den neuesten Entwurf frei. Er muss zur neuesten Fassung gehören."""
    made = latest(db, position_id)
    if made is None:
        raise LookupError("Einordnung nicht gefunden.")
    if made["id"] != classification_id:
        raise ValueError("Inzwischen gibt es eine neuere Einordnung. Bitte die Seite neu laden.")
    if made["released_at"]:
        raise ValueError("Die Einordnung ist bereits freigegeben.")
    if made["version_id"] != db.execute("SELECT MAX(id) FROM legal_position_versions WHERE position_id = ?", (position_id,)).fetchone()[0]:
        raise ValueError("Die Einordnung gehört zu einer früheren Fassung. Bitte zuerst neu einordnen.")
    db.execute("INSERT INTO legal_classification_releases (classification_id, actor, recorded_at) VALUES (?, ?, ?)", (classification_id, actor, now))


def describe(db, row):
    scopes = {}
    for item in db.execute("SELECT kind, code FROM legal_classification_scopes WHERE classification_id = ? ORDER BY kind, code", (row["id"],)):
        scopes.setdefault(item["kind"], []).append(item["code"])
    return {"id": row["id"], "version_id": row["version_id"], "scopes": scopes, "reasoning": row["reasoning"], "actor": row["actor"], "recorded_at": row["recorded_at"],
            "released_by": row["released_by"], "released_at": row["released_at"]} | {
                name: {"id": row[name], "label": choices[row[name]]} for name, choices in CHOICES.items()}


def history(db, position_id):
    return [describe(db, row) for row in db.execute(_ALL, (position_id,)).fetchall()]
