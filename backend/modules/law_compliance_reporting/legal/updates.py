"""Laufende Aktualisierung: Abrufe, ihre Fälligkeit, Ausfälle und die Liste gespeicherter Änderungen.

Transaktionen öffnet ``database/legal_store.py``, den Abruf steuert ``jobs/legal_daily.py``.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from ....database.clock import business_day, day_start
from .positions import KINDS
from .register import ACTS, SOURCES

RULESET = "rechtsabruf-v1"  # Fälligkeit und Wiederholung
ATTEMPTS = 3  # Höchstens so viele gescheiterte Läufe je Abruf und Tag
RETRY_AFTER = timedelta(minutes=50)  # Der Zeitgeber prüft stündlich.
PAGE = 25
DAYS, OUTAGES, ORDERS = 14, 5, 10  # Umfang der Übersicht


@dataclass(frozen=True)
class Feed:
    id: str  # Wie ``source`` in ``legal_runs``
    label: str
    source: str  # Anbieter im Quellenregister. Abrufe desselben Anbieters laufen nacheinander.
    catch_up: str  # Was der nächste Lauf nach einem Ausfall nachholt und was nicht
    rate: int  # Abrufe je Minute ohne eigene Einstellung
    max_rate: int  # Höher lässt sich der Abruf nicht einstellen.


FEEDS = {item.id: item for item in (
    Feed("gii", "Bundesgesetze", "gii", "Der nächste Lauf speichert die dann geltende Fassung. Zwischenzeitliche Fassungen bietet die Quelle nicht an.", 240, 240),
    Feed("eu_acts", "EU-Rechtsakte", "eu", "Der nächste Lauf holt alle Fassungen des Zeitraums nach.", 240, 240),
    Feed("ris", "Entscheidungen der Bundesgerichte", "ris",
         "Der nächste Lauf holt neue, geänderte und zurückgezogene Entscheidungen des ganzen Zeitraums nach. Mehrere Änderungen derselben Entscheidung erscheinen als eine.", 400, 400),
    Feed("eu", "Entscheidungen des Gerichtshofs der EU", "eu",
         "Der nächste Lauf holt neue und geänderte Entscheidungen des ganzen Zeitraums nach. Mehrere Änderungen derselben Entscheidung erscheinen als eine.", 400, 400),
    Feed("nrw", "Entscheidungen der Gerichte in Nordrhein-Westfalen", "nrw",
         "Der nächste Lauf holt neue Entscheidungen, nachgetragene Angaben und Rückrufe nach. Berichtigungen im Text zeigt die Quelle nicht an.", 120, 120),
    Feed("bafin", "Positionen der BaFin", "bafin",
         "Der nächste Lauf holt alle dann verlinkten Dokumente nach. Was in der Zwischenzeit erschien und wieder entfiel, bleibt unbekannt.", 240, 240),
    Feed("eiopa", "Positionen der EIOPA", "eiopa",
         "Der nächste Lauf holt neue und geänderte Dokumente nach. Lehnt der Anbieter Abrufe ab, verteilt sich das auf mehrere Tage.", 1, 6),
    Feed("dsk", "Positionen der Datenschutzkonferenz", "dsk", "Der nächste Lauf holt alle dann verlinkten Dokumente nach.", 60, 60),
    Feed("edsa", "Positionen des EDSA", "edsa", "Der nächste Lauf holt neue und geänderte Dokumente nach.", 60, 60),
)}

STATES = {"ok": "Aktuell", "partial": "Unvollständig", "failed": "Gestört", "late": "Überfällig", "never": "Noch kein Lauf"}
CHANGES = {"new": "Neu", "changed": "Geändert", "withdrawn": "Zurückgezogen"}

_RUN = "started_at, recorded_at, result, detail, found, added, changed, withdrawn, failed, open_documents"


def record_run(db, source, *, started, now, result, detail="", found=0, added=0, changed=0, withdrawn=0, failed=0, open_documents=None):
    """``open_documents``: Dokumente, die der nächste Lauf nachholen muss, ``None`` ohne Angabe."""
    db.execute("INSERT INTO legal_runs (source, started_at, recorded_at, result, detail, found, added, changed, withdrawn, failed, open_documents, ruleset) "
               "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (source, started, now, result, detail, found, added, changed, withdrawn, failed, open_documents, RULESET))


def check_rates(rates):
    """Einstellungen ``{Abruf: Abrufe je Minute}`` innerhalb der Obergrenze des Abrufs."""
    if not isinstance(rates, dict) or not rates:
        raise ValueError("Bitte mindestens eine Abfragerate ändern.")
    for feed, value in rates.items():
        if feed not in FEEDS:
            raise ValueError("Diese Quelle ist nicht bekannt.")
        if type(value) is not int or not 1 <= value <= FEEDS[feed].max_rate:
            raise ValueError(f"{FEEDS[feed].label}: ganze Zahl von 1 bis {FEEDS[feed].max_rate} Abrufen je Minute.")


def stored_rate(db, feed):
    """Zuletzt eingestellte Abrufe je Minute, ohne Einstellung ``None``. Eine später gesenkte Obergrenze gilt auch für alte Werte."""
    row = db.execute("SELECT per_minute FROM legal_fetch_rates WHERE source = ? ORDER BY id DESC LIMIT 1", (feed,)).fetchone()
    return min(row["per_minute"], FEEDS[feed].max_rate) if row else None


def record_rates(db, rates, actor, now):
    """Speichert nur geänderte Werte und liefert deren Abrufe."""
    check_rates(rates)
    changed = [feed for feed, value in rates.items() if value != (stored_rate(db, feed) or FEEDS[feed].rate)]
    db.executemany("INSERT INTO legal_fetch_rates (source, per_minute, actor, recorded_at) VALUES (?, ?, ?, ?)",
                   [(feed, rates[feed], actor, now) for feed in changed])
    return changed


def rate_changes(db):
    rows = db.execute("SELECT source, per_minute, actor, recorded_at FROM legal_fetch_rates ORDER BY id DESC LIMIT ?", (ORDERS,)) if db else []
    return [{"feed": row["source"], "label": FEEDS[row["source"]].label, "per_minute": row["per_minute"], "actor": row["actor"], "recorded_at": row["recorded_at"]}
            for row in rows if row["source"] in FEEDS]


def order_runs(db, feeds, actor, now):
    number = db.execute("INSERT INTO legal_run_orders (actor, recorded_at) VALUES (?, ?)", (actor, now)).lastrowid
    db.executemany("INSERT INTO legal_run_order_feeds (order_id, source) VALUES (?, ?)", [(number, feed) for feed in feeds])
    return number


def finish_run_order(db, order_id, feed, now, *, busy=False):
    """Verknüpft den Auftrag mit seinem Lauf. Je Anbieter läuft nur ein Abruf, der neueste Lauf gehört deshalb zum Auftrag."""
    run_id = None if busy else db.execute("SELECT MAX(id) FROM legal_runs WHERE source = ?", (feed,)).fetchone()[0]
    db.execute("INSERT INTO legal_run_order_results (order_id, source, outcome, run_id, recorded_at) VALUES (?, ?, ?, ?, ?)",
               (order_id, feed, "busy" if busy else "run", run_id, now))


def run_orders(db):
    """Die neuesten Aufträge mit dem Ergebnis je Abruf. ``result`` fehlt, solange der Abruf wartet, läuft oder abgebrochen ist."""
    result = []
    for order in [] if db is None else db.execute("SELECT * FROM legal_run_orders ORDER BY id DESC LIMIT ?", (ORDERS,)).fetchall():
        rows = db.execute("SELECT f.source, r.outcome, l.result, l.added, l.changed, l.withdrawn, l.open_documents FROM legal_run_order_feeds f "
                          "LEFT JOIN legal_run_order_results r ON r.order_id = f.order_id AND r.source = f.source LEFT JOIN legal_runs l ON l.id = r.run_id "
                          "WHERE f.order_id = ?", (order["id"],)).fetchall()
        found = {row["source"]: dict(row) for row in rows}
        result.append({"id": order["id"], "actor": order["actor"], "recorded_at": order["recorded_at"],
                       "feeds": [{"id": feed.id, "label": feed.label} | {key: value for key, value in found[feed.id].items() if key != "source"}
                                 for feed in FEEDS.values() if feed.id in found]})
    return result


def due(db, now):
    """Abrufe ohne brauchbaren Lauf an diesem Tag. Ein gescheiterter Lauf wird frühestens nach ``RETRY_AFTER`` wiederholt."""
    if db is None:
        return list(FEEDS)
    start, result = day_start(business_day(now)), []
    for feed in FEEDS:
        runs = db.execute("SELECT recorded_at, result FROM legal_runs WHERE source = ? AND recorded_at >= ? ORDER BY id", (feed, start)).fetchall()
        waited = not runs or datetime.fromisoformat(now) - datetime.fromisoformat(runs[-1]["recorded_at"]) >= RETRY_AFTER
        if all(run["result"] == "failed" for run in runs) and len(runs) < ATTEMPTS and waited:
            result.append(feed)
    return result


def _outages(succeeded, now):
    """Zeiträume mit mindestens einem ganzen Tag ohne erfolgreichen Lauf, neueste zuerst. ``until`` fehlt, solange der Ausfall andauert."""
    days = [date.fromisoformat(business_day(stamp)) for stamp in succeeded]
    today = date.fromisoformat(business_day(now))
    gaps = [{"since": before.isoformat(), "until": after.isoformat()} for before, after in zip(days, days[1:]) if (after - before).days > 1]
    if days and (today - days[-1]).days > 1:
        gaps.append({"since": days[-1].isoformat(), "until": None})
    return gaps[::-1][:OUTAGES]


def status(db, now):
    """Stand je Abruf: letzter Lauf, letzter vollständiger Lauf, offene Dokumente und Ausfälle."""
    result, yesterday = [], date.fromisoformat(business_day(now)) - timedelta(days=1)
    for feed in FEEDS.values():
        runs = [] if db is None else db.execute(f"SELECT {_RUN} FROM legal_runs WHERE source = ? ORDER BY id DESC LIMIT 1", (feed.id,)).fetchall()
        last = dict(runs[0]) if runs else None
        succeeded = [] if db is None else [row[0] for row in db.execute(
            "SELECT recorded_at FROM legal_runs WHERE source = ? AND result <> 'failed' ORDER BY id", (feed.id,))]
        complete = db and db.execute("SELECT MAX(recorded_at) FROM legal_runs WHERE source = ? AND result = 'complete'", (feed.id,)).fetchone()[0]
        state = ("never" if last is None else "failed" if last["result"] == "failed" else
                 "late" if date.fromisoformat(business_day(last["recorded_at"])) < yesterday else "partial" if last["result"] == "partial" else "ok")
        result.append({"id": feed.id, "label": feed.label, "provider": SOURCES[feed.source].name, "catch_up": feed.catch_up,
                       "state": {"code": state, "label": STATES[state]}, "last": last, "succeeded_at": succeeded[-1] if succeeded else None,
                       "completed_at": complete, "ran_today": bool(last) and business_day(last["recorded_at"]) == business_day(now), "outages": _outages(succeeded, now)})
    return result


# Eine Zeile je gespeicherter Fassung, Rücknahme oder Erklärung. ``name`` und ``detail`` benennt ``_entry``.
_CHANGES = """
    SELECT 'act' AS type, a.source, v.act_id AS id, v.recorded_at, v.valid_from AS dated, v.title AS name, '' AS detail, '' AS extra,
           CASE WHEN EXISTS (SELECT 1 FROM legal_act_versions o WHERE o.act_id = v.act_id AND o.id < v.id) THEN 'changed' ELSE 'new' END AS change
    FROM legal_act_versions v JOIN legal_acts a ON a.id = v.act_id
    UNION ALL
    SELECT 'decision', d.source, v.decision_id, v.recorded_at, v.decided_on, v.court, v.kind, v.file_numbers,
           CASE WHEN EXISTS (SELECT 1 FROM legal_decision_versions o WHERE o.decision_id = v.decision_id AND o.id < v.id) THEN 'changed' ELSE 'new' END
    FROM legal_decision_versions v JOIN legal_decisions d ON d.id = v.decision_id
    UNION ALL
    SELECT 'decision', d.source, v.decision_id, w.recorded_at, v.decided_on, v.court, v.kind, v.file_numbers, 'withdrawn'
    FROM legal_decision_withdrawals w JOIN legal_decision_versions v ON v.id = w.version_id JOIN legal_decisions d ON d.id = v.decision_id
    WHERE NOT EXISTS (SELECT 1 FROM legal_decision_versions n JOIN legal_decision_withdrawals x ON x.version_id = n.id
                      WHERE n.decision_id = v.decision_id AND n.id > v.id AND x.recorded_at = w.recorded_at)
    UNION ALL
    SELECT 'position', p.source, v.position_id, v.recorded_at, v.published_on, v.title, v.kind, v.reference,
           CASE WHEN EXISTS (SELECT 1 FROM legal_position_versions o WHERE o.position_id = v.position_id AND o.id < v.id) THEN 'changed' ELSE 'new' END
    FROM legal_position_versions v JOIN legal_positions p ON p.id = v.position_id
    UNION ALL
    SELECT 'adoption', 'bafin', '', a.recorded_at, a.table_date, a.title, a.statement, a.reference,
           CASE WHEN EXISTS (SELECT 1 FROM legal_adoptions o WHERE o.reference_key = a.reference_key AND o.id < a.id) THEN 'changed' ELSE 'new' END
    FROM legal_adoptions a
