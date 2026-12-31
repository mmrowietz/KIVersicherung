"""Läufe, erzeugte Testfälle, Antworten, Urteile und übernommene Läufe in ``cases.db``. Alles wird nur ergänzt."""
import json

from ..modules.ai import cross_test
from ..modules.billing.payments import text_input
from .own_files import OwnDatabase, immutable
from .paths import cross_test_path

TABLES = ("test_runs", "test_models", "test_cases", "test_answers", "test_run_results", "test_selections", "test_verdicts", "test_adoptions")
OUTCOMES = {"complete": "Abgeschlossen", "interrupted": "Unterbrochen"}
_V1 = """
CREATE TABLE test_runs (
    id INTEGER PRIMARY KEY, area TEXT NOT NULL, ruleset TEXT NOT NULL, planned INTEGER NOT NULL CHECK (planned > 0),
    max_cost_usd REAL NOT NULL CHECK (max_cost_usd >= 0), actor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE TABLE test_models (
    run_id INTEGER NOT NULL REFERENCES test_runs(id), position INTEGER NOT NULL, path TEXT NOT NULL, model TEXT NOT NULL, family TEXT NOT NULL,
    share INTEGER NOT NULL, PRIMARY KEY (run_id, path, model)
);
CREATE TABLE test_cases (
    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES test_runs(id), path TEXT NOT NULL, model TEXT NOT NULL, content TEXT NOT NULL,
    expected TEXT NOT NULL, careful INTEGER NOT NULL CHECK (careful IN (0, 1)), recorded_at TEXT NOT NULL
);
CREATE INDEX test_cases_run ON test_cases(run_id, id);
CREATE TABLE test_answers (
    case_id INTEGER NOT NULL REFERENCES test_cases(id), path TEXT NOT NULL, model TEXT NOT NULL, result TEXT, cost_usd REAL,
    milliseconds INTEGER NOT NULL DEFAULT 0, recorded_at TEXT NOT NULL, PRIMARY KEY (case_id, path, model)
);
CREATE TABLE test_run_results (
    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES test_runs(id), outcome TEXT NOT NULL CHECK (outcome IN ('complete', 'interrupted')),
    detail TEXT NOT NULL DEFAULT '', recorded_at TEXT NOT NULL
);
CREATE TABLE test_selections (case_id INTEGER PRIMARY KEY REFERENCES test_cases(id), kind TEXT NOT NULL CHECK (kind IN ('deviation', 'sample')));
CREATE TABLE test_verdicts (
    id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES test_selections(case_id), verdict TEXT NOT NULL,
    reason TEXT NOT NULL CHECK (trim(reason) <> ''), actor TEXT NOT NULL, recorded_at TEXT NOT NULL, UNIQUE (case_id, actor)
);
""" + immutable(TABLES[:-1], "Testläufe und Urteile werden nur ergänzt.")

_V2 = """
CREATE TABLE test_adoptions (
    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES test_runs(id), outcome TEXT NOT NULL CHECK (outcome IN ('adopted', 'withdrawn')),
    reason TEXT NOT NULL CHECK (trim(reason) <> ''), actor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX test_adoptions_run ON test_adoptions(run_id, id);
""" + immutable(("test_adoptions",), "Übernahmen werden nur ergänzt.")

_DATABASE = OwnDatabase(cross_test_path, (_V1, _V2), "Die Datenbank der Testfälle")
writing, reading = _DATABASE.writing, _DATABASE.reading


def create_run(area, models, max_cost, actor, now, planned):
    """``models``: (Weg, Modell, Familie, Anteil) in fester Reihenfolge."""
    with writing() as db:
        run = db.execute("INSERT INTO test_runs (area, ruleset, planned, max_cost_usd, actor, recorded_at) VALUES (?, ?, ?, ?, ?, ?)",
                         (area, cross_test.RULESET, planned, max_cost, actor, now)).lastrowid
        db.executemany("INSERT INTO test_models VALUES (?, ?, ?, ?, ?, ?)", [(run, position, *model) for position, model in enumerate(models)])
        return run


