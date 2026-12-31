"""Protokoll zur Einordnung der Post von Kunden: Hinweise, Prüfung durch eine Person und Antworten auf einfache Fragen."""
import json

from . import triage
from ..readings.journal import insert

ACTOR = "Regel"
_URGENT = ", ".join(f"'{code}'" for code, item in triage.MATTERS.items() if item.urgent)
# Spalten für die Abfrage des Postfachs, ``w`` ist ein Anliegen mit ``waiting_id``. Ein Hinweis gilt, bis eine Person ihn eingeordnet hat.
COLUMNS = f"""
    (SELECT recorded_at FROM conversation_entries WHERE id = (SELECT MIN(entry_id) FROM message_marks m WHERE m.conversation_id = w.id AND m.entry_id >= w.waiting_id
        AND m.matter IN ({_URGENT}))) AS marked_at,
    EXISTS (SELECT 1 FROM message_marks m WHERE m.conversation_id = w.id AND m.entry_id >= w.waiting_id AND m.matter IN ({_URGENT})
        AND m.entry_id > COALESCE((SELECT MAX(entry_id) FROM message_reviews r WHERE r.conversation_id = w.id), 0)) AS unclassified,
    (SELECT json_object('urgent', urgent, 'at', (SELECT recorded_at FROM conversation_entries WHERE id = r.entry_id)) FROM message_reviews r
        WHERE r.conversation_id = w.id AND r.entry_id >= w.waiting_id ORDER BY id DESC LIMIT 1) AS last_review
"""


def urgency(row):
    """Ob das Anliegen eilt und seit welchem Eingang."""
    review = json.loads(row["last_review"] or "{}")
    if not row["unclassified"] and not review.get("urgent"):
        return False, None
    return True, row["marked_at"] or review.get("at")


def mark(db, conversation_id, entry, subject, recorded):
    """Hinweise der festen Regel zu einer Nachricht, ``subject`` nur bei der ersten. Schon gespeicherte bleiben. Liefert die Zahl der neuen."""
    found = {}
    for part, text in (("content", entry["content"]), ("subject", subject)):
        for item in triage.marks(text or ""):
            found.setdefault(item["matter"], item | {"part": part})
    known = {row[0] for row in db.execute("SELECT matter FROM message_marks WHERE entry_id = ? AND origin = 'rule'", (entry["id"],))}
    new = [item for code, item in found.items() if code not in known]
    for item in new:
        insert(db, "message_marks", {"conversation_id": conversation_id, "entry_id": entry["id"], **item, "origin": "rule", "ruleset": triage.RULESET}, ACTOR, recorded)
    return len(new)


def add_model_marks(db, run, found, sources, recorded):
    """Hinweise eines Modells. ``sources``: je Quelle der Eintrag, der Betreff gehört zur ersten Nachricht des Laufs."""
    first = next(source["id"] for source in sources.values() if source["id"])
    for item in found["matters"]:
        source = sources[item["source"]]
        insert(db, "message_marks", {"conversation_id": run["conversation_id"], "entry_id": source["id"] or first, "matter": item["matter"], "origin": "model", "run_id": run["id"],
                                     "part": "content" if source["id"] else "subject", **{name: item[name] for name in ("start", "length", "confidence")}, "ruleset": run["ruleset"]},
               "system", recorded)


def marks(db, conversation_id, since=0):
    return [dict(row) for row in db.execute("SELECT * FROM message_marks WHERE conversation_id = ? AND entry_id >= ? ORDER BY id", (conversation_id, since))]


def add_review(db, conversation_id, entry_id, matters, reason, actor, recorded):
    return insert(db, "message_reviews", {"conversation_id": conversation_id, "entry_id": entry_id, "matters": json.dumps(matters), "urgent": int(triage.is_urgent(matters)),
                                          "reason": reason, "ruleset": triage.RULESET}, actor, recorded)


def reviews(db, conversation_id):
    return [dict(row, matters=json.loads(row["matters"])) for row in db.execute("SELECT * FROM message_reviews WHERE conversation_id = ? ORDER BY id", (conversation_id,))]


def add_answer(db, run, questions, facts, content, refusal, entry_id, recorded):
    insert(db, "message_answers", {"run_id": run["id"], "conversation_id": run["conversation_id"], "questions": json.dumps(questions), "facts": json.dumps(facts, ensure_ascii=False, sort_keys=True),
                                   "content": content or None, "refusal": refusal or None, "entry_id": entry_id, "ruleset": triage.ANSWER_RULESET}, "system", recorded)


def answers(db, conversation_id):
    return [dict(row, questions=json.loads(row["questions"])) for row in db.execute("SELECT * FROM message_answers WHERE conversation_id = ? ORDER BY run_id", (conversation_id,))]


def automatic(db, conversation_id):
    """Einträge, die ohne eine Person entstanden sind."""
    return {row["entry_id"] for row in answers(db, conversation_id) if row["entry_id"]}