"""


def _entry(row):
    kind, name = {"act": "Rechtsakt", "adoption": "Erklärung zur Übernahme"}.get(row["type"], row["detail"]), row["name"]
    if row["type"] == "act" and row["id"] in ACTS:
        name = f"{ACTS[row['id']].abbreviation}: {name}"
    elif row["type"] == "decision":
        name = " ".join(filter(None, (name, row["extra"])))
    elif row["type"] == "position":
        kind = KINDS[row["detail"]][0]
    elif row["type"] == "adoption":
        name = f"{row['extra']} {name}: {row['detail']}"
    return {"type": row["type"], "id": row["id"], "kind": kind, "name": name, "source": SOURCES[row["source"]].name, "dated": row["dated"],
            "recorded_at": row["recorded_at"], "change": {"code": row["change"], "label": CHANGES[row["change"]]}}


def changes(db, *, source="", change="", day="", page=1):
    """Gespeicherte Änderungen, neueste zuerst. ``day`` ist der deutsche Kalendertag der Speicherung."""
    if db is None:
        return {"changes": [], "total": 0, "page": page, "size": PAGE}
    where, values = ["1"], []
    for name, value in (("source", source), ("change", change)):
        if value:
            where.append(f"{name} = ?")
            values.append(value)
    if day:
        where.append("recorded_at >= ? AND recorded_at < ?")
        values += [day_start(day), day_start((date.fromisoformat(day) + timedelta(days=1)).isoformat())]
    query = f"FROM ({_CHANGES}) WHERE {' AND '.join(where)}"
    rows = db.execute(f"SELECT * {query} ORDER BY recorded_at DESC, type, id LIMIT {PAGE} OFFSET ?", (*values, (page - 1) * PAGE)).fetchall()
    total = db.execute(f"SELECT COUNT(*) {query}", values).fetchone()[0]
    return {"changes": [_entry(row) for row in rows], "total": total, "page": page, "size": PAGE}


def days(db):
    """Zahl der Änderungen je deutschem Kalendertag, neueste zuerst. SQLite kennt keine Zeitzone, daher zählt es je Stunde."""
    result = {}
    for row in () if db is None else db.execute(f"SELECT substr(recorded_at, 1, 13) AS hour, change, COUNT(*) AS count FROM ({_CHANGES}) GROUP BY hour, change"):
        entry = result.setdefault(business_day(row["hour"] + ":00:00+00:00"), dict.fromkeys(CHANGES, 0))
        entry[row["change"]] += row["count"]
    return [{"day": day} | result[day] for day in sorted(result, reverse=True)[:DAYS]]
