"""SQL für Entscheidungen, ihre Fassungen, Zitate und Rückrufe. Transaktionen öffnet ``database/legal_store.py``."""
from . import citations
from .decisions import LEAD, TITLE
from .register import ACTS, DECISION_SOURCES, SOURCES, act

PAGE = 25

_HEAD = "v.id, v.decision_id, v.court, v.panel, v.kind, v.decided_on, v.file_numbers, v.ecli, v.source_url, v.recorded_at, v.language"
# Neueste Fassung je Entscheidung, die nicht zurückgezogen ist.
CURRENT = ("v.id = (SELECT MAX(n.id) FROM legal_decision_versions n WHERE n.decision_id = v.decision_id) "
            "AND NOT EXISTS (SELECT 1 FROM legal_decision_withdrawals w WHERE w.version_id = v.id)")


def _latest(db, decision_id):
    return db.execute("SELECT v.id, v.content_hash, (SELECT 1 FROM legal_decision_withdrawals w WHERE w.version_id = v.id) "
                      "AS withdrawn FROM legal_decision_versions v WHERE v.decision_id = ? ORDER BY v.id DESC LIMIT 1", (decision_id,)).fetchone()


def stored(db, source):
    """Kennung, Zustand der Quelle, Zerlegung und ob deutscher Text vorliegt, für alle nicht zurückgezogenen Entscheidungen einer Quelle."""
    rows = db.execute(f"SELECT v.decision_id, d.source_state, d.format_version, EXISTS (SELECT 1 FROM legal_decision_passages p WHERE p.version_id = v.id) "
                      f"AND v.language = 'de' AS readable FROM legal_decision_versions v JOIN legal_decisions d ON d.id = v.decision_id WHERE d.source = ? AND {CURRENT}", (source,))
    return {row["decision_id"]: (row["source_state"], row["format_version"], bool(row["readable"])) for row in rows}


def record(db, source, decision_id, decision, *, url, now, state, format_version):
    """Speichert eine Fassung nur bei neuem Inhalt. Liefert ``new``, ``changed`` oder ``unchanged``."""
    # Zustand der Quelle und Zerlegung steuern nur den nächsten Abruf, die Fassungen selbst bleiben unverändert.
    db.execute("INSERT INTO legal_decisions (id, source, recorded_at, source_state, format_version) VALUES (?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE "
               "SET source_state = excluded.source_state, format_version = excluded.format_version", (decision_id, source, now, state, format_version))
    latest = _latest(db, decision_id)
    if latest and not latest["withdrawn"] and latest["content_hash"] == decision.hash:
        return "unchanged"
    version_id = db.execute(
        "INSERT INTO legal_decision_versions (decision_id, court, panel, kind, decided_on, file_numbers, ecli, content_hash, source_url, recorded_at, language) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (decision_id, decision.court, decision.panel, decision.kind, decision.decided_on, decision.file_numbers, decision.ecli, decision.hash, url, now, decision.language)).lastrowid
    db.executemany("INSERT INTO legal_decision_norms (version_id, position, name, label, as_of) VALUES (?, ?, ?, ?, ?)",
                   [(version_id, position, item.name, item.label, item.as_of) for position, item in enumerate(decision.norms)])
    db.executemany("INSERT INTO legal_decision_passages (version_id, position, section, number, text) VALUES (?, ?, ?, ?, ?)",
                   [(version_id, position, item.section, item.number, item.text) for position, item in enumerate(decision.passages)])
    _analyse(db, version_id, now)
    return "changed" if latest else "new"


def _analyse(db, version_id, now):
    court, decided_on, language = db.execute("SELECT court, decided_on, language FROM legal_decision_versions WHERE id = ?", (version_id,)).fetchone()
    norms = [tuple(row) for row in db.execute("SELECT name, label, as_of FROM legal_decision_norms WHERE version_id = ? ORDER BY position", (version_id,))]
    passages = [tuple(row) for row in db.execute("SELECT position, text FROM legal_decision_passages WHERE version_id = ? ORDER BY position", (version_id,))]
    db.execute("INSERT INTO legal_citation_runs (version_id, rule_version, recorded_at) VALUES (?, ?, ?)", (version_id, citations.VERSION, now))
    db.executemany("INSERT INTO legal_citations (version_id, rule_version, position, act_id, key, label, origin, unclear) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   [(version_id, citations.VERSION, item.position, item.act_id, item.key, item.label, item.origin, item.unclear)
                    for item in citations.analyse(court, decided_on, norms, passages, language)])


def pending_analyses(db, limit):
    """Fassungen, die mit den heutigen Regeln noch nicht ausgewertet sind."""
    return [row[0] for row in db.execute(
        "SELECT v.id FROM legal_decision_versions v WHERE NOT EXISTS (SELECT 1 FROM legal_citation_runs r WHERE r.version_id = v.id AND r.rule_version = ?) "
        "AND NOT EXISTS (SELECT 1 FROM legal_decision_withdrawals w WHERE w.version_id = v.id) ORDER BY v.id LIMIT ?", (citations.VERSION, limit))]


