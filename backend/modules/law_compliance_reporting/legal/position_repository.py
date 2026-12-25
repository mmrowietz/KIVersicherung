"""SQL für Aufsichtspositionen, ihre Fassungen, Zitate und Erklärungen zur Übernahme. Transaktionen öffnet ``database/legal_store.py``."""
import re

from . import citations, classifications, positions
from .decision_repository import last_run
from .register import ACTS, BINDING, SOURCES, act

PAGE = 25
STATUS_LABELS = {"draft": "Entwurf", "future": "Künftig anzuwenden", "current": "Geltend", "repealed": "Aufgehoben"}
_CURRENT = "v.id = (SELECT MAX(n.id) FROM legal_position_versions n WHERE n.position_id = v.position_id)"
_ADOPTION = "(SELECT MAX(a.id) FROM legal_adoptions a WHERE a.reference_key = v.reference_key AND v.reference_key <> '')"
_FROM = f"FROM legal_position_versions v JOIN legal_positions p ON p.id = v.position_id LEFT JOIN legal_adoptions a ON a.id = {_ADOPTION}"
# Hinweise der BaFin zum Ende einer Leitlinie: „Die Leitlinien wurden aufgehoben“, „Anwendung endete am 17. Januar 2025.“
_REPEALED = "(v.status = 'repealed' OR a.note LIKE '%aufgehoben%' OR a.note LIKE 'Anwendung endete%')"
_STATUS = (f"CASE WHEN v.status = 'draft' THEN 'draft' WHEN {_REPEALED} THEN 'repealed' "
           "WHEN COALESCE(NULLIF(v.applicable_from, ''), a.applicable_from, '') > :today THEN 'future' ELSE 'current' END")
_HEAD = (f"SELECT v.*, p.source, p.listed_at, a.id AS adoption_id, a.statement, a.note, a.table_date, a.applicable_from AS adoption_from, a.source_url AS adoption_url, "
         f"{_STATUS} AS state {_FROM}")


def stored(db, source):
    """Kennung, Zustand der Quelle, Zerlegung und ob Text vorliegt."""
    rows = db.execute(f"SELECT v.position_id, p.source_state, p.format_version, EXISTS (SELECT 1 FROM legal_position_passages t WHERE t.version_id = v.id) AS readable "
                      f"FROM legal_position_versions v JOIN legal_positions p ON p.id = v.position_id WHERE p.source = ? AND {_CURRENT}", (source,))
    return {row["position_id"]: (row["source_state"], row["format_version"], bool(row["readable"])) for row in rows}


def record(db, source, position_id, position, *, url, now, state, format_version):
    """Speichert eine Fassung nur bei neuem Inhalt. Liefert ``new``, ``changed`` oder ``unchanged``."""
    db.execute("INSERT INTO legal_positions (id, source, source_state, format_version, recorded_at, listed_at) VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE "
               "SET source_state = excluded.source_state, format_version = excluded.format_version, listed_at = excluded.listed_at",
               (position_id, source, state, format_version, now, now))
    latest = db.execute("SELECT content_hash FROM legal_position_versions WHERE position_id = ? ORDER BY id DESC LIMIT 1", (position_id,)).fetchone()
    if latest and latest["content_hash"] == position.hash:
        return "unchanged"
    version_id = db.execute(
        "INSERT INTO legal_position_versions (position_id, kind, reference, reference_key, title, summary, status, published_on, applicable_from, language, "
        "source_url, document_url, content_hash, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (position_id, position.kind, position.reference, positions.reference_key(position.reference), position.title, position.summary, position.status,
         position.published_on, position.applicable_from, position.language, url, position.document_url, position.hash, now)).lastrowid
    db.executemany("INSERT INTO legal_position_passages (version_id, position, section, number, text) VALUES (?, ?, ?, ?, ?)",
                   [(version_id, index, item.section, item.number, item.text) for index, item in enumerate(position.passages)])
    _analyse(db, version_id, now)
    return "changed" if latest else "new"


def listed(db, position_ids, now):
    """Hält fest, dass die Quelle die Dokumente weiterhin anbietet."""
    db.executemany("UPDATE legal_positions SET listed_at = ? WHERE id = ?", [(now, position_id) for position_id in position_ids])


def _analyse(db, version_id, now):
    row = db.execute("SELECT title, summary, language, published_on FROM legal_position_versions WHERE id = ?", (version_id,)).fetchone()
    texts = [(None, f"{row['title']}\n{row['summary']}")] + [tuple(item) for item in db.execute(
        "SELECT position, text FROM legal_position_passages WHERE version_id = ? ORDER BY position", (version_id,))]
    db.execute("INSERT INTO legal_position_citation_runs (version_id, rule_version, recorded_at) VALUES (?, ?, ?)", (version_id, citations.VERSION, now))
    found = []
    for position, text in texts:
        # Titel und Beschreibung der EIOPA sind auch bei deutschem Wortlaut englisch.
        found += citations.in_text(text, row["published_on"], position) if row["language"] == "de" else []
        found += citations.in_foreign_text(text, position) if row["language"] != "de" or position is None else []
    db.executemany("INSERT INTO legal_position_citations (version_id, rule_version, position, act_id, key, label, unclear) VALUES (?, ?, ?, ?, ?, ?, ?)",
                   [(version_id, citations.VERSION, item.position, item.act_id, item.key, item.label, item.unclear) for item in found])


