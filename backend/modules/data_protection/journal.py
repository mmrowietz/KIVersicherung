"""Gespeicherte Dokumente und Rat. Bestätigt ist ein Dokument mit Rat und einem danach angenommenen Beschluss."""
from ..governance import journal as governance

KIND = "privacy"


def documents(db, subject=None):
    rows = db.execute("SELECT * FROM privacy_documents ORDER BY id DESC").fetchall()
    advice = {row["document_id"]: dict(row) for row in db.execute("SELECT * FROM privacy_advice").fetchall()}
    resolutions = [item for item in governance.resolutions(db) if item["kind"] == KIND]
    result = []
    for row in rows:
        item = dict(row) | {"advice": advice.get(row["id"])}
        found = next((r for r in resolutions if item["sha256"] in r["content"]), None)
        item["resolution"] = found and {"id": found["id"], "state": found["state"]}
        item["confirmed"] = bool(item["advice"] and found and found["state"] == "adopted")
        if subject is None or item["subject"] == subject:
            result.append(item)
    return result


def confirmed(db, subject):
    return [item for item in documents(db, subject) if item["confirmed"]]
