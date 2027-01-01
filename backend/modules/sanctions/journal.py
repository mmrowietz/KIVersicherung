"""Protokoll der Sanktionsprüfung: Listen, Abrufe, Prüfungen, Treffer, Entscheidungen und Meldungen. Nichts davon wird geändert."""
import hashlib
import json

from . import matching
from ..customers import identity
from ...database.clock import business_day

OUTCOMES = {"excluded": "ausgeschlossen", "confirmed": "bestätigt"}
AUTHORITY = "Deutsche Bundesbank, Servicezentrum Finanzsanktionen"


def _insert(db, table, values, actor, recorded):
    values = {**values, "recorded_by": actor, "recorded_at": recorded, "effective_at": business_day(recorded)}
    return db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values())).lastrowid


def current_list(db):
    """Liste des letzten Abrufs mit ``refreshed_on``, sonst ``None``."""
    row = db.execute("""SELECT l.*, r.effective_at AS refreshed_on FROM sanctions_refreshes r JOIN sanctions_lists l ON l.id = r.list_id
                        ORDER BY r.id DESC LIMIT 1""").fetchone()
    return dict(row) if row else None


def adopt(db, content, form, actor, recorded):
    """Hält den Abruf fest und speichert die Liste, wenn sich ihr Inhalt geändert hat. Liefert, ob sie neu ist."""
    known = db.execute("SELECT id FROM sanctions_lists WHERE sha256 = ?", (content["sha256"],)).fetchone()
    list_id = known and known[0]
    if not known:
        list_id = _insert(db, "sanctions_lists", {"issued_on": content["issued_on"], "sha256": content["sha256"], "entry_count": len(content["entries"]), "format": form}, actor, recorded)
        for entry in content["entries"]:
            _insert(db, "sanctions_entries", {"list_id": list_id, **{key: json.dumps(value, ensure_ascii=False) if isinstance(value, list) else value
                                                                     for key, value in entry.items()}}, actor, recorded)
    _insert(db, "sanctions_refreshes", {"list_id": list_id}, actor, recorded)
    return not known


def entries(db, list_id):
    return [dict(row, **{key: json.loads(row[key]) for key in ("names", "birth_dates", "countries")})
            for row in db.execute("SELECT * FROM sanctions_entries WHERE list_id = ? ORDER BY id", (list_id,))]


def person_key(subject, names, birth_date):
    """Kennung der geprüften Angaben. Ändert sich der Name oder das Geburtsdatum, gilt ein früherer Ausschluss nicht mehr."""
    parts = sorted({" ".join(matching.tokens(name)) for name in names})
    return hashlib.sha256(json.dumps([subject, parts, birth_date], ensure_ascii=False).encode()).hexdigest()


def _last_outcome(alias):
    return f"(SELECT outcome FROM sanctions_decisions WHERE hit_id = {alias}.id ORDER BY id DESC LIMIT 1)"


def frozen(db, customer_id, list_id):
    """Steht ein bestätigter Treffer zu diesem Kunden noch auf der Liste? Ein neuer Name hebt ihn nicht auf."""
    return any(identity.canonical(db, row[0]) == identity.canonical(db, customer_id) for row in db.execute(f"""
        SELECT DISTINCT h.customer_id FROM sanctions_hits h WHERE h.customer_id IS NOT NULL AND {_last_outcome('h')} = 'confirmed'
          AND EXISTS (SELECT 1 FROM sanctions_entries e WHERE e.list_id = ? AND e.reference = (SELECT reference FROM sanctions_entries WHERE id = h.entry_id))
    """, (list_id,)).fetchall())


