"""Angebote und ihre Annahme. Die Berechnung liegt in denselben Spalten wie beim Antrag."""
import json

from ...database.clock import business_day

_QUOTE = ("damage_cost", "fixed_cost", "premium", "currency", "period")
_KNOWN = {"product", "version", "contents", "example", *_QUOTE}
_SELECT = "SELECT o.*, a.application_id FROM offers o LEFT JOIN offer_acceptances a ON a.offer_id = o.id"
ERASED = "gelöscht"


def insert(db, offer, inputs, quote):
    extra = {key: value for key, value in quote.items() if key not in _KNOWN}
    values = {**offer, "product_id": quote["product"], "product_version": quote["version"],
              **{key: inputs[key] for key in ("postal_code", "birth_date", "age", "family", "children")},
              **{key: quote[key] for key in _QUOTE},
              "contents": json.dumps(quote["contents"], ensure_ascii=False) if "contents" in quote else None,
              "example": int(quote["example"]) if "example" in quote else None,
              "extra": json.dumps(extra, ensure_ascii=False) if extra else None}
    db.execute(f"INSERT INTO offers ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))


def by_id(db, offer_id):
    return db.execute(f"{_SELECT} WHERE o.id = ?", (offer_id,)).fetchone()


def latest(db, limit):
    return db.execute(f"{_SELECT} ORDER BY o.recorded_at DESC, o.id LIMIT ?", (limit,)).fetchall()


def accept(db, offer_id, application_id, recorded):
    db.execute("INSERT INTO offer_acceptances (offer_id, application_id, recorded_at, effective_at) VALUES (?, ?, ?, ?)",
               (offer_id, application_id, recorded, business_day(recorded)))


_OLD = """birth_date IS NOT NULL AND valid_until < ? AND NOT EXISTS (
    SELECT 1 FROM offer_acceptances a WHERE a.offer_id = offers.id)"""


def count_old(db, cutoff):
    return db.execute(f"SELECT COUNT(*) FROM offers WHERE {_OLD}", (cutoff,)).fetchone()[0]


def erase_old(db, cutoff):
    """Entfernt die Angaben zur Person aus nie angenommenen Angeboten, die vor dem Stichtag abgelaufen sind."""
    return db.execute(f"UPDATE offers SET postal_code = ?, birth_date = NULL WHERE {_OLD}", (ERASED, cutoff)).rowcount