def run_details(run_id):
    """Lauf mit Modellen, Fällen und deren Antworten."""
    with reading() as db:
        row = db.execute("SELECT * FROM test_runs WHERE id = ?", (run_id,)).fetchone() if db else None
        if row is None:
            raise LookupError("Lauf nicht gefunden.")
        models = [dict(item) for item in db.execute("SELECT * FROM test_models WHERE run_id = ? ORDER BY position", (run_id,))]
        cases = [dict(item) | {"content": json.loads(item["content"]), "answers": []} for item in db.execute("SELECT * FROM test_cases WHERE run_id = ? ORDER BY id", (run_id,))]
        by_id = {case["id"]: case for case in cases}
        for answer in db.execute("SELECT a.* FROM test_answers a JOIN test_cases c ON c.id = a.case_id WHERE c.run_id = ?", (run_id,)):
            by_id[answer["case_id"]]["answers"].append(dict(answer))
        return dict(row) | {"models": models, "cases": cases}


def add_cases(run_id, path, model, cases, now):
    with writing() as db:
        db.executemany("INSERT INTO test_cases (run_id, path, model, content, expected, careful, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                       [(run_id, path, model, json.dumps(case, ensure_ascii=False), case["expected"], case["careful"], now) for case in cases])


def add_answer(case_id, path, model, result, cost, milliseconds, now):
    with writing() as db:
        db.execute("INSERT INTO test_answers VALUES (?, ?, ?, ?, ?, ?, ?)", (case_id, path, model, result, cost, milliseconds, now))


def finish(run_id, outcome, detail, now, selection=None):
    with writing() as db:
        db.execute("INSERT INTO test_run_results (run_id, outcome, detail, recorded_at) VALUES (?, ?, ?, ?)", (run_id, outcome, detail[:500], now))
        db.executemany("INSERT INTO test_selections VALUES (?, ?)", list((selection or {}).items()))


def add_verdict(case_id, verdict, reason, actor, now, allowed):
    """Speichert das Urteil einer Person. ``allowed`` liefert je Aufgabe die möglichen Antworten."""
    reason = text_input(reason, "Eine Begründung", required=True)
    with writing() as db:
        case = db.execute("SELECT r.area FROM test_selections s JOIN test_cases c ON c.id = s.case_id JOIN test_runs r ON r.id = c.run_id WHERE s.case_id = ?", (case_id,)).fetchone()
        if case is None:
            raise LookupError("Dieser Fall steht nicht zur Prüfung.")
        if verdict != cross_test.FAULTY and verdict not in allowed(case["area"]):
            raise ValueError("Bitte eine der möglichen Antworten oder „Fall fehlerhaft“ wählen.")
        found = [row["verdict"] for row in db.execute("SELECT verdict FROM test_verdicts WHERE case_id = ?", (case_id,))]
        if cross_test.decision(found) is not None:
            raise ValueError("Über diesen Fall ist schon entschieden.")
        if db.execute("SELECT 1 FROM test_verdicts WHERE case_id = ? AND actor = ?", (case_id, actor)).fetchone():
            raise ValueError("Sie haben diesen Fall schon beurteilt. Eine andere Person muss ihn ansehen.")
        db.execute("INSERT INTO test_verdicts (case_id, verdict, reason, actor, recorded_at) VALUES (?, ?, ?, ?, ?)", (case_id, verdict, reason, actor, now))


def _verdicts(db):
    result = {}
    for row in db.execute("SELECT * FROM test_verdicts ORDER BY id"):
        result.setdefault(row["case_id"], []).append(dict(row))
    return result


def overview(limit=10):
    """Neueste Läufe mit Stand und Kennzahlen je Modell."""
    with reading() as db:
        if db is None:
            return []
        runs, verdicts = [dict(row) for row in db.execute("SELECT * FROM test_runs ORDER BY id DESC LIMIT ?", (limit,))], _verdicts(db)
    for run in runs:
        details = run_details(run["id"])
        with reading() as db:
            last = db.execute("SELECT outcome, detail FROM test_run_results WHERE run_id = ? ORDER BY id DESC LIMIT 1", (run["id"],)).fetchone()
            chosen = {row["case_id"] for row in db.execute("SELECT s.case_id FROM test_selections s JOIN test_cases c ON c.id = s.case_id WHERE c.run_id = ?", (run["id"],))}
        decided = {case: cross_test.decision([item["verdict"] for item in verdicts.get(case, [])]) for case in chosen}
        rows = {}
        for case in details["cases"]:
            for answer in case["answers"]:
                rows.setdefault((answer["path"], answer["model"]), []).append({"expected": case["expected"], "result": answer["result"], "careful": case["careful"],
                                                                             "verdict": decided.get(case["id"]), "cost": answer["cost_usd"], "milliseconds": answer["milliseconds"]})
        run |= {"state": last["outcome"] if last else "running", "detail": last["detail"] if last else "", "cases": len(details["cases"]),
                "to_review": len(chosen), "open": sum(value is None for value in decided.values()),
                "models": [{"path": item["path"], "model": item["model"], "family": item["family"],
                            "figures": cross_test.figures(rows.get((item["path"], item["model"]), []))} for item in details["models"]]}
    return runs


def review_cases(actor, limit=20):
    """Offene Fälle zur Prüfung, Abweichungen zuerst. Urteile anderer Personen bleiben verborgen, eigene Fälle entfallen."""
    with reading() as db:
        if db is None:
            return {"cases": [], "open": 0}
        verdicts = _verdicts(db)
        rows = [dict(row) for row in db.execute("SELECT c.*, s.kind, r.area FROM test_selections s JOIN test_cases c ON c.id = s.case_id JOIN test_runs r ON r.id = c.run_id "
                                               "ORDER BY s.kind, c.id")]
        open_rows = [row for row in rows if cross_test.decision([item["verdict"] for item in verdicts.get(row["id"], [])]) is None]
        mine = [row for row in open_rows if all(item["actor"] != actor for item in verdicts.get(row["id"], []))]
        for row in mine[:limit]:
            row["content"] = json.loads(row["content"])
            row["answers"] = [dict(item) for item in db.execute("SELECT model, result FROM test_answers WHERE case_id = ? ORDER BY model", (row["id"],))]
            row["judged"] = len(verdicts.get(row["id"], []))
        return {"cases": mine[:limit], "open": len(open_rows), "waiting_for_others": len(open_rows) - len(mine)}


_ADOPTED = "(SELECT a.outcome FROM test_adoptions a WHERE a.run_id = r.id ORDER BY a.id DESC LIMIT 1) = 'adopted'"


def adopted_runs(area):
    """Kennungen der Läufe, deren Fälle zum Fallbestand der Aufgabe gehören, und die Zahl aller Entscheidungen darüber."""
    with reading() as db:
        if db is None:
            return [], 0
        return ([row["id"] for row in db.execute(f"SELECT r.id FROM test_runs r WHERE r.area = ? AND {_ADOPTED} ORDER BY r.id", (area,))],
                db.execute("SELECT COUNT(*) FROM test_adoptions a JOIN test_runs r ON r.id = a.run_id WHERE r.area = ?", (area,)).fetchone()[0])


def _usable(db, run_id):
    """Fälle eines Laufs ohne die verworfenen. Das Urteil der Prüfung gilt vor dem Wahrheitswert des Erzeugers."""
    verdicts, result = _verdicts(db), []
    for row in db.execute("SELECT c.*, m.family, r.area FROM test_cases c JOIN test_runs r ON r.id = c.run_id JOIN test_models m ON m.run_id = c.run_id AND m.path = c.path AND m.model = c.model "
                          "WHERE c.run_id = ? ORDER BY c.id", (run_id,)):
        decided = cross_test.decision([item["verdict"] for item in verdicts.get(row["id"], [])])
        if decided != cross_test.FAULTY:
            expected = row["expected"] if decided is None else decided
            result.append({"id": row["id"], "run_id": run_id, "family": row["family"], "content": json.loads(row["content"]), "expected": expected, "unchecked": decided is None,
                           "careful": bool(row["careful"]) or expected == ""})  # Ohne tragende Quelle wäre jede Aussage erfunden.
    return result


def adopted_cases(area):
    """Alle Fälle übernommener Läufe."""
    with reading() as db:
        return [case for (run,) in db.execute(f"SELECT r.id FROM test_runs r WHERE r.area = ? AND {_ADOPTED} ORDER BY r.id", (area,)).fetchall() for case in _usable(db, run)] if db else []


def _adoption(db, run_id):
    row = db.execute("SELECT outcome FROM test_adoptions WHERE run_id = ? ORDER BY id DESC LIMIT 1", (run_id,)).fetchone()
    return bool(row) and row["outcome"] == "adopted"


def _undecided(db, run_id):
    """Ausgewählte Fälle eines Laufs, über die noch nicht entschieden ist."""
    verdicts = _verdicts(db)
    return sum(cross_test.decision([item["verdict"] for item in verdicts.get(row["case_id"], [])]) is None for row in db.execute(
        "SELECT s.case_id FROM test_selections s JOIN test_cases c ON c.id = s.case_id WHERE c.run_id = ?", (run_id,)).fetchall())


def completed_runs():
    """Abgeschlossene Läufe mit offenen Urteilen, verwendbaren Fällen und Übernahme, neueste zuerst."""
    with reading() as db:
        result = []
        for row in db.execute("SELECT r.* FROM test_runs r WHERE EXISTS (SELECT 1 FROM test_run_results x WHERE x.run_id = r.id AND x.outcome = 'complete') ORDER BY r.id DESC").fetchall() if db else ():
            cases = _usable(db, row["id"])
            result.append({"id": row["id"], "area": row["area"], "recorded_at": row["recorded_at"], "open": _undecided(db, row["id"]), "adopted": _adoption(db, row["id"]),
                           "cases": len(cases), "unchecked": sum(case["unchecked"] for case in cases)})
        return result


def adoption_history(limit=50):
    with reading() as db:
        return [dict(row) for row in db.execute("SELECT * FROM test_adoptions ORDER BY id DESC LIMIT ?", (limit,))] if db else []


def decide_adoption(run_id, adopt, reason, actor, now):
    """Nimmt die Fälle eines Laufs in den Fallbestand auf oder zieht sie zurück."""
    if not isinstance(adopt, bool):
        raise ValueError("Bitte Übernehmen oder Zurückziehen wählen.")
    reason = text_input(reason, "Eine Begründung", required=True)
    with writing() as db:
        if db.execute("SELECT 1 FROM test_run_results WHERE run_id = ? AND outcome = 'complete'", (run_id,)).fetchone() is None:
            raise LookupError("Kein abgeschlossener Lauf mit dieser Kennung.")
        if _adoption(db, run_id) == adopt:
            raise ValueError("Der Lauf ist schon übernommen." if adopt else "Der Lauf ist nicht übernommen.")
        if adopt and (number := _undecided(db, run_id)):
            raise ValueError(f"Erst müssen alle ausgewählten Fälle beurteilt sein. Offen: {number}.")
        if adopt and not _usable(db, run_id):
            raise ValueError("Der Lauf hat keine verwendbaren Fälle.")
        db.execute("INSERT INTO test_adoptions (run_id, outcome, reason, actor, recorded_at) VALUES (?, ?, ?, ?, ?)", (run_id, "adopted" if adopt else "withdrawn", reason, actor, now))
