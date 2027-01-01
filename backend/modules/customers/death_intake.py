"""Online gemeldete Todesfälle: Regel und Schutz bis zur Prüfung.

Eine Meldung beendet nichts. Passt sie zum Versicherungsnehmer, ruhen Mahnungen und Lastschriften, bis eine Person entschieden hat.
"""
from dataclasses import dataclass

from . import identity


@dataclass(frozen=True)
class IntakeRules:
    version: str
    daily_limit: int  # So viele Meldungen nimmt die Regel je Tag an. Demo-Wert.

    def __post_init__(self):
        if not self.version or self.daily_limit < 1:
            raise ValueError("Regelversion und Tagesgrenze werden benötigt.")


RULES = IntakeRules("sterbemeldung-demo-v1", daily_limit=50)
PROVISIONS = "Art. 5 DSGVO; Art. 22 DSGVO"
OPEN = "NOT EXISTS (SELECT 1 FROM online_death_report_results x WHERE x.report_id = r.id)"


def held_since(db, customer_id):
    """Tag, seit dem eine ungeprüfte Meldung Mahnungen und Lastschriften anhält, sonst ``None``."""
    if not customer_id:
        return None
    members = identity.members(db, identity.canonical(db, customer_id))
    marks = ", ".join("?" for _ in members)
    return db.execute(f"SELECT MIN(r.effective_at) FROM online_death_reports r WHERE r.held = 1 AND r.customer_id IN ({marks}) AND {OPEN}",
                      tuple(members)).fetchone()[0]
