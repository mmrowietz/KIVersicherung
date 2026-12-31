"""Aufträge, Läufe und Antworten des KI-Agenten und die Messungen der Modelle. Transaktionen öffnet ``database/legal_store.py``.

Alle Einträge sind unveränderlich. Der Zustand eines Auftrags folgt aus den Ergebnissen seiner Läufe.
"""
import json

from . import agent, benchmark, citations, decision_repository, interpretations, model_cases, repository, reviews
from .register import act

STATES = {"waiting": "Wartet", "done": "Abgeschlossen", "partial": "Mit offenen Punkten", "failed": "Gescheitert"}
OUTCOMES = {"stored": "Als Entwurf gespeichert", "not_applicable": "Nicht anwendbar", "rejected": "Abgelehnt", "empty": "Keine neue Aussage", "known": "Schon vorhanden"}
MAX_INTERRUPTIONS = 5
SOURCES = 12
_STATE = (f"(SELECT CASE WHEN SUM(e.result <> 'interrupted') THEN (SELECT CASE z.result WHEN 'complete' THEN 'done' ELSE 'partial' END FROM legal_agent_results z "
          "JOIN legal_agent_runs y ON y.id = z.run_id WHERE y.order_id = o.id AND z.result <> 'interrupted' ORDER BY z.run_id DESC LIMIT 1) "
          f"WHEN COUNT(e.run_id) >= {MAX_INTERRUPTIONS} THEN 'failed' ELSE 'waiting' END FROM legal_agent_runs r LEFT JOIN legal_agent_results e ON e.run_id = r.id WHERE r.order_id = o.id)")


def order_review(db, review_id, catalog, *, actor, now, today):
    found = reviews.package(db, review_id, catalog, today)
    if problem := obstacle(found):
        raise ValueError(problem)
    return _order(db, "review", review_id, None, None, actor, now)


def order_interpretation(db, act_id, key, *, actor, now, today):
    if not interpretation_package(db, act_id, key, today)["sources"]:
        raise ValueError("Keine gespeicherte Entscheidung nennt diese Vorschrift. Ohne Quelle gibt es nichts zu interpretieren.")
    return _order(db, "interpretation", None, act_id, key, actor, now)


def _order(db, task, review_id, act_id, key, actor, now):
    """Ein wartender Auftrag zum selben Ziel wird nicht doppelt angelegt."""
    waiting = db.execute(f"SELECT o.id FROM legal_agent_orders o WHERE o.task = ? AND o.review_id IS ? AND o.act_id IS ? AND o.key IS ? AND {_STATE} = 'waiting'",
                         (task, review_id, act_id, key)).fetchone()
    return waiting["id"] if waiting else db.execute("INSERT INTO legal_agent_orders (task, review_id, act_id, key, actor, recorded_at) VALUES (?, ?, ?, ?, ?, ?)",
                                                    (task, review_id, act_id, key, actor, now)).lastrowid


def obstacle(package):
    """Warum ein Prüfauftrag keinen neuen Befund mehr aufnimmt, sonst leer."""
    changed = next((item["name"] for item in package["provisions"] if item["changed"]), "")
    return package["review"]["outdated"] or (f"{changed} hat inzwischen einen anderen Wortlaut. Ein neuer Prüfauftrag ist nötig." if changed else "")


def next_order(db, tasks):
    """Ältester wartender Auftrag einer der Arten ``tasks``."""
    return db.execute(f"SELECT o.* FROM legal_agent_orders o WHERE {_STATE} = 'waiting' AND o.task IN ({', '.join('?' * len(tasks))}) ORDER BY o.id LIMIT 1",
                      tuple(tasks)).fetchone() if db else None