def analyse_versions(db, version_ids, now):
    for version_id in version_ids:
        _analyse(db, version_id, now)


def withdraw(db, decision_id, now):
    """Rückruf durch die Quelle: Texte aller Fassungen löschen, Kennung und Prüfsumme bleiben als Nachweis."""
    versions = [row[0] for row in db.execute("SELECT id FROM legal_decision_versions v WHERE decision_id = ? AND NOT EXISTS (SELECT 1 FROM "
                                             "legal_decision_withdrawals w WHERE w.version_id = v.id)", (decision_id,))]
    for version_id in versions:
        db.execute("INSERT INTO legal_decision_withdrawals (version_id, recorded_at) VALUES (?, ?)", (version_id, now))
        db.execute("DELETE FROM legal_decision_passages WHERE version_id = ?", (version_id,))
        # Die Begründung eines Modells kann den Sachverhalt wiedergeben.
        db.execute("DELETE FROM legal_prediction_reasonings WHERE (run_id, position) IN (SELECT r.id, c.position FROM legal_prediction_runs r "
                   "JOIN legal_prediction_cases c ON c.set_id = r.set_id WHERE c.version_id = ?)", (version_id,))
    return bool(versions)


def news(db, provisions, since, decided_after=""):
    """Satz über Entscheidungen zu den Vorschriften, die erst nach ``since`` in den Bestand kamen, sonst leer."""
    if not provisions:
        return ""
    rows = db.execute(
        f"SELECT DISTINCT v.court, v.decided_on, v.file_numbers FROM legal_citations c JOIN legal_decision_versions v ON v.id = c.version_id "
        f"WHERE (c.act_id, c.key) IN (VALUES {', '.join(['(?, ?)'] * len(provisions))}) AND c.rule_version = ? AND c.unclear = '' AND v.recorded_at > ? AND v.decided_on > ? "
        "AND NOT EXISTS (SELECT 1 FROM legal_decision_versions e WHERE e.decision_id = v.decision_id AND e.recorded_at <= ?) "
        "AND NOT EXISTS (SELECT 1 FROM legal_decision_withdrawals w WHERE w.version_id = v.id) ORDER BY v.decided_on DESC LIMIT 4",
        (*(value for pair in provisions for value in pair), citations.VERSION, since, decided_after, since)).fetchall()
    named = ", ".join(f"{row['court']} {row['file_numbers']} vom {row['decided_on']}" for row in rows[:3])
    return f"Neue Entscheidung zu einer genannten Vorschrift: {named}{' und weitere' if len(rows) > 3 else ''}." if rows else ""


def last_run(db, source):
    row = db and db.execute("SELECT recorded_at, result, detail, added, changed, withdrawn, failed FROM legal_runs WHERE source = ? "
                            "ORDER BY id DESC LIMIT 1", (source,)).fetchone()
    return {"source": SOURCES[source].name, "last": dict(row) if row else None}


def last_complete(db, source):
    """Beginn des letzten vollständigen Laufs. Ab hier sind Änderungen nachzuholen."""
    return db.execute("SELECT MAX(started_at) FROM legal_runs WHERE source = ? AND result = 'complete'", (source,)).fetchone()[0]


def _text(db, version_id, section):
    return "\n".join(row[0] for row in db.execute("SELECT text FROM legal_decision_passages WHERE version_id = ? AND section = ? ORDER BY position",
                                                  (version_id, section)))


def _summary(db, row):
    head = {name: row[name] for name in ("court", "panel", "kind", "decided_on", "file_numbers", "ecli", "recorded_at", "language")}
    return {"id": row["decision_id"], "url": row["source_url"], "title": _text(db, row["id"], TITLE), "lead": _text(db, row["id"], LEAD)} | head


def overview(db):
    """Zahl der Entscheidungen je Gericht und letzter Lauf je Quelle."""
    courts = [] if db is None else [dict(row) for row in db.execute(
        f"SELECT v.court, COUNT(*) AS count, MAX(v.decided_on) AS newest FROM legal_decision_versions v WHERE {CURRENT} GROUP BY v.court ORDER BY count DESC")]
    return {"courts": courts, "runs": [last_run(db, source) for source in DECISION_SOURCES]}