def record_check(db, purpose, payee, key, found, blocked, list_id, actor, recorded):
    """Speichert eine Prüfung mit neuen Treffern. ``found`` sind Übereinstimmungen ``(Name, Eintrag, Name auf der Liste, Regel)``."""
    known = {}
    for name, entry, listed, rule in found:
        row = db.execute(f"SELECT id, {_last_outcome('h')} AS outcome FROM sanctions_hits h WHERE person_key = ? AND entry_key = ? ORDER BY id DESC LIMIT 1",
                         (key, entry["entry_key"])).fetchone()
        known[entry["id"]] = (row, name, entry, listed, rule)
    held = blocked or any(row is None or row["outcome"] != "excluded" for row, *_ in known.values())
    check_id = _insert(db, "sanctions_checks", {
        "purpose": purpose, "customer_id": payee.customer_id, "claim_id": payee.claim_id, "names": json.dumps(list(payee.names), ensure_ascii=False), "birth_date": payee.birth_date, "person_key": key,
        "list_id": list_id, "ruleset": matching.RULESET, "outcome": "held" if held else "clear"}, actor, recorded)
    new = [_insert(db, "sanctions_hits", {"check_id": check_id, "entry_id": entry["id"], "customer_id": payee.customer_id, "person_key": key, "entry_key": entry["entry_key"],
                                          "name": name, "matched_name": listed, "rule": rule}, actor, recorded)
           for row, name, entry, listed, rule in known.values() if row is None]
    return {"id": check_id, "outcome": "held" if held else "clear", "new_hits": new}


def checked(db, key, list_id):
    return db.execute("SELECT 1 FROM sanctions_checks WHERE person_key = ? AND list_id = ?", (key, list_id)).fetchone() is not None


def hits(db, *, hit_id=None, limit=200):
    """Treffer mit Listeneintrag, Entscheidungen und Meldung, offene zuerst."""
    where, params = ("WHERE h.id = ?", (hit_id,)) if hit_id is not None else ("", ())
    rows = db.execute(f"""
        SELECT h.*, c.birth_date, c.purpose, e.reference, e.subject_type, e.names, e.birth_dates, e.countries, e.programme, {_last_outcome('h')} AS outcome
        FROM sanctions_hits h JOIN sanctions_checks c ON c.id = h.check_id JOIN sanctions_entries e ON e.id = h.entry_id {where}
        ORDER BY {_last_outcome('h')} IS NOT NULL, h.id DESC LIMIT ?""", (*params, limit)).fetchall()
    result = []
    for row in rows:
        decisions = [dict(item) for item in db.execute("SELECT outcome, reason, recorded_by, recorded_at FROM sanctions_decisions WHERE hit_id = ? ORDER BY id", (row["id"],))]
        report = db.execute("SELECT authority, submitted_on, recorded_by FROM sanctions_reports WHERE hit_id = ?", (row["id"],)).fetchone()
        result.append({**{key: row[key] for key in ("id", "customer_id", "name", "matched_name", "birth_date", "purpose", "reference", "subject_type", "programme", "outcome",
                                                    "recorded_at", "effective_at")},
                       "rule": matching.RULES[row["rule"]], "outcome_label": OUTCOMES.get(row["outcome"], "offen"), "decisions": decisions, "report": report and dict(report),
                       "listed": {key: json.loads(row[key]) for key in ("names", "birth_dates", "countries")}})
    return result


def decide(db, hit_id, outcome, reason, actor, recorded):
    return _insert(db, "sanctions_decisions", {"hit_id": hit_id, "outcome": outcome, "reason": reason}, actor, recorded)


def unresolved(db, customer_ids):
    """Gibt es zu dieser Person einen offenen oder bestätigten Treffer? Dann dürfen ihre Angaben nicht verschwinden."""
    return db.execute(f"SELECT 1 FROM sanctions_hits h WHERE h.customer_id IN (SELECT value FROM json_each(?)) AND COALESCE({_last_outcome('h')}, 'open') <> 'excluded'",
                      (json.dumps(list(customer_ids)),)).fetchone() is not None


def report(db, hit_id, submitted_on, actor, recorded):
    return _insert(db, "sanctions_reports", {"hit_id": hit_id, "authority": AUTHORITY, "submitted_on": submitted_on}, actor, recorded)
