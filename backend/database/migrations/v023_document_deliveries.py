"""Versandaufträge neuer Dokumente mit Versuchen und Klärung. Frühere Dokumente erhalten keinen Auftrag."""
from ..temporal import ensure_temporal

TABLES = ("document_deliveries", "document_delivery_attempts", "document_delivery_decisions")


def apply(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS document_deliveries (
            id INTEGER PRIMARY KEY, document_id TEXT NOT NULL UNIQUE REFERENCES documents(id),
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL, finished_at TEXT
        );
        CREATE INDEX IF NOT EXISTS document_deliveries_open ON document_deliveries(id) WHERE finished_at IS NULL;
        CREATE TABLE IF NOT EXISTS document_delivery_attempts (
            id INTEGER PRIMARY KEY, delivery_id INTEGER NOT NULL REFERENCES document_deliveries(id),
            number INTEGER NOT NULL, channel TEXT NOT NULL CHECK (channel IN ('portal', 'post')),
            outcome TEXT NOT NULL CHECK (outcome IN ('delivered', 'failed')), failure TEXT, ruleset TEXT NOT NULL,
            recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL,
            UNIQUE (delivery_id, number), CHECK ((outcome = 'failed') = (failure IS NOT NULL))
        );
        CREATE UNIQUE INDEX IF NOT EXISTS document_delivered_once
            ON document_delivery_attempts(delivery_id) WHERE outcome = 'delivered';
        CREATE INDEX IF NOT EXISTS document_delivery_attempts_outcome ON document_delivery_attempts(outcome, channel);
        CREATE TABLE IF NOT EXISTS document_delivery_decisions (
            id INTEGER PRIMARY KEY, delivery_id INTEGER NOT NULL REFERENCES document_deliveries(id),
            action TEXT NOT NULL CHECK (action IN ('retry', 'close')), attempts INTEGER NOT NULL, reason TEXT NOT NULL,
            recorded_by TEXT NOT NULL, recorded_at TEXT NOT NULL, effective_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS document_delivery_decisions_delivery ON document_delivery_decisions(delivery_id);
        CREATE TRIGGER IF NOT EXISTS finished_delivery_has_no_attempt BEFORE INSERT ON document_delivery_attempts
        WHEN (SELECT finished_at FROM document_deliveries WHERE id = NEW.delivery_id) IS NOT NULL
        BEGIN SELECT RAISE(ABORT, 'Delivery is finished'); END;
        CREATE TRIGGER IF NOT EXISTS finished_delivery_has_no_decision BEFORE INSERT ON document_delivery_decisions
        WHEN (SELECT finished_at FROM document_deliveries WHERE id = NEW.delivery_id) IS NOT NULL
        BEGIN SELECT RAISE(ABORT, 'Delivery is finished'); END;
        CREATE TRIGGER IF NOT EXISTS delivered_document_finishes AFTER INSERT ON document_delivery_attempts
        WHEN NEW.outcome = 'delivered'
        BEGIN UPDATE document_deliveries SET finished_at = NEW.recorded_at WHERE id = NEW.delivery_id; END;
        CREATE TRIGGER IF NOT EXISTS closed_delivery_finishes AFTER INSERT ON document_delivery_decisions
        WHEN NEW.action = 'close'
        BEGIN UPDATE document_deliveries SET finished_at = NEW.recorded_at WHERE id = NEW.delivery_id; END;
        CREATE TRIGGER IF NOT EXISTS delivery_stays_finished BEFORE UPDATE OF document_id, finished_at ON document_deliveries
        WHEN OLD.finished_at IS NOT NULL OR NEW.document_id <> OLD.document_id
        BEGIN SELECT RAISE(ABORT, 'Delivery is finished'); END;
        CREATE TRIGGER IF NOT EXISTS delivery_attempt_is_final
        BEFORE UPDATE OF delivery_id, number, channel, outcome, failure, effective_at ON document_delivery_attempts
        BEGIN SELECT RAISE(ABORT, 'Delivery attempt is final'); END;
        CREATE TRIGGER IF NOT EXISTS delivery_decision_is_final
        BEFORE UPDATE OF delivery_id, action, attempts, effective_at ON document_delivery_decisions
        BEGIN SELECT RAISE(ABORT, 'Delivery decision is final'); END;
    """)
    ensure_temporal(db, TABLES)