def search(db, query="", court="", page=1):
    """Neueste zuerst. Gesucht wird in Aktenzeichen, ECLI, Titel und Leitsatz."""
    if db is None:
        return {"decisions": [], "total": 0, "page": page, "size": PAGE}
    where, values = [CURRENT], []
    if court:
        where.append("v.court = ?")
        values.append(court)
    for word in query.split():
        pattern = "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        where.append("(v.file_numbers LIKE ? ESCAPE '\\' OR v.ecli LIKE ? ESCAPE '\\' OR EXISTS (SELECT 1 FROM legal_decision_passages p "
                     "WHERE p.version_id = v.id AND p.section IN (?, ?) AND p.text LIKE ? ESCAPE '\\'))")
        values += [pattern, pattern, TITLE, LEAD, pattern]
    source = f"FROM legal_decision_versions v WHERE {' AND '.join(where)}"
    rows = db.execute(f"SELECT {_HEAD} {source} ORDER BY v.decided_on DESC, v.id DESC LIMIT ? OFFSET ?", (*values, PAGE, (page - 1) * PAGE)).fetchall()
    return {"decisions": [_summary(db, row) for row in rows], "total": db.execute(f"SELECT COUNT(*) {source}", values).fetchone()[0], "page": page, "size": PAGE}


def citing(db, act_id, key, page=1):
    """Entscheidungen zu einer Vorschrift. Vom Gericht oder Amt angegebene zuerst, zweifelhafte zuletzt."""
    act(act_id)
    if db is None:
        return {"decisions": [], "total": 0, "page": page, "size": PAGE}
    source = (f"FROM legal_citations c JOIN legal_decision_versions v ON v.id = c.version_id WHERE c.act_id = ? AND c.key = ? AND c.rule_version = ? AND {CURRENT} "
              "GROUP BY v.id")
    values = (act_id, key, citations.VERSION)
    rows = db.execute(f"SELECT {_HEAD}, MIN(c.unclear <> '') AS doubtful, MAX(c.origin = 'source') AS given {source} "
                      "ORDER BY doubtful, given DESC, v.decided_on DESC, v.id DESC LIMIT ? OFFSET ?", (*values, PAGE, (page - 1) * PAGE)).fetchall()
    result = []
    for row in rows:
        places = [dict(item) for item in db.execute(
            "SELECT DISTINCT c.label, c.origin, c.unclear, p.section, p.number FROM legal_citations c LEFT JOIN legal_decision_passages p "
            "ON p.version_id = c.version_id AND p.position = c.position WHERE c.version_id = ? AND c.act_id = ? AND c.key = ? AND c.rule_version = ? ORDER BY c.id",
            (row["id"], *values))]
        reasons = sorted({item["unclear"] for item in places if item["unclear"]}) if row["doubtful"] else []
        result.append(_summary(db, row) | {"given": bool(row["given"]), "unclear": [citations.REASONS[reason] for reason in reasons],
                                           "labels": list(dict.fromkeys(item["label"] for item in places)),
                                           "places": list(dict.fromkeys(f"Rn. {item['number']}" if item["number"] else item["section"]
                                                                        for item in places if item["section"]))})
    return {"decisions": result, "total": db.execute(f"SELECT COUNT(*) FROM (SELECT v.id {source})", values).fetchone()[0], "page": page, "size": PAGE}


def details(db, decision_id):
    row = db and db.execute(f"SELECT {_HEAD}, v.content_hash, (SELECT recorded_at FROM legal_decision_withdrawals w WHERE w.version_id = v.id) AS withdrawn_at "
                            "FROM legal_decision_versions v WHERE v.decision_id = ? ORDER BY v.id DESC LIMIT 1", (decision_id,)).fetchone()
    if not row:
        return None
    cited = {}
    for item in db.execute("SELECT c.act_id, c.key, c.label, c.origin, c.unclear, EXISTS (SELECT 1 FROM legal_provision_versions p WHERE p.act_id = c.act_id "
                           "AND p.key = c.key) AS known FROM legal_citations c WHERE c.version_id = ? AND c.rule_version = ? ORDER BY c.id",
                           (row["id"], citations.VERSION)):
        name = f"{'§' if ACTS[item['act_id']].source == 'gii' else 'Art.'} {item['key'].removeprefix('p').removeprefix('art')}"
        entry = cited.setdefault((item["act_id"], item["key"], item["unclear"]), {
            "act": item["act_id"], "key": item["key"], "name": f"{'Anhang' if item['key'] == 'anx' else name} {ACTS[item['act_id']].abbreviation}",
            "given": False, "unclear": citations.REASONS.get(item["unclear"], ""), "known": bool(item["known"]) and not item["unclear"], "labels": []})
        entry["given"] |= item["origin"] == "source"
        if item["label"] not in entry["labels"]:
            entry["labels"].append(item["label"])
    passages = [dict(item) for item in db.execute("SELECT section, number, text FROM legal_decision_passages WHERE version_id = ? ORDER BY position", (row["id"],))]
    versions = db.execute("SELECT COUNT(*) FROM legal_decision_versions WHERE decision_id = ?", (decision_id,)).fetchone()[0]
    return _summary(db, row) | {"withdrawn_at": row["withdrawn_at"], "content_hash": row["content_hash"], "versions": versions, "passages": passages,
                                "citations": sorted(cited.values(), key=lambda item: (bool(item["unclear"]), not item["given"]))}
