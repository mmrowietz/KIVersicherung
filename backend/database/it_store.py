"""IT-Betrieb: Sicherungen mit Proben, Stände des Systemverzeichnisses, Dienstleister und Notfallplan, siehe docs/betrieb/it-betrieb.md."""
import hashlib
import json
from contextlib import closing

from . import ai_store, backups, clock
from .store import encode, open_store
from ..auth import service as auth
from ..modules.governance import journal as governance
from ..modules.it_operations import plan, rules, systems
from ..modules.oversight import journal as oversight
from ..modules.oversight.register import IT_OPERATIONS

RULE, PLAN = "regel", "emergency"
MAX_TITLE, MAX_TEXT = 160, 2000
_OWN_CODE = "eigen-"


def _released(db, actor):
    """Den Lauf kann die Geschäftsleitung anhalten. Von Hand darf eine Person trotzdem sichern."""
    return actor != RULE or oversight.may_run(db, IT_OPERATIONS, rules.VERSION)


def _backup(row, test=None, removed=False):
    return None if row is None else {**{key: row[key] for key in ("id", "folder", "bytes", "place", "recorded_by", "recorded_at", "effective_at")}, "entries": json.loads(row["entries"]),
                                     "test": test, "removed": removed}


def saved(db, limit=None):
    """Sicherungen mit ihrer letzten Probe, neueste zuerst."""
    tests = {row["backup_id"]: {"outcome": row["outcome"], "problems": json.loads(row["problems"]), "recorded_at": row["recorded_at"], "effective_at": row["effective_at"]}
             for row in db.execute("SELECT * FROM backup_tests ORDER BY id").fetchall()}
    removed = {row[0] for row in db.execute("SELECT backup_id FROM backup_removals")}
    return [_backup(row, tests.get(row["id"]), row["id"] in removed) for row in db.execute("SELECT * FROM backups ORDER BY id DESC LIMIT ?", (-1 if limit is None else limit,)).fetchall()]


def back_up(actor, path=None):
    """Sichert alle Bestände. Die Kopien entstehen vor dem Eintrag, daher enthält eine Sicherung ihren eigenen Eintrag nicht."""
    with closing(open_store(path)) as db:
        if not _released(db, actor):
            return None
    name, entries = backups.create(path)
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        size = sum(entry["bytes"] for entry in entries)
        summary = [{"name": entry["name"], "bytes": entry["bytes"], "rows": sum(entry["tables"].values()) if "tables" in entry else len(entry["files"])} for entry in entries]
        number = governance.insert(db, "backups", {"folder": name, "entries": encode(summary), "bytes": size, "place": backups.place()["code"], "ruleset": rules.VERSION}, actor, clock.utc_now())
        return _backup(db.execute("SELECT * FROM backups WHERE id = ?", (number,)).fetchone())


def rehearse(actor, path=None):
    """Stellt die neueste Sicherung zur Probe wieder her und speichert das Ergebnis."""
    with closing(open_store(path)) as db:
        latest = next((item for item in saved(db) if not item["removed"]), None)
    if latest is None:
        raise ValueError("Es gibt noch keine Sicherung.")
    problems = backups.rehearse(latest["folder"])
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        governance.insert(db, "backup_tests", {"backup_id": latest["id"], "outcome": "failed" if problems else "passed", "problems": encode(problems[:20]), "ruleset": rules.VERSION}, actor, clock.utc_now())
    return {"folder": latest["folder"], "problems": problems}


def _expire(today, path):
    """Löscht abgelaufene Sicherungen. Die neueste bleibt immer, auch wenn der Lauf lange stand."""
    with closing(open_store(path)) as db:
        due = [item for item in saved(db)[1:] if not item["removed"] and item["effective_at"] < rules.days_before(today, rules.KEEP_DAYS)]
    for item in due:
        backups.remove(item["folder"])
        with closing(open_store(path)) as db, db:
            governance.insert(db, "backup_removals", {"backup_id": item["id"]}, RULE, clock.utc_now())
    return len(due)


def run_backups(path=None):
    """Der tägliche Lauf: sichern, wöchentlich proben, Abgelaufenes löschen. Liefert geprüft, erledigt und gescheitert."""
    today, done, failed = clock.today(), 0, 0
    try:
        if back_up(RULE, path) is None:
            return 0, 0, 0
        done += 1
        with closing(open_store(path)) as db:
            last = db.execute("SELECT MAX(effective_at) FROM backup_tests").fetchone()[0]
        if rules.test_due(today, last):
            done, failed = (done, 1) if rehearse(RULE, path)["problems"] else (done + 1, 0)
        done += _expire(today, path)
    except (backups.BackupError, OSError) as error:  # Die übrigen Läufe des Tages dürfen daran nicht scheitern
        print(f"Sicherung fehlgeschlagen: {type(error).__name__}: {error}")
        failed += 1
    return 1, done, failed


def _last_register(db):
    return db.execute("SELECT * FROM system_registers ORDER BY id DESC LIMIT 1").fetchone()