def interpretation_package(db, act_id, key, today):
    """Wortlaut, vorhandene Aussagen und Textstellen: zuerst Leitsätze, danach die neuesten Absätze, die die Vorschrift nennen."""
    act(act_id)
    wording = repository.wording_at(db, act_id, key, today) if db else None
    if wording is None:
        raise LookupError("Vorschrift nicht gefunden.")
    rows = interpretations.headnotes(db, act_id, key, 1)["items"]
    rows += [dict(row) | {"place": row["number"] or row["section"]} for row in db.execute(
        "SELECT v.decision_id AS id, v.court, v.file_numbers, v.decided_on, p.section, p.number, p.text FROM legal_citations c JOIN legal_decision_passages p "
        "ON p.version_id = c.version_id AND p.position = c.position JOIN legal_decision_versions v ON v.id = c.version_id JOIN legal_decisions d ON d.id = v.decision_id "
        f"WHERE c.act_id = ? AND c.key = ? AND c.rule_version = ? AND c.unclear = '' AND {decision_repository.CURRENT} GROUP BY p.version_id, p.position "
        "ORDER BY v.decided_on DESC, v.id DESC, p.position LIMIT ?", (act_id, key, citations.VERSION, 2 * SOURCES))]
    sources = {(row["id"], row["text"]): {"id": row["id"], "name": f"{row['court']} {row['file_numbers']} vom {row['decided_on']}", "place": row["place"], "text": row["text"]} for row in rows}
    known = [version["statement"] for thread in interpretations.of_provision(db, act_id, key, today) for version in thread["versions"]
             if version["state"]["id"] != "superseded"]
    return {"provision": {"act": act_id, "key": key, "name": repository.provision_name(db, act_id, key), "title": wording[1], "text": wording[2]},
            "known": known, "sources": list(sources.values())[:SOURCES]}


def open_points(db, review_id, catalog, author, today):
    """Prüfpunkte, die diese Fassung des Modells noch prüfen soll, mit dem Befund, den sie ersetzt.

    Freigegebene Befunde und Entwürfe von Menschen bleiben unberührt. Was dasselbe Modell schon beantwortet hat, wird nicht wiederholt.
    """
    found, result = reviews.details(db, review_id, catalog, today), {}
    skipped = {row[0] for row in db.execute(
        "SELECT a.target FROM legal_agent_answers a JOIN legal_agent_runs r ON r.id = a.run_id JOIN legal_agent_orders o ON o.id = r.order_id "
        "WHERE o.review_id = ? AND r.model = ? AND r.ruleset = ? AND a.outcome = 'not_applicable'", (review_id, author.model, author.ruleset))}
    for point in found["review"]["subject"]["points"]:
        replaces, open_ = None, point["id"] not in skipped
        for newest in (thread["versions"][0] for thread in found["findings"] if thread["versions"][0]["point"] == point["id"]):
            state, same = newest["state"]["id"], (newest["model"], newest["ruleset"]) == (author.model, author.ruleset)
            if state == "released" or (state == "proposed" and (same or newest["author_kind"] == "person")) or (state == "rejected" and same):
                open_ = False
            elif state in ("proposed", "recheck"):
                replaces = newest["id"]
        if open_:
            result[point["id"]] = replaces
    return result


def start(db, order_id, model, now):
    return db.execute("INSERT INTO legal_agent_runs (order_id, model, ruleset, started_at) VALUES (?, ?, ?, ?)", (order_id, model, agent.RULESET, now)).lastrowid


def finish(db, run_id, result, detail, now):
    db.execute("INSERT INTO legal_agent_results (run_id, result, detail, recorded_at) VALUES (?, ?, ?, ?)", (run_id, result, detail[:1000], now))


