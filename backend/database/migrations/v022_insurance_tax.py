"""Ausweis der Versicherungsteuer auf neuen Rechnungen. Frühere Rechnungen behalten leere Steuerfelder."""


def apply(db):
    existing = {row[1] for row in db.execute("PRAGMA table_info(invoices)")}
    for name in ("net_amount", "tax_rate", "tax_amount", "tax_ruleset"):
        if name not in existing:
            db.execute(f"ALTER TABLE invoices ADD COLUMN {name} TEXT")
    db.executescript("""
        CREATE TRIGGER IF NOT EXISTS invoice_states_tax BEFORE INSERT ON invoices
        WHEN NEW.net_amount IS NULL OR NEW.tax_rate IS NULL OR NEW.tax_amount IS NULL OR NEW.tax_ruleset IS NULL
            OR ROUND(CAST(NEW.amount AS REAL) * 100) <> ROUND(CAST(NEW.net_amount AS REAL) * 100) + ROUND(CAST(NEW.tax_amount AS REAL) * 100)
        BEGIN SELECT RAISE(ABORT, 'Invoice needs a matching tax statement'); END;
        CREATE TRIGGER IF NOT EXISTS invoice_tax_is_final
        BEFORE UPDATE OF amount, net_amount, tax_rate, tax_amount, tax_ruleset ON invoices
        BEGIN SELECT RAISE(ABORT, 'Invoice amounts are final'); END;
    """)
