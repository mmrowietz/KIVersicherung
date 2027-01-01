"""Vertragsübertragung durch die Beteiligten: Regel, Zustände und Lesezugriffe.

Eine Einladung hat Schritte, die nur ergänzt werden. Ohne Schritt gilt sie als offen, bis ihre Frist abläuft.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class TransferRules:
    version: str
    code_days: int        # So lange gilt die Einladung
    attempts: int         # Fehlversuche, nach denen ein Code nicht mehr gilt
    withdrawal_days: int  # So lange kann die neue Person ihre Zustimmung mindestens widerrufen

    def __post_init__(self):
        if not self.version or min(self.code_days, self.attempts, self.withdrawal_days) < 1:
            raise ValueError("Regelversion und positive Werte werden benötigt.")


RULES = TransferRules("vertragsuebertragung-demo-v1", code_days=14, attempts=5, withdrawal_days=14)
PROVISIONS = "§ 311 BGB; § 415 BGB; § 7 VVG; Art. 22 DSGVO"
STATES = {"invited": "Eingeladen", "consented": "Zugestimmt, wartet auf die Ausführung", "rejected": "Abgelehnt", "referred": "Bei einer Person",
          "withdrawn": "Zurückgezogen", "expired": "Abgelaufen", "executed": "Ausgeführt", "closed": "Ohne Wechsel abgeschlossen"}
PENDING = ("invited", "consented", "referred")  # Solange läuft eine Übertragung, je Vertrag nur eine
ANSWERABLE = ("invited", "rejected")            # Die neue Person kann zustimmen
REVOCABLE = (*PENDING, "rejected")              # Beide Seiten können zurückziehen


def latest(db, transfer_id):
    """Letzter Schritt oder ``None``."""
    return db.execute("SELECT * FROM policy_transfer_steps WHERE transfer_id = ? ORDER BY id DESC LIMIT 1", (transfer_id,)).fetchone()


def state(transfer, step, today):
    if step:
        return step["state"]
    return "invited" if transfer["valid_until"] >= today else "expired"


def of_policy(db, policy_id):
    return db.execute("SELECT * FROM policy_transfers WHERE policy_id = ? ORDER BY recorded_at, rowid", (policy_id,)).fetchall()
