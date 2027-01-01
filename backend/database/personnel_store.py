"""Personaldatei in ``auth.db``: Stände werden nur angefügt, der neueste je Personalnummer gilt."""
import secrets
from contextlib import closing

from ..auth import service as auth
from ..modules.access import personnel
from . import clock


def _latest(db):
    return [dict(row) for row in db.execute("SELECT * FROM personnel_records WHERE id IN (SELECT MAX(id) FROM personnel_records GROUP BY staff_number) ORDER BY staff_number")]


def _account(db, username):
    return db.execute("SELECT roles, disabled_at FROM users WHERE username = ?", (username,)).fetchone()


def import_file(data, actor):
    """Speichert geänderte Stände. Unveränderte werden nicht wiederholt."""
    items = personnel.records(data)
    with auth._write() as db:
        known = {row["staff_number"]: row for row in _latest(db)}
        changed = [item for item in items if item["staff_number"] not in known or any(known[item["staff_number"]][key] != item[key] for key in item)]
        db.executemany("INSERT INTO personnel_records (staff_number, username, starts_on, left_on, imported_by, imported_at) VALUES (?, ?, ?, ?, ?, ?)",
                       [(item["staff_number"], item["username"], item["starts_on"], item["left_on"], actor, clock.utc_now()) for item in changed])
    return len(changed)


def overview():
    with closing(auth._open()) as db:
        return {"people": [{key: row[key] for key in ("staff_number", "username", "starts_on", "left_on")}
                           | {"open": personnel.action(row, _account(db, row["username"]), clock.today())} for row in _latest(db)]}


def apply(today=None):
    """Tageslauf: legt fehlende Konten an und sperrt Ausgetretene. Liefert geprüfte, geänderte und gescheiterte Personen.

    Neue Konten erhalten ein zufälliges Passwort, das niemand kennt. Ein Admin übergibt den Zugang durch Zurücksetzen.
    """
    today = today or clock.today()
    changed = failed = 0
    with closing(auth._open()) as db:
        people = _latest(db)
    for record in people:
        try:
            with auth._write() as db:
                step = personnel.action(record, _account(db, record["username"]), today)
                if step == "clash":
                    raise ValueError("Der Benutzername gehört einem Kundenkonto.")
                if step == "create":
                    auth._insert_user(db, record["username"], secrets.token_urlsafe(24), personnel.RULES.roles, None, personnel.ACTOR, must_change=True)
            if step == "disable":
                auth.disable_user(record["username"], actor=personnel.ACTOR)
            changed += step in ("create", "disable")
        except ValueError as error:  # Etwa der letzte Admin. Der Fall bleibt offen und steht im Arbeitskorb.
            failed += 1
            print(f"Personaldatei {record['staff_number']}: {error}")
    return len(people), changed, failed