def answer(db, run_id, target, attempt, outcome, *, detail="", content=None, usage=(0, 0, 0), finding=None, interpretation=None, now):
    db.execute("INSERT INTO legal_agent_answers (run_id, target, attempt, outcome, detail, content, prompt_tokens, completion_tokens, milliseconds, finding_version_id, "
               "interpretation_version_id, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (run_id, target, attempt, outcome, detail[:1000], json.dumps(agent.logged(content), ensure_ascii=False), *usage, finding, interpretation, now))


def record_check(db, model, passed, figures, now, kind):
    return db.execute("INSERT INTO legal_model_checks (model, ruleset, cases, rules, passed, figures, recorded_at, kind) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                      (model, agent.RULESET, model_cases.VERSION, model_cases.RULES, int(passed), json.dumps(figures, ensure_ascii=False), now, kind)).lastrowid


def released(db, model):
    """Ob die neueste Messung dieser Modellfassung mit den heutigen Regeln und Prüffällen bestanden ist. Referenzen werden nie freigegeben."""
    row = db.execute("SELECT passed FROM legal_model_checks WHERE kind = 'candidate' AND model = ? AND ruleset = ? AND cases = ? AND rules = ? ORDER BY id DESC LIMIT 1",
                     (model, agent.RULESET, model_cases.VERSION, model_cases.RULES)).fetchone() if db else None
    return bool(row and row["passed"])


def _runs(db, order_id, points):
    result = []
    for row in db.execute("SELECT r.*, e.result, e.detail, e.recorded_at FROM legal_agent_runs r LEFT JOIN legal_agent_results e ON e.run_id = r.id WHERE r.order_id = ? "
                          "ORDER BY r.id DESC", (order_id,)).fetchall():
        answers = [dict(item) for item in db.execute("SELECT target, attempt, outcome, detail, content, prompt_tokens, completion_tokens, milliseconds, finding_version_id, "
                                                     "interpretation_version_id FROM legal_agent_answers WHERE run_id = ? ORDER BY id", (row["id"],))]
        for item in answers:
            content = json.loads(item.pop("content"))
            item |= {"target_text": points.get(item["target"], ""), "outcome_label": OUTCOMES[item["outcome"]],
                     "reasoning": content.get("reasoning", "") if isinstance(content, dict) else ""}
        result.append({name: row[name] for name in ("id", "model", "ruleset", "started_at", "result", "detail", "recorded_at")} | {"answers": answers})
    return result


def orders(db, *, review_id=None, provision=None, limit=20):
    """Aufträge mit Zustand und Läufen, neueste zuerst."""
    if db is None:
        return []
    condition, values = ("o.review_id = ?", (review_id,)) if review_id else ("o.act_id = ? AND o.key = ?", provision) if provision else ("1", ())
    result = []
    for row in db.execute(f"SELECT o.*, {_STATE} AS state, s.title, s.points FROM legal_agent_orders o LEFT JOIN legal_reviews v ON v.id = o.review_id "
                          f"LEFT JOIN legal_review_subjects s ON s.id = v.subject_id WHERE {condition} ORDER BY o.id DESC LIMIT ?", (*values, limit)).fetchall():
        points = {code: f"{label}: {text}" for code, label, text in json.loads(row["points"] or "[]")}
        result.append({name: row[name] for name in ("id", "task", "review_id", "act_id", "key", "actor", "recorded_at")} | {
            "title": row["title"] or repository.provision_name(db, row["act_id"], row["key"]), "state": {"id": row["state"], "label": STATES[row["state"]]},
            "runs": _runs(db, row["id"], points)})
    return result


def checks(db, limit=10):
    return [{name: row[name] for name in ("id", "model", "kind", "ruleset", "cases", "rules", "recorded_at")} | {"passed": bool(row["passed"]), "figures": json.loads(row["figures"])}
            for row in db.execute("SELECT * FROM legal_model_checks ORDER BY id DESC LIMIT ?", (limit,))] if db else []


def compared_checks(db):
    """Rangliste der Messungen mit den heutigen Regeln und Prüffällen."""
    names, entries = {name for name, *_ in model_cases.questions()}, []
    for row in db.execute("SELECT * FROM legal_model_checks WHERE ruleset = ? AND cases = ? ORDER BY id DESC", (agent.RULESET, model_cases.VERSION)) if db else ():
        found = json.loads(row["figures"])
        if "correct" not in found:
            continue
        wrong = {item["id"] for item in found["wrong"]}
        entries.append({name: row[name] for name in ("model", "kind", "recorded_at")} | {name: found.get(name) for name in ("cases", "correct", "careful", "first", "milliseconds", "cost_usd")}
                       | {"passed": bool(row["passed"]), "answers": {name: name not in wrong for name in names}})
    return benchmark.ranking(entries)


def order_states(db):
    return {row["id"]: row["state"] for row in db.execute(f"SELECT o.id, {_STATE} AS state FROM legal_agent_orders o")}
