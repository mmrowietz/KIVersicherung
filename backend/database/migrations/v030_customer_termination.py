"""Kündigung durch den Kunden nach einem Schaden und Prüfung jeder Rücknahme einer Kündigung."""
from . import v027_change_reviews as reviews

ADDED = "customer_after_claim"
REVERSAL = "cancellation_withdrawal"


def _rules():
    known = next(rule for rule in reviews.RULES if rule.name == "termination")
    codes = tuple(code for code in known.codes if code != "application_withdrawal")
    # Für eine Rücknahme durch den Versicherer gibt es keine Frist.
    required = tuple(name for name in known.required if name != "deadline")
    return (reviews.Rule("termination", (*codes, ADDED), known.done, known.refused, known.required, optional=known.optional),
            reviews.Rule("reversal", (REVERSAL,), known.done, known.refused, (*required, "policy_id"),
                         optional=(*(name for name in known.optional if name != "policy_id"), "deadline")))


def apply(db):
    db.execute("""INSERT OR IGNORE INTO change_types (code, label, category, recorded_at, effective_at)
        VALUES (?, 'Kündigung durch den Kunden nach einem Schaden', 'termination',
                strftime('%Y-%m-%dT%H:%M:%f', 'now') || '000+00:00', '2026-01-01')""", (ADDED,))
    known = ", ".join(f"'{code}'" for code in (*(code for rule in reviews.RULES for code in rule.codes), ADDED, REVERSAL))
    db.execute("DROP TRIGGER IF EXISTS change_reviews_known_type")
    db.execute(f"""
        CREATE TRIGGER change_reviews_known_type BEFORE INSERT ON change_reviews WHEN NEW.change_code NOT IN ({known})
        BEGIN SELECT RAISE(ABORT, 'No review rules for this change type'); END
    """)
    for rule in _rules():
        codes = ", ".join(f"'{code}'" for code in rule.codes)
        db.execute(f"DROP TRIGGER IF EXISTS change_reviews_{rule.name}_rules")
        db.execute(f"""
            CREATE TRIGGER change_reviews_{rule.name}_rules BEFORE INSERT ON change_reviews
            WHEN NEW.change_code IN ({codes}) AND NOT ({rule.condition()})
            BEGIN SELECT RAISE(ABORT, 'Change review does not match its type: {rule.name}'); END
        """)
