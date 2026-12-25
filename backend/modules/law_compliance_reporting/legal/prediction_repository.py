"""Fallsammlungen und Läufe der Urteilsvorhersage. Transaktionen öffnet ``database/legal_store.py``.

Einträge sind unveränderlich, nur Begründungen verschwinden mit einem zurückgezogenen Urteil. Ein Fall verweist auf die Fassungen von Urteil und Vorschriften, der Text wird nicht kopiert.
"""
import hashlib
import json
from collections import Counter

from . import benchmark, citations, prediction, repository
from .decision_repository import CURRENT

REASONS = {"kind": "Kein erstinstanzliches Endurteil eines Landgerichts mit Tatbestand und Entscheidungsgründen", "outcome": "Ausgang nach dem Tenor nicht eindeutig",
           "assessment": "Tatbestand enthält eine Würdigung des Gerichts", "hint": "Tatbestand erwähnt einen Hinweis des Gerichts", "length": "Sachverhalt zu kurz oder zu lang",
           "law": "Keine geeignete Vorschrift genannt"}


def _text(db, version_id, section):
    return "\n".join(row[0] for row in db.execute("SELECT text FROM legal_decision_passages WHERE version_id = ? AND section = ? ORDER BY position", (version_id, section)))


def _current_provisions(db, today):
    """Für die Anfrage geeignete Vorschriften in der heute geltenden Fassung mit Kennung des Wortlauts und Länge."""
    result = {}
    for (act_id,) in db.execute("SELECT id FROM legal_acts").fetchall():
        if version := repository.version_at(db, act_id, today):
            result |= {(act_id, row["key"]): (row["id"], row["size"]) for row in db.execute(
                "SELECT p.id, p.key, LENGTH(p.text) AS size FROM legal_act_version_provisions m JOIN legal_provision_versions p ON p.id = m.provision_id WHERE m.version_id = ?", (version["id"],))
                       if row["size"] <= prediction.MAX_PROVISION and (act_id, row["key"]) not in prediction.REVEALING}
    return result


def _candidates(db, provisions):
    """Geeignete Urteile, neueste zuerst, und die Zahl der übrigen je Grund."""
    skipped, found = Counter(), []
    rows = db.execute("SELECT v.id, v.decision_id, v.court, v.kind, v.decided_on, v.file_numbers, (SELECT COUNT(DISTINCT p.section) FROM legal_decision_passages p "
                      "WHERE p.version_id = v.id AND p.section IN ('Tenor', 'Tatbestand', 'Entscheidungsgründe')) AS sections FROM legal_decision_versions v "
                      f"WHERE v.language = 'de' AND {CURRENT} ORDER BY v.decided_on DESC, v.decision_id").fetchall()
    for row in rows:
        if not row["court"].startswith("LG ") or row["kind"] != "Urteil" or row["sections"] < 3:
            skipped["kind"] += 1
            continue
        if (expected := prediction.outcome(_text(db, row["id"], "Tenor"))) is None:
            skipped["outcome"] += 1
            continue
        text, reason = prediction.facts(_text(db, row["id"], "Tatbestand"), row["file_numbers"])
        if reason:
            skipped[reason] += 1
            continue
        cited = Counter({(item["act_id"], item["key"]): item["number"] for item in db.execute(
            "SELECT c.act_id, c.key, COUNT(*) AS number FROM legal_citations c JOIN legal_decision_passages p ON p.version_id = c.version_id AND p.position = c.position "
            "WHERE c.version_id = ? AND c.rule_version = ? AND c.unclear = '' AND p.section = 'Entscheidungsgründe' GROUP BY c.act_id, c.key ORDER BY c.act_id, c.key", (row["id"], citations.VERSION))
            if (item["act_id"], item["key"]) in provisions})
        if not cited:
            skipped["law"] += 1
            continue
        found.append((row["id"], row["decision_id"], expected, cited, text))
    return found, skipped


def _shown(candidate, provisions, popular):
    """Vorschriften für die Anfrage: genannte und Ablenker, stets gleich viele, soweit der Platz reicht. Geordnet nach Fundstelle, damit die Reihenfolge nichts verrät."""
    _, decision_id, _, cited, _ = candidate
    # Ablenker hängen nur vom Urteil ab. So bleibt ihre Auswahl wiederholbar.
    others = sorted((place for place in popular if place not in cited), key=lambda place: hashlib.sha256(f"{decision_id}{place}".encode()).digest())
    shown, room = [], prediction.MAX_LAW
    for places, limit in (([place for place, _ in cited.most_common()], prediction.CITED), (others, prediction.SHOWN)):
        for place in places:
            length = provisions[place][1]
            if len(shown) < limit and length <= room:
                shown.append(place)
                room -= length
    return sorted(shown)