def record_systems(path=None):
    """Speichert das Systemverzeichnis, wenn es sich geändert hat."""
    content = encode(systems.collect(ai_store.enabled))
    digest = hashlib.sha256(content.encode()).hexdigest()
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        last = _last_register(db)
        if not _released(db, RULE) or last and last["sha256"] == digest:
            return 1, 0, 0
        governance.insert(db, "system_registers", {"sha256": digest, "content": content}, RULE, clock.utc_now())
    return 1, 1, 0


def providers(db, today):
    """Letzter Stand je Dienstleister. Jede Änderung ist ein neuer Eintrag."""
    result = {}
    for row in db.execute("SELECT * FROM service_providers ORDER BY id").fetchall():
        item = {key: row[key] for key in row.keys() if key not in ("ruleset", "valid_from", "valid_to", "effective_at")}
        item["important"] = bool(item["important"])
        result[row["code"]] = {**item, "kind_label": rules.KINDS[row["kind"]][0], "ended": bool(row["ends_on"] and row["ends_on"] <= today), "notice_needed": rules.notice_needed(row)}
    return result


def _text(value, label, limit=MAX_TEXT, required=False):
    if value is not None and not isinstance(value, str):
        raise ValueError(f"{label} muss ein Text sein.")
    value = (value or "").strip()
    if required and not value:
        raise ValueError(f"{label} wird benötigt.")
    if len(value) > limit:
        raise ValueError(f"{label} darf höchstens {limit} Zeichen enthalten.")
    return value or None


def _resolution(db, number):
    found = governance.find(db, number) if type(number) is int else None
    if found is None or found["kind"] != rules.OUTSOURCING or found["state"] != "adopted":
        raise ValueError("Für eine wichtige Ausgliederung wird ein angenommener Beschluss der Art „Aufgaben ausgliedern“ benötigt.")
    return number


def _code(db, data, known):
    """Kennung und fester Titel eines Dienstleisters aus dem Code, eines schon eingetragenen oder eines neuen."""
    code = data.get("code")
    if code is None:
        count = db.execute("SELECT COUNT(DISTINCT code) FROM service_providers WHERE code LIKE ?", (_OWN_CODE + "%",)).fetchone()[0]
        return f"{_OWN_CODE}{count + 1}", _text(data.get("title"), "Der Name", MAX_TITLE, True), _text(data.get("service"), "Die Leistung", MAX_TITLE, True)
    source = next((item for item in known if item["code"] == code), None) if isinstance(code, str) else None
    source = source or (providers(db, clock.today()).get(code) if isinstance(code, str) else None)
    if source is None:
        raise ValueError("Diesen Dienstleister gibt es nicht.")
    return code, source["title"], source["service"]


def record_provider(data, actor, path=None):
    """Stuft einen Dienstleister ein oder ändert den Eintrag. Wer ihn überwacht, trägt die Verantwortung nach § 32 VAG und Art. 28 DORA mit."""
    allowed = {"code", "title", "service", "kind", "important", "person", "contract", "exit_plan", "reason", "resolution_id", "notified_on", "ends_on"}
    if set(data) - allowed:
        raise ValueError("Die Angaben enthalten unbekannte Felder.")
    kind, important = data.get("kind"), data.get("important")
    if kind not in tuple(rules.KINDS):
        raise ValueError("Bitte die Art der Leistung wählen.")
    if not isinstance(important, bool) or important and kind == rules.NEITHER:
        raise ValueError("Wichtig kann nur eine Ausgliederung oder IKT-Dienstleistung sein.")
    values = {"kind": kind, "important": int(important), "person": _text(data.get("person"), "Die beauftragte Person", MAX_TITLE, kind != rules.NEITHER),
              "contract": _text(data.get("contract"), "Der Vertrag", MAX_TITLE), "exit_plan": _text(data.get("exit_plan"), "Der Plan für den Ausstieg", required=important),
              "reason": _text(data.get("reason"), "Die Begründung", required=kind == rules.NEITHER),
              "notified_on": clock.effective_date(data["notified_on"]) if data.get("notified_on") else None, "ends_on": clock.effective_date(data["ends_on"]) if data.get("ends_on") else None}
    if values["person"] and values["person"] not in auth.staff_names():
        raise ValueError("Die beauftragte Person braucht ein aktives Konto mit Zugang zur internen Steuerung.")
    if values["notified_on"] and values["notified_on"] > clock.today():
        raise ValueError("Der Tag der Anzeige darf nicht in der Zukunft liegen.")
    known = systems.collect(ai_store.enabled)["providers"]
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        code, title, service = _code(db, data, known)
        values["resolution_id"] = _resolution(db, data.get("resolution_id")) if important and kind == rules.OUTSOURCING else None
        governance.insert(db, "service_providers", {"code": code, "title": title, "service": service, **values, "ruleset": rules.VERSION}, actor, clock.utc_now())
        return providers(db, clock.today())[code]


