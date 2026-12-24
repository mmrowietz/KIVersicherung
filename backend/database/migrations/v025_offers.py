"""Angebote mit festgehaltenem Beitrag und ihre Annahme durch höchstens einen Antrag."""
from ..temporal import ensure_temporal

FIXED = ("id", "recorded_at", "effective_at", "effective_until", "valid_until", "channel", "recorded_by", "ruleset", "product_id",
         "product_version", "age", "family", "children", "payment_frequency", "damage_cost", "fixed_cost", "premium", "currency",
         "period", "contents", "example", "extra")


def apply(db):
    db.executescript(f"""
        CREATE TABLE IF NOT EXISTS offers (
            id TEXT PRIMARY KEY, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, effective_until TEXT,
            valid_until TEXT NOT NULL, channel TEXT NOT NULL CHECK (channel IN ('public', 'internal')), recorded_by TEXT,
            ruleset TEXT NOT NULL, product_id TEXT NOT NULL, product_version TEXT NOT NULL,
            postal_code TEXT NOT NULL, birth_date TEXT, age INTEGER NOT NULL, family TEXT NOT NULL, children INTEGER NOT NULL,
            payment_frequency TEXT NOT NULL, damage_cost TEXT NOT NULL, fixed_cost TEXT NOT NULL, premium TEXT NOT NULL,
            currency TEXT NOT NULL, period TEXT NOT NULL, contents TEXT, example INTEGER, extra TEXT
        );
        CREATE INDEX IF NOT EXISTS offers_recorded ON offers(recorded_at);
        CREATE INDEX IF NOT EXISTS offers_valid_until ON offers(valid_until) WHERE birth_date IS NOT NULL;
        CREATE TABLE IF NOT EXISTS offer_acceptances (
            id INTEGER PRIMARY KEY, offer_id TEXT NOT NULL UNIQUE REFERENCES offers(id),
            application_id TEXT NOT NULL UNIQUE REFERENCES applications(id),
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE TRIGGER IF NOT EXISTS offer_terms_are_final BEFORE UPDATE OF {', '.join(FIXED)} ON offers
        BEGIN SELECT RAISE(ABORT, 'Offer is final'); END;
        CREATE TRIGGER IF NOT EXISTS offer_expires BEFORE INSERT ON offer_acceptances
        WHEN substr(NEW.recorded_at, 1, 10) > (SELECT valid_until FROM offers WHERE id = NEW.offer_id)
        BEGIN SELECT RAISE(ABORT, 'Offer has expired'); END;
        CREATE TRIGGER IF NOT EXISTS offer_acceptance_is_final
        BEFORE UPDATE OF offer_id, application_id, recorded_at, effective_at ON offer_acceptances
        BEGIN SELECT RAISE(ABORT, 'Acceptance is final'); END;
    """)
    ensure_temporal(db, ("offers", "offer_acceptances"))
