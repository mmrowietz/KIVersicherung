"""Nachweis, dass ein Schreiben zugegangen ist: im Portal geöffnet oder als Brief mit Zustellnachweis.

Versendet heißt nicht zugegangen. Für welche Schreiben ein Nachweis nötig ist, legt der Aufrufer fest.
"""
import hashlib

from . import channels

RULESET = "receipt-proof-demo-v1"
SOURCES = {"portal": "im Portal geöffnet", "post": "Zustellnachweis der Post"}


def of_document(db, document_id):
    """Der früheste Nachweis oder ``None``."""
    row = db.execute("SELECT received_on, source FROM document_receipts WHERE document_id = ? ORDER BY received_on, id LIMIT 1", (document_id,)).fetchone()
    return row and {"received_on": row["received_on"], "source": row["source"], "source_label": SOURCES[row["source"]]}


def _record(db, document_id, source, received_on, today, recorded, letter_id=None):
    db.execute("""INSERT OR IGNORE INTO document_receipts (document_id, source, letter_id, received_on, ruleset, recorded_at, effective_at)
                  VALUES (?, ?, ?, ?, ?, ?, ?)""", (document_id, source, letter_id, received_on, RULESET, recorded, today))


def opened(db, document_id, today, recorded):
    """Der Kunde hat das Schreiben im Portal geöffnet. Es zählt das erste Mal."""
    _record(db, document_id, "portal", today, today, recorded)


def _letter(db, document_id):
    return db.execute("SELECT * FROM document_proof_letters WHERE document_id = ? ORDER BY outcome = 'sent' DESC, id DESC LIMIT 1", (document_id,)).fetchone()


def send(db, document, today, recorded):
    """Übergibt den Brief einmal, nach einem Fehler täglich erneut. Liefert ``sent``, ``failed`` oder ``None``, wenn heute nichts zu tun war."""
    letter = _letter(db, document["id"])
    if letter and (letter["outcome"] == "sent" or letter["effective_at"] >= today):
        return None
    try:
        if hashlib.sha256(document["content"].encode()).hexdigest() != document["sha256"]:
            raise ValueError("Der Text passt nicht zur Prüfsumme.")
        channels.send_with_proof(document["id"], document)
        outcome = "sent"
    except Exception:  # Ein Fehler des Versandwegs hält andere Schreiben nicht auf.
        outcome = "failed"
    db.execute("INSERT INTO document_proof_letters (document_id, outcome, ruleset, recorded_at, effective_at) VALUES (?, ?, ?, ?, ?)",
               (document["id"], outcome, RULESET, recorded, today))
    return outcome


def collect(db, document_id, today, recorded):
    """Fragt die Post nach dem Tag der Zustellung. Ohne Rückmeldung bleibt der Zugang unbewiesen."""
    letter = _letter(db, document_id)
    if not letter or letter["outcome"] != "sent":
        return None
    try:
        day = channels.proof_of(document_id, letter["effective_at"])
    except Exception:
        return None
    if day is None or not letter["effective_at"] <= day <= today:
        return None
    _record(db, document_id, "post", day, today, recorded, letter["id"])
    return day