def emergency_plan(db, today):
    """Geltender Notfallplan, offene Vorlage und der Tag, bis zu dem er neu zu beschließen ist."""
    items = [item for item in governance.resolutions(db) if item["kind"] == PLAN]
    adopted = next((item for item in items if item["state"] == "adopted"), None)
    due = rules.plan_due(clock.business_day(adopted["decided_at"])) if adopted else None
    return {"adopted": adopted and {key: adopted[key] for key in ("id", "title", "content", "decided_at")}, "waiting": any(item["state"] == "open" for item in items), "due_on": due,
            "due": not adopted or due <= rules.days_before(today, -rules.PLAN_NOTICE_DAYS)}


def _last_run(db):
    return db.execute("SELECT failed, finished_at, effective_at FROM job_runs WHERE job = ? ORDER BY id DESC LIMIT 1", (IT_OPERATIONS,)).fetchone()


def problems(db, today):
    """Was eine Person klären muss: Kennung, Titel, Grund, Frist, Vorschrift."""
    items = [item for item in saved(db) if not item["removed"]]
    run = _last_run(db)
    if run and run["finished_at"] and run["failed"] and not (items and items[0]["test"] and items[0]["test"]["outcome"] == "failed"):
        yield "backup-failed", "Tägliche Sicherung", "Der letzte Lauf ist gescheitert. Der Grund steht in der Ausgabe des Servers.", today, "Art. 12 DORA: regelmäßig sichern"
    elif items and items[0]["effective_at"] < rules.days_before(today, 1):
        yield "backup-late", "Tägliche Sicherung", f"Die letzte Sicherung ist vom {items[0]['effective_at']}.", today, "Art. 12 DORA: regelmäßig sichern"
    tested = next((item for item in items if item["test"]), None)
    if tested and tested["test"]["outcome"] == "failed":
        yield "backup-test", "Probe der Sicherung", f"Die Sicherung {tested['folder']} ließ sich nicht fehlerfrei wiederherstellen.", today, "Art. 12 DORA: Wiederherstellung testen"
    state = emergency_plan(db, today)
    if run and state["due"] and not state["waiting"]:
        yield ("plan", "Notfallplan", f"Der Plan ist bis zum {state['due_on']} neu zu beschließen." if state["adopted"] else "Es gibt noch keinen beschlossenen Notfallplan.", state["due_on"],
               "Art. 5, 11 DORA: regelmäßig überprüfen")
    entries, people = providers(db, today), None
    for item in entries.values():
        if item["ended"]:
            continue
        if item["notice_needed"]:
            yield f"notice-{item['code']}", item["title"], "Die Nutzung für eine wichtige Aufgabe ist der Aufsicht noch nicht angezeigt.", clock.business_day(item["recorded_at"]), "§ 47 Nr. 8 VAG; Art. 28 Abs. 3 DORA"
        if item["person"]:
            people = auth.staff_names() if people is None else people
            if item["person"] not in people:
                yield f"person-{item['code']}", item["title"], f"{item['person']} hat keinen Zugang mehr. Eine andere Person ist zu beauftragen.", None, "§ 32 VAG"
    last = _last_register(db)
    for item in json.loads(last["content"])["providers"] if last else ():
        if item["used"] and item["code"] not in entries:
            yield f"provider-{item['code']}", item["title"], "Der Dienstleister ist im Einsatz und noch nicht eingestuft.", None, "Art. 28 DORA"


def overview(path=None):
    """Alles für die Seite. Das Verzeichnis ist der heutige Stand, auch wenn der tägliche Lauf noch aussteht."""
    current, place = systems.collect(ai_store.enabled), backups.place()
    with closing(open_store(path)) as db:
        today, items, entries = clock.today(), saved(db, 60), providers(db, clock.today())
        available = [item for item in items if not item["removed"]]
        changes = [{"id": row["id"], "recorded_at": row["recorded_at"]} for row in db.execute("SELECT id, recorded_at FROM system_registers ORDER BY id DESC LIMIT 20")]
        state, running = emergency_plan(db, today), oversight.may_run(db, IT_OPERATIONS, rules.VERSION)
        outsourcing = [{"id": item["id"], "title": item["title"]} for item in governance.resolutions(db) if item["kind"] == rules.OUTSOURCING and item["state"] == "adopted"]
        found = [{"title": title, "reason": reason} for _, title, reason, *_ in problems(db, today)]
    return {"ruleset": rules.VERSION, "keep_days": rules.KEEP_DAYS, "test_days": rules.TEST_DAYS, "place": place, "running": running, "backups": available, "problems": found, "systems": current, "changes": changes,
            "plan": {**state, "draft": plan.draft(current, place, available[0] if available else None), "missing": plan.MISSING},
            "providers": list(entries.values()), "unrated": [item for item in current["providers"] if item["code"] not in entries],
            "kinds": [{"code": code, "label": label, "basis": basis} for code, (label, basis) in rules.KINDS.items()], "people": auth.staff_names(), "resolutions": outsourcing}