def _balanced(candidates, size):
    """Gleich viele Fälle je Ausgang, neueste zuerst. Möglichst höchstens ein Zehntel nennt am häufigsten dieselbe Vorschrift, sonst prägen Serienverfahren die Auswahl."""
    queues = {code: [item for item in candidates if item[2] == code] for code in prediction.OUTCOMES}
    share, limit, used, chosen = min(size // len(queues), *map(len, queues.values())), max(1, size // 10), Counter(), []
    if not share:
        raise ValueError("Der Bestand enthält nicht zu jedem Ausgang ein geeignetes Urteil.")
    main = lambda item: item[3].most_common(1)[0][0]
    for _ in range(share):
        for queue in queues.values():
            taken = min(queue, key=lambda item: max(0, used[main(item)] - limit + 1))
            queue.remove(taken)
            used[main(taken)] += 1
            chosen.append(taken)
    return chosen


def create(db, size, *, now, today):
    """Legt eine Fallsammlung aus dem heutigen Bestand an. Dieselbe Datenlage ergibt dieselbe Auswahl."""
    if size < len(prediction.OUTCOMES):
        raise ValueError("Eine Fallsammlung braucht mindestens drei Fälle.")
    provisions = _current_provisions(db, today)
    candidates, skipped = _candidates(db, provisions)
    popular = [place for place, _ in sum((Counter(item[3].keys()) for item in candidates), Counter()).most_common(prediction.POOL)]
    shown = {item[0]: _shown(item, provisions, popular) for item in candidates}
    features = {item[0]: prediction.words(item[4], shown[item[0]]) for item in candidates}
    groups = {code: [item[0] for item in candidates if item[2] == code] for code in prediction.OUTCOMES}
    learned = min(map(len, groups.values())) - 1
    chosen = _balanced(candidates, size)
    number = db.execute("INSERT INTO legal_prediction_sets (ruleset, criteria, recorded_at) VALUES (?, ?, ?)",
                        (prediction.RULESET, json.dumps({"requested": size, "suitable": len(candidates), "skipped": skipped}, ensure_ascii=False), now)).lastrowid
    for position, (version_id, _, expected, cited, _) in enumerate(chosen):
        known = {code: [features[item] for item in [item for item in group if item != version_id][:learned]] for code, group in groups.items()}
        db.execute("INSERT INTO legal_prediction_cases (set_id, position, version_id, expected, simple) VALUES (?, ?, ?, ?, ?)", (number, position, version_id, expected, prediction.simple_guess(features[version_id], known)))
        db.executemany("INSERT INTO legal_prediction_provisions (set_id, position, number, provision_id, cited) VALUES (?, ?, ?, ?, ?)",
                       [(number, position, index, provisions[place][0], int(place in cited)) for index, place in enumerate(shown[version_id])])
    return number


def sets(db):
    if db is None:
        return []
    return [{"id": row["id"], "ruleset": row["ruleset"], "recorded_at": row["recorded_at"], "cases": row["cases"], "oldest": row["oldest"], "newest": row["newest"]} | _criteria(row)
            for row in db.execute("SELECT s.*, COUNT(*) AS cases, MIN(v.decided_on) AS oldest, MAX(v.decided_on) AS newest FROM legal_prediction_sets s JOIN legal_prediction_cases c ON c.set_id = s.id "
                                  "JOIN legal_decision_versions v ON v.id = c.version_id GROUP BY s.id ORDER BY s.id DESC")]


def _criteria(row):
    criteria = json.loads(row["criteria"])
    return {"suitable": criteria["suitable"], "skipped": [{"label": REASONS[code], "count": criteria["skipped"][code]} for code in REASONS if criteria["skipped"].get(code)]}


def _provisions(db, set_id, position):
    return [dict(row) for row in db.execute("SELECT n.number, n.cited, p.act_id, p.key, p.title, p.text FROM legal_prediction_provisions n JOIN legal_provision_versions p ON p.id = n.provision_id "
                                            "WHERE n.set_id = ? AND n.position = ? ORDER BY n.number", (set_id, position))]


def newest_set(db):
    row = db.execute("SELECT id FROM legal_prediction_sets WHERE ruleset = ? ORDER BY id DESC LIMIT 1", (prediction.RULESET,)).fetchone() if db else None
    if row is None:
        raise ValueError("Zu diesen Regeln gibt es noch keine Fallsammlung.")
    return row["id"]


def begin(db, model, knowledge, with_law, now, kind):
    """Setzt einen offenen Lauf mit denselben Angaben fort oder beginnt einen neuen mit der neuesten Fallsammlung."""
    values = (newest_set(db), model, prediction.RULESET, knowledge, int(with_law), kind)
    row = db.execute("SELECT r.id FROM legal_prediction_runs r WHERE r.set_id = ? AND r.model = ? AND r.ruleset = ? AND r.knowledge = ? AND r.with_law = ? AND r.kind = ? "
                     "AND NOT EXISTS (SELECT 1 FROM legal_prediction_results e WHERE e.run_id = r.id) ORDER BY r.id DESC LIMIT 1", values).fetchone()
    return row["id"] if row else db.execute("INSERT INTO legal_prediction_runs (set_id, model, ruleset, knowledge, with_law, kind, started_at) VALUES (?, ?, ?, ?, ?, ?, ?)", (*values, now)).lastrowid


def open_cases(db, run_id):
    """Noch nicht beantwortete Fälle eines Laufs."""
    set_id = db.execute("SELECT set_id FROM legal_prediction_runs WHERE id = ?", (run_id,)).fetchone()["set_id"]
    answered = {row["position"] for row in db.execute("SELECT position FROM legal_prediction_answers WHERE run_id = ?", (run_id,))}
    return cases(db, set_id, answered)


def cases(db, set_id, without=()):
    """Fälle einer Sammlung. Fälle aus inzwischen zurückgezogenen Urteilen entfallen."""
    result = []
    for row in db.execute("SELECT c.*, v.file_numbers FROM legal_prediction_cases c JOIN legal_decision_versions v ON v.id = c.version_id WHERE c.set_id = ? ORDER BY c.position", (set_id,)).fetchall():
        if row["position"] in without:
            continue
        if text := prediction.facts(_text(db, row["version_id"], "Tatbestand"), row["file_numbers"])[0]:
            laws = tuple({"name": repository.provision_name(db, item["act_id"], item["key"]), "title": item["title"], "text": item["text"]} for item in _provisions(db, row["set_id"], row["position"]))
            result.append((row["position"], row["expected"], prediction.Case(text, laws)))
    return result


def answer(db, run_id, position, *, result, chosen, reasoning, detail, attempts, usage, now):
    db.execute("INSERT INTO legal_prediction_answers (run_id, position, result, chosen, detail, attempts, prompt_tokens, completion_tokens, milliseconds, recorded_at) "
               "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (run_id, position, result, json.dumps(chosen), detail[:1000], attempts, *usage, now))
    db.execute("INSERT INTO legal_prediction_reasonings (run_id, position, text) VALUES (?, ?, ?)", (run_id, position, reasoning))


def _answers(db, run_id):
    rows = db.execute("SELECT a.*, COALESCE(t.text, '') AS reasoning, c.set_id, c.expected, c.simple, v.decision_id, v.court, v.file_numbers, v.decided_on FROM legal_prediction_answers a JOIN legal_prediction_runs r ON r.id = a.run_id "
                      "JOIN legal_prediction_cases c ON c.set_id = r.set_id AND c.position = a.position JOIN legal_decision_versions v ON v.id = c.version_id "
                      "LEFT JOIN legal_prediction_reasonings t ON t.run_id = a.run_id AND t.position = a.position WHERE a.run_id = ? ORDER BY a.position", (run_id,))
    return [dict(row) | {"chosen": json.loads(row["chosen"]), "provisions": _provisions(db, row["set_id"], row["position"])} for row in rows.fetchall()]


def finish(db, run_id, now, prices=None):
    """Wertet die Antworten aus und schließt den Lauf ab. Liefert, ob beide Vergleichswerte belegbar übertroffen sind, und die Kennzahlen."""
    run = db.execute("SELECT r.*, (SELECT COUNT(*) FROM legal_prediction_cases c WHERE c.set_id = r.set_id) AS size FROM legal_prediction_runs r WHERE r.id = ?", (run_id,)).fetchone()
    answers = _answers(db, run_id)
    if not answers:
        raise ValueError("Die Urteile der Fallsammlung sind nicht mehr verfügbar.")
    shown = lambda item: item["provisions"] if run["with_law"] else []
    found = prediction.figures([{"expected": item["expected"], "simple": item["simple"], "result": item["result"], "decided_on": item["decided_on"], "chosen": item["chosen"],
                                 "cited": [entry["number"] for entry in shown(item) if entry["cited"]], "shown": len(shown(item))} for item in answers], run["knowledge"])
    found |= {"missing": run["size"] - len(answers)} | {name: sum(item[name] for item in answers) for name in ("prompt_tokens", "completion_tokens", "milliseconds")}
    if prices:
        found["cost_usd"] = benchmark.cost(prices, found["prompt_tokens"], found["completion_tokens"])
    better = prediction.verdict(found)
    db.execute("INSERT INTO legal_prediction_results (run_id, better, figures, recorded_at) VALUES (?, ?, ?, ?)", (run_id, int(better), json.dumps(found), now))
    return better, found


_RUN = ("SELECT r.*, e.better, e.figures, e.recorded_at, (SELECT COUNT(*) FROM legal_prediction_answers a WHERE a.run_id = r.id) AS answered, "
        "(SELECT COUNT(*) FROM legal_prediction_cases c WHERE c.set_id = r.set_id) AS size FROM legal_prediction_runs r LEFT JOIN legal_prediction_results e ON e.run_id = r.id")


def _run(row):
    return {name: row[name] for name in ("id", "set_id", "model", "kind", "ruleset", "knowledge", "started_at", "recorded_at", "answered", "size")} | {
        "with_law": bool(row["with_law"]), "state": "open" if row["better"] is None else "better" if row["better"] else "not_better", "figures": json.loads(row["figures"]) if row["figures"] else None}


def runs(db, limit=20):
    return [_run(row) for row in db.execute(f"{_RUN} ORDER BY r.id DESC LIMIT ?", (limit,))] if db else []


def compared(db):
    """Rangliste der abgeschlossenen Läufe mit Vorschriften zur neuesten Fallsammlung."""
    entries = []
    try:
        chosen = newest_set(db)
    except ValueError:
        return entries
    for row in db.execute(f"{_RUN} WHERE r.set_id = ? AND r.with_law = 1 AND e.run_id IS NOT NULL ORDER BY r.id DESC", (chosen,)).fetchall():
        found = json.loads(row["figures"])
        answers = {item["position"]: item["result"] == item["expected"] for item in db.execute(
            "SELECT a.position, a.result, c.expected FROM legal_prediction_answers a JOIN legal_prediction_cases c ON c.set_id = ? AND c.position = a.position WHERE a.run_id = ?", (chosen, row["id"]))}
        entries.append({name: row[name] for name in ("id", "model", "kind", "knowledge", "recorded_at")} | {
            name: found.get(name) for name in ("cases", "correct", "low", "high", "after", "milliseconds", "cost_usd")} | {"answers": answers})
    return benchmark.ranking(entries)


def details(db, run_id):
    """Ein Lauf mit allen beantworteten Fällen."""
    row = db.execute(f"{_RUN} WHERE r.id = ?", (run_id,)).fetchone() if db else None
    if row is None:
        raise LookupError("Lauf nicht gefunden.")
    cases = []
    for item in _answers(db, run_id):
        name = lambda entry: repository.provision_name(db, entry["act_id"], entry["key"])
        cases.append({"decision": item["decision_id"], "name": f"{item['court']} {item['file_numbers']}", "decided_on": item["decided_on"], "expected": prediction.OUTCOMES[item["expected"]],
                      "result": prediction.CHOICES.get(item["result"], ""), "correct": item["result"] == item["expected"], "reasoning": item["reasoning"], "detail": item["detail"],
                      "cited": [name(entry) for entry in item["provisions"] if entry["cited"]], "chosen": [name(entry) for entry in item["provisions"] if entry["number"] in item["chosen"]]})
    return _run(row) | {"cases": cases}


def states(db):
    """Zustand je Fallsammlung und Lauf, für den Vorgangskatalog."""
    return {("prediction_set", row["id"]): "stored" for row in db.execute("SELECT id FROM legal_prediction_sets")} | {("model_prediction", row["id"]): _run(row)["state"] for row in db.execute(_RUN)}
