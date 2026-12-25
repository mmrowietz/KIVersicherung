"""SQL der Rechtsdatenbank. Transaktionen öffnet ``database/legal_store.py``."""
from ....database import clock
from .register import ACTS, BINDING, SOURCES, act

_VERSION = "id, source_version, title, status, valid_from, valid_from_basis, source_url, recorded_at"


def _ensure_act(db, item, now):
    db.execute("INSERT OR IGNORE INTO legal_acts (id, source, reference, jurisdiction, recorded_at) VALUES (?, ?, ?, ?, ?)",
               (item.id, item.source, item.reference, item.jurisdiction, now))


def _fetch(db, item, source_version, result, version_id, *, started, now, etag="", detail="", format_version):
    db.execute("INSERT INTO legal_fetches (act_id, source_version, started_at, recorded_at, result, detail, etag, format_version, version_id) "
               "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (item.id, source_version, started, now, result, detail, etag, format_version, version_id))


def _latest(db, act_id, source_version):
    return db.execute("SELECT id, content_hash FROM legal_act_versions WHERE act_id = ? AND source_version = ? ORDER BY id DESC LIMIT 1",
                      (act_id, source_version)).fetchone()


def record_success(db, item, source_version, parsed, *, valid_from, basis, url, started, now, etag, format_version):
    """Speichert eine Fassung nur, wenn sich ihr Inhalt geändert hat. Liefert ``new`` oder ``unchanged``."""
    _ensure_act(db, item, now)
    latest = _latest(db, item.id, source_version)
    fetch = {"started": started, "now": now, "etag": etag, "format_version": format_version}
    if latest and latest["content_hash"] == parsed.hash:
        _fetch(db, item, source_version, "unchanged", latest["id"], **fetch)
        return "unchanged"
    version_id = db.execute(
        "INSERT INTO legal_act_versions (act_id, source_version, title, status, valid_from, valid_from_basis, content_hash, format_version, "
        "source_url, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (item.id, source_version, parsed.title, parsed.status, valid_from, basis, parsed.hash, format_version, url, now)).lastrowid
    for position, provision in enumerate(parsed.provisions):
        db.execute("INSERT OR IGNORE INTO legal_provision_versions (act_id, key, label, title, text, note, content_hash, recorded_at) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (item.id, provision.key, provision.label, provision.title, provision.text, provision.note, provision.hash, now))
        db.execute("INSERT INTO legal_act_version_provisions (version_id, position, provision_id) SELECT ?, ?, id FROM legal_provision_versions "
                   "WHERE act_id = ? AND key = ? AND content_hash = ?", (version_id, position, item.id, provision.key, provision.hash))
    _fetch(db, item, source_version, "new", version_id, **fetch)
    return "new"


def record_unchanged(db, item, source_version, *, started, now, etag, format_version):
    latest = _latest(db, item.id, source_version)
    _fetch(db, item, source_version, "unchanged", latest["id"], started=started, now=now, etag=etag, format_version=format_version)


def record_failure(db, item, source_version, detail, *, started, now, format_version):
    _ensure_act(db, item, now)
    _fetch(db, item, source_version, "failed", None, started=started, now=now, detail=detail, format_version=format_version)


def known_etag(db, act_id, source_version, format_version):
    """Kennzeichen des letzten erfolgreichen Abrufs. Es gilt nur für dieselbe Zerlegung."""
    row = db.execute("SELECT etag, format_version FROM legal_fetches WHERE act_id = ? AND source_version = ? AND result <> 'failed' "
                     "ORDER BY id DESC LIMIT 1", (act_id, source_version)).fetchone()
    return row["etag"] if row and row["format_version"] == format_version else ""


def stored_versions(db, act_id):
    """Kennung der Quelle zu fachlichem Beginn, für alle gespeicherten Fassungen."""
    return {row["source_version"]: row["valid_from"] for row in db.execute("SELECT source_version, valid_from FROM legal_act_versions WHERE act_id = ?", (act_id,))}


def _register_entry(item):
    label, meaning = BINDING[item.binding]
    return {"id": item.id, "abbreviation": item.abbreviation, "name": item.name, "jurisdiction": item.jurisdiction, "note": item.note,
            "binding": {"code": item.binding, "label": label, "meaning": meaning}, "source": SOURCES[item.source].name, "url": item.public_url}


def version_at(db, act_id, on, known=None):
    """Fassung, die an ``on`` galt, nach dem Kenntnisstand ``known``. Eine spätere Berichtigung derselben Fassung geht vor."""
    row = db.execute(f"SELECT {_VERSION} FROM legal_act_versions WHERE act_id = ? AND valid_from <= ? AND (? IS NULL OR recorded_at <= ?) "
                     "ORDER BY valid_from DESC, id DESC LIMIT 1", (act_id, on, known, known)).fetchone()
    return dict(row) if row else None


def _wording(db, version, key):
    """Bezeichnung, Titel und Text einer Vorschrift in einer Fassung, sonst ``None``."""
    row = version and db.execute("SELECT p.label, p.title, p.text FROM legal_act_version_provisions m JOIN legal_provision_versions p ON p.id = m.provision_id "
                                 "WHERE m.version_id = ? AND p.key = ?", (version["id"], key)).fetchone()
    return tuple(row) if row else None


def wording_at(db, act_id, key, on, known=None):
    return _wording(db, version_at(db, act_id, on, known), key)


def provision_at(db, act_id, key, on):
    """Gespeicherter Wortlaut einer Vorschrift an einem Tag mit seiner Kennung, sonst ``None``."""
    version = version_at(db, act_id, on)
    return version and db.execute("SELECT p.id, p.text FROM legal_act_version_provisions m JOIN legal_provision_versions p ON p.id = m.provision_id WHERE m.version_id = ? AND p.key = ?",
                                  (version["id"], key)).fetchone()


def provision_name(db, act_id, key):
    row = db.execute("SELECT label FROM legal_provision_versions WHERE act_id = ? AND key = ? ORDER BY id DESC LIMIT 1", (act_id, key)).fetchone()
    return f"{row['label'] if row else key} {act(act_id).abbreviation}"


def wording_change(db, act_id, key, since, today, on=""):
    """Satz über einen neuen oder angekündigten Wortlaut gegenüber dem Kenntnisstand ``since``, sonst leer.

    ``on`` nennt einen Prüfzeitpunkt. Liegt er in der Zukunft, zählt der Wortlaut an diesem Tag.
    """
    day, today = max(clock.business_day(since), on), max(today, on)
    before, current = wording_at(db, act_id, key, day, since), wording_at(db, act_id, key, today)
    if before is None and version_at(db, act_id, day, since) is None:
        return ""  # Der Rechtsakt war noch nicht abgerufen, eine Änderung ist nicht feststellbar.
    if before != current:
        return f"{provision_name(db, act_id, key)} hat einen neuen Wortlaut." if current else f"{provision_name(db, act_id, key)} ist entfallen."
    for version in db.execute("SELECT id, valid_from FROM legal_act_versions WHERE act_id = ? AND valid_from > ? AND recorded_at > ? ORDER BY valid_from, id", (act_id, today, since)):
        if _wording(db, version, key) != current:
            return f"{provision_name(db, act_id, key)} hat ab {version['valid_from']} einen neuen Wortlaut."
    return ""


def _versions(db, act_id, today):
    """Alle Fassungen mit der Zahl neuer, geänderter und entfallener Vorschriften gegenüber der vorherigen."""
    rows = [dict(row) for row in db.execute(f"SELECT {_VERSION} FROM legal_act_versions WHERE act_id = ? ORDER BY valid_from, id", (act_id,))]
    current, before = version_at(db, act_id, today), None
    for row in rows:
        content = {item["key"]: item["provision_id"] for item in db.execute(
            "SELECT p.key, m.provision_id FROM legal_act_version_provisions m JOIN legal_provision_versions p ON p.id = m.provision_id "
            "WHERE m.version_id = ?", (row["id"],))}
        row["provisions"] = len(content)
        row["changes"] = None if before is None else {
            "added": len(content.keys() - before.keys()), "removed": len(before.keys() - content.keys()),
            "changed": sum(content[key] != before[key] for key in content.keys() & before.keys())}
        replaced = any(other["valid_from"] == row["valid_from"] and other["id"] > row["id"] for other in rows)
        row["state"] = "replaced" if replaced else "future" if row["valid_from"] > today else "current" if current and row["id"] == current["id"] else "past"
        before = content
    return rows[::-1]


def _last_fetches(db, act_id):
    newest = db.execute("SELECT recorded_at, result, detail FROM legal_fetches WHERE act_id = ? ORDER BY id DESC LIMIT 1", (act_id,)).fetchone()
    success = db.execute("SELECT MAX(recorded_at) FROM legal_fetches WHERE act_id = ? AND result <> 'failed'", (act_id,)).fetchone()[0]
    # Fehlgeschlagen ist der Stand, solange eine Fassung nach dem Fehler nicht erneut gelesen wurde.
    failure = db.execute("SELECT f.recorded_at, f.detail FROM legal_fetches f WHERE f.act_id = ? AND f.result = 'failed' AND NOT EXISTS ("
                         "SELECT 1 FROM legal_fetches n WHERE n.act_id = f.act_id AND f.source_version IN ('', n.source_version) AND n.id > f.id "
                         "AND n.result <> 'failed') ORDER BY f.id DESC LIMIT 1", (act_id,)).fetchone()
    return {"checked_at": newest["recorded_at"] if newest else None, "succeeded_at": success, "failure": dict(failure) if failure else None}


def overview(db, today):
    acts = []
    for item in ACTS.values():
        entry = _register_entry(item) | {"current": None, "future": 0, "checked_at": None, "succeeded_at": None, "failure": None}
        if db:
            entry |= {"current": version_at(db, item.id, today), **_last_fetches(db, item.id),
                      "future": db.execute("SELECT COUNT(DISTINCT valid_from) FROM legal_act_versions WHERE act_id = ? AND valid_from > ?",
                                           (item.id, today)).fetchone()[0]}
        acts.append(entry)
    return {"acts": acts, "sources": [{"name": s.name, "publisher": s.publisher, "url": s.url, "coverage": s.coverage, "terms": s.terms,
                                       "gaps": s.gaps} for s in SOURCES.values()]}


def act_details(db, act_id, today, on=None, known=None):
    item, on = act(act_id), on or today
    result = _register_entry(item) | {"on": on, "known": known, "version": None, "provisions": [], "versions": []}
    if db is None:
        return result
    result |= {"versions": _versions(db, act_id, today), "version": version_at(db, act_id, on, known), **_last_fetches(db, act_id)}
    if result["version"]:
        result["provisions"] = [dict(row) for row in db.execute(
            "SELECT p.key, p.label, p.title FROM legal_act_version_provisions m JOIN legal_provision_versions p ON p.id = m.provision_id "
            "WHERE m.version_id = ? ORDER BY m.position", (result["version"]["id"],))]
    return result


def provision_details(db, act_id, key, today):
    """Alle Wortlaute einer Vorschrift mit den Fassungen des Rechtsakts, in denen sie stehen. Neueste zuerst."""
    item = act(act_id)
    versions = _versions(db, act_id, today) if db else []
    wordings = []
    for version in versions[::-1]:
        row = db.execute("SELECT p.id, p.label, p.title, p.text, p.note FROM legal_act_version_provisions m "
                         "JOIN legal_provision_versions p ON p.id = m.provision_id WHERE m.version_id = ? AND p.key = ?", (version["id"], key)).fetchone()
        reference = {name: version[name] for name in ("source_version", "valid_from", "valid_from_basis", "state", "status", "recorded_at", "source_url")}
        if wordings and (row["id"] if row else None) == wordings[-1]["id"]:
            wordings[-1]["versions"].insert(0, reference)
        elif row or wordings:  # Vor der ersten Fassung mit dieser Vorschrift gibt es nichts zu zeigen.
            wordings.append((dict(row) if row else {"id": None, "label": "", "title": "", "text": "", "note": ""}) | {"versions": [reference]})
    if not wordings:
        return None
    return _register_entry(item) | {"key": key, "wordings": wordings[::-1]}