def analyse_pending(db, now):
    """Wertet gespeicherte Positionen nach einer Regeländerung neu aus."""
    pending = [row[0] for row in db.execute("SELECT v.id FROM legal_position_versions v WHERE NOT EXISTS (SELECT 1 FROM legal_position_citation_runs r "
                                            "WHERE r.version_id = v.id AND r.rule_version = ?)", (citations.VERSION,))]
    for version_id in pending:
        _analyse(db, version_id, now)
    return len(pending)


def record_adoptions(db, table_date, rows, *, url, now):
    """Speichert geänderte Erklärungen der BaFin als neue Zeile. Liefert ihre Zahl."""
    changed = 0
    for item in rows:
        key, content = positions.reference_key(item.reference), (item.reference, item.title, item.published_on, item.applicable_from, item.statement, item.note)
        latest = db.execute("SELECT reference, title, published_on, applicable_from, statement, note FROM legal_adoptions WHERE reference_key = ? ORDER BY id DESC LIMIT 1",
                            (key,)).fetchone()
        if latest and tuple(latest) == content:
            continue
        db.execute("INSERT INTO legal_adoptions (reference_key, reference, title, published_on, applicable_from, statement, note, table_date, source_url, recorded_at) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (key, *content, table_date, url, now))
        changed += 1
    return changed


def _adoption(row):
    return {"statement": row["statement"], "note": row["note"], "table_date": row["table_date"], "url": row["adoption_url"]} if row["adoption_id"] else None


def _recheck(db, row):
    """Warum eine Einordnung erneut zu prüfen ist, seit sie gespeichert wurde."""
    made = classifications.latest(db, row["position_id"])
    if not made:
        return []
    reasons = []
    if made["version_id"] != row["id"]:
        reasons.append("Seit der Einordnung gibt es eine neue Fassung.")
    if made["adoption_id"] != row["adoption_id"]:
        reasons.append("Die BaFin hat ihre Erklärung zur Übernahme geändert.")
    decisions = db.execute(
        "SELECT DISTINCT d.court, d.decided_on, d.file_numbers FROM legal_position_citations c JOIN legal_citations j ON j.act_id = c.act_id AND j.key = c.key "
        "AND j.rule_version = c.rule_version AND j.unclear = '' JOIN legal_decision_versions d ON d.id = j.version_id "
        "WHERE c.version_id = ? AND c.rule_version = ? AND d.recorded_at > ? AND d.decided_on > ? "
        "AND NOT EXISTS (SELECT 1 FROM legal_decision_versions e WHERE e.decision_id = d.decision_id AND e.recorded_at <= ?) "
        "AND NOT EXISTS (SELECT 1 FROM legal_decision_withdrawals w WHERE w.version_id = d.id) ORDER BY d.decided_on DESC LIMIT 4",
        (row["id"], citations.VERSION, made["recorded_at"], row["published_on"], made["recorded_at"])).fetchall()
    if decisions:
        named = ", ".join(f"{item['court']} {item['file_numbers']} vom {item['decided_on']}" for item in decisions[:3])
        reasons.append(f"Neue Entscheidung zu einer genannten Vorschrift: {named}{' und weitere' if len(decisions) > 3 else ''}.")
    return reasons


def _summary(db, row):
    label, binding = positions.KINDS[row["kind"]]
    made = classifications.latest(db, row["position_id"])
    return {"id": row["position_id"], "source": SOURCES[row["source"]].name, "publisher": SOURCES[row["source"]].publisher, "kind": label,
            "binding": {"id": binding, "label": BINDING[binding][0], "meaning": BINDING[binding][1]}, "state": row["state"], "state_label": STATUS_LABELS[row["state"]],
            "applicable_from": row["applicable_from"] or row["adoption_from"] or "", "adoption": _adoption(row),
            "classification": classifications.describe(db, made) if made else None, "recheck": _recheck(db, row)} | {
                name: row[name] for name in ("reference", "title", "published_on", "language", "source_url", "document_url", "recorded_at")}


def overview(db):
    counts = [] if db is None else [{"source": SOURCES[row["source"]].name, "kind": positions.KINDS[row["kind"]][0], "count": row["count"]} for row in db.execute(
        f"SELECT p.source, v.kind, COUNT(*) AS count {_FROM} WHERE {_CURRENT} GROUP BY p.source, v.kind ORDER BY p.source, count DESC")]
    return {"counts": counts, "runs": [last_run(db, source) for source in ("bafin", "eiopa")]}


def _list(db, today, where, values, page, order="v.published_on DESC, v.id DESC"):
    parameters = values | {"today": today}
    condition = " AND ".join([_CURRENT, *where])
    rows = db.execute(f"{_HEAD} WHERE {condition} ORDER BY {order} LIMIT {PAGE} OFFSET {(page - 1) * PAGE}", parameters).fetchall()
    total = db.execute(f"SELECT COUNT(*) {_FROM} WHERE {condition}", parameters).fetchone()[0]
    return {"positions": [_summary(db, row) for row in rows], "total": total, "page": page, "size": PAGE}


def search(db, today, *, query="", source="", kind="", state="", stance="", page=1):
    """Neueste zuerst. Gesucht wird in Nummer, Titel, Beschreibung und Wortlaut."""
    if db is None:
        return {"positions": [], "total": 0, "page": page, "size": PAGE}
    where, values = [], {"source": source, "kind": kind, "state": state, "stance": stance}
    if source:
        where.append("p.source = :source")
    if kind:
        where.append("v.kind = :kind")
    if state:
        where.append(f"{_STATUS} = :state")
    if stance:
        latest = "(SELECT MAX(c.id) FROM legal_classifications c JOIN legal_position_versions o ON o.id = c.version_id WHERE o.position_id = v.position_id)"
        where.append(f"{latest} IS NULL" if stance == "none" else f"(SELECT c.stance FROM legal_classifications c WHERE c.id = {latest}) = :stance")
    for index, word in enumerate(query.split()):
        values[f"word{index}"] = "%" + re.sub(r"([\\%_])", r"\\\1", word) + "%"
        like = f"LIKE :word{index} ESCAPE '\\'"
        where.append(f"(v.reference {like} OR v.title {like} OR v.summary {like} OR EXISTS (SELECT 1 FROM legal_position_passages t WHERE t.version_id = v.id AND t.text {like}))")
    return _list(db, today, where, values, page)


def citing(db, act_id, key, page, today):
    """Positionen, deren Wortlaut eine Vorschrift nennt."""
    act(act_id)
    if db is None:
        return {"positions": [], "total": 0, "page": page, "size": PAGE}
    values = {"act": act_id, "key": key, "rules": citations.VERSION}
    result = _list(db, today, ["v.id IN (SELECT c.version_id FROM legal_position_citations c WHERE c.act_id = :act AND c.key = :key AND c.rule_version = :rules)"], values, page)
    for item in result["positions"]:
        places = db.execute("SELECT DISTINCT t.section, t.number FROM legal_position_citations c JOIN legal_position_versions v ON v.id = c.version_id "
                            f"LEFT JOIN legal_position_passages t ON t.version_id = c.version_id AND t.position = c.position WHERE v.position_id = :id AND {_CURRENT} "
                            "AND c.act_id = :act AND c.key = :key AND c.rule_version = :rules ORDER BY c.id", values | {"id": item["id"]}).fetchall()
        item["places"] = list(dict.fromkeys(f"Rn. {row['number']}" if row["number"] else row["section"] or "Titel oder Beschreibung" for row in places))
    return result


def adoptions(db):
    rows = [] if db is None else db.execute("SELECT * FROM legal_adoptions WHERE id IN (SELECT MAX(id) FROM legal_adoptions GROUP BY reference_key) ORDER BY published_on DESC, id")
    return [{name: row[name] for name in ("reference", "title", "published_on", "applicable_from", "statement", "note", "table_date", "source_url")} for row in rows]


def details(db, position_id, today):
    row = db and db.execute(f"{_HEAD} WHERE {_CURRENT} AND v.position_id = :id", {"id": position_id, "today": today}).fetchone()
    if not row:
        return None
    cited = {}
    for item in db.execute("SELECT c.act_id, c.key, c.unclear, EXISTS (SELECT 1 FROM legal_provision_versions p WHERE p.act_id = c.act_id AND p.key = c.key) AS known "
                           "FROM legal_position_citations c WHERE c.version_id = ? AND c.rule_version = ? ORDER BY c.id", (row["id"], citations.VERSION)):
        german = ACTS[item["act_id"]].source == "gii"
        name = "Anhang" if item["key"] == "anx" else f"{'§' if german else 'Art.'} {item['key'].removeprefix('p' if german else 'art')}"
        cited.setdefault((item["act_id"], item["key"], item["unclear"]), {
            "act": item["act_id"], "key": item["key"], "name": f"{name} {ACTS[item['act_id']].abbreviation}", "unclear": citations.REASONS.get(item["unclear"], ""),
            "known": bool(item["known"]) and not item["unclear"]})
    passages = [dict(item) for item in db.execute("SELECT section, number, text FROM legal_position_passages WHERE version_id = ? ORDER BY position", (row["id"],))]
    versions = [dict(item) for item in db.execute("SELECT id, title, status, published_on, recorded_at FROM legal_position_versions WHERE position_id = ? ORDER BY id DESC",
                                                  (position_id,))]
    listed = db.execute("SELECT MAX(started_at) FROM legal_runs WHERE source = ? AND result = 'complete'", (row["source"],)).fetchone()[0]
    return _summary(db, row) | {"version_id": row["id"], "summary": row["summary"], "content_hash": row["content_hash"], "passages": passages, "versions": versions,
                                "citations": sorted(cited.values(), key=lambda item: bool(item["unclear"])), "listed_at": row["listed_at"],
                                "delisted": bool(listed and row["listed_at"] < listed), "history": classifications.history(db, position_id)}
