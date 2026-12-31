"""Kein Vertrag ohne vorhandenen Kunden."""


def apply(db):
    orphans = db.execute("""
        SELECT COUNT(*) FROM issued_policies p
        WHERE NOT EXISTS (SELECT 1 FROM customers c WHERE c.id = p.customer_id)
    """).fetchone()[0]
    if orphans:
        raise ValueError(f"Der Bestand enthält {orphans} Verträge ohne Kunden und wird nicht übernommen. "
                         "Bitte zuerst zuordnen, siehe docs/kunden/kunden-vertragsgrenzen.md.")
    db.executescript("""
        CREATE TRIGGER IF NOT EXISTS contract_needs_existing_customer
        BEFORE INSERT ON issued_policies
        WHEN NOT EXISTS (SELECT 1 FROM customers WHERE id = NEW.customer_id)
        BEGIN SELECT RAISE(ABORT, 'Contract requires an existing customer'); END;

        CREATE TRIGGER IF NOT EXISTS contract_keeps_existing_customer
        BEFORE UPDATE OF customer_id ON issued_policies
        WHEN NOT EXISTS (SELECT 1 FROM customers WHERE id = NEW.customer_id)
        BEGIN SELECT RAISE(ABORT, 'Contract requires an existing customer'); END;

        CREATE TRIGGER IF NOT EXISTS contract_customer_cannot_be_deleted
        BEFORE DELETE ON customers
        WHEN EXISTS (SELECT 1 FROM issued_policies WHERE customer_id = OLD.id)
        BEGIN SELECT RAISE(ABORT, 'Customer has contracts'); END;

        CREATE TRIGGER IF NOT EXISTS contract_customer_keeps_id
        BEFORE UPDATE OF id ON customers
        WHEN NEW.id IS NOT OLD.id AND EXISTS (SELECT 1 FROM issued_policies WHERE customer_id = OLD.id)
        BEGIN SELECT RAISE(ABORT, 'Customer has contracts'); END;
    """)
