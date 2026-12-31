"""Rechtsdatenbank: Fassungen im amtlichen Wortlaut. Gespeicherte Fassungen werden nie geändert.

Nur ein Rückruf durch die Quelle löscht Texte einer Entscheidung und die Begründungen eines Modells dazu, siehe ``withdraw_decision``.

Eine Fassung eines Rechtsakts verweist auf die Fassungen ihrer Vorschriften. Unveränderte Vorschriften werden geteilt.
``valid_from`` ist die fachliche Gültigkeit, ``recorded_at`` der Kenntnisstand.
"""
import sqlite3
from contextlib import closing, contextmanager

from ..modules.law_compliance_reporting.legal import agent_repository, classifications, decision_repository, interpretations, opinions, position_repository, prediction_repository, repository, reviews, updates
from ..modules.law_compliance_reporting.legal.register import UnknownAct  # noqa: F401 - Teil der Schnittstelle
from .own_files import statements as _statements
from .paths import legal_path

_IMMUTABLE_V1 = ("legal_act_versions", "legal_provision_versions", "legal_act_version_provisions", "legal_fetches")

_V1 = """
CREATE TABLE legal_acts (
    id TEXT PRIMARY KEY, source TEXT NOT NULL, reference TEXT NOT NULL, jurisdiction TEXT NOT NULL CHECK (jurisdiction IN ('DE', 'EU')),
    recorded_at TEXT NOT NULL
);
CREATE TABLE legal_act_versions (
    id INTEGER PRIMARY KEY, act_id TEXT NOT NULL REFERENCES legal_acts(id), source_version TEXT NOT NULL,
    title TEXT NOT NULL, status TEXT NOT NULL, valid_from TEXT NOT NULL,
    valid_from_basis TEXT NOT NULL CHECK (valid_from_basis IN ('source', 'observed')),
    content_hash TEXT NOT NULL, format_version TEXT NOT NULL, source_url TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX legal_act_versions_act ON legal_act_versions(act_id, valid_from, id);
CREATE TABLE legal_provision_versions (
    id INTEGER PRIMARY KEY, act_id TEXT NOT NULL REFERENCES legal_acts(id), key TEXT NOT NULL, label TEXT NOT NULL,
    title TEXT NOT NULL, text TEXT NOT NULL, note TEXT NOT NULL, content_hash TEXT NOT NULL, recorded_at TEXT NOT NULL,
    UNIQUE (act_id, key, content_hash)
);
CREATE TABLE legal_act_version_provisions (
    version_id INTEGER NOT NULL REFERENCES legal_act_versions(id), position INTEGER NOT NULL,
    provision_id INTEGER NOT NULL REFERENCES legal_provision_versions(id), PRIMARY KEY (version_id, position)
) WITHOUT ROWID;
CREATE INDEX legal_act_version_provisions_provision ON legal_act_version_provisions(provision_id);
CREATE TABLE legal_fetches (
    id INTEGER PRIMARY KEY, act_id TEXT NOT NULL REFERENCES legal_acts(id), source_version TEXT NOT NULL, started_at TEXT NOT NULL,
    recorded_at TEXT NOT NULL, result TEXT NOT NULL CHECK (result IN ('new', 'unchanged', 'failed')),
    detail TEXT NOT NULL, etag TEXT NOT NULL, format_version TEXT NOT NULL, version_id INTEGER REFERENCES legal_act_versions(id),
    CHECK ((result = 'failed') = (version_id IS NULL))
);
CREATE INDEX legal_fetches_act ON legal_fetches(act_id, source_version, id);
""" + "".join(f"""
CREATE TRIGGER {table}_no_{action} BEFORE {action.upper()} ON {table}
BEGIN SELECT RAISE(ABORT, 'Gespeicherte Rechtsquellen werden nicht geändert.'); END;""" for table in _IMMUTABLE_V1 for action in ("update", "delete"))

_IMMUTABLE_V2 = ("legal_decision_versions", "legal_decision_norms", "legal_decision_withdrawals", "legal_citation_runs", "legal_citations", "legal_decision_runs")

_V2 = """
CREATE TABLE legal_decisions (
    id TEXT PRIMARY KEY, source TEXT NOT NULL, source_state TEXT NOT NULL, format_version TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE TABLE legal_decision_versions (
    id INTEGER PRIMARY KEY, decision_id TEXT NOT NULL REFERENCES legal_decisions(id), court TEXT NOT NULL, panel TEXT NOT NULL, kind TEXT NOT NULL,
    decided_on TEXT NOT NULL, file_numbers TEXT NOT NULL, ecli TEXT NOT NULL, content_hash TEXT NOT NULL, source_url TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX legal_decision_versions_decision ON legal_decision_versions(decision_id, id);
CREATE INDEX legal_decision_versions_date ON legal_decision_versions(decided_on);
CREATE TABLE legal_decision_norms (
    version_id INTEGER NOT NULL REFERENCES legal_decision_versions(id), position INTEGER NOT NULL, name TEXT NOT NULL, label TEXT NOT NULL, as_of TEXT NOT NULL,
    PRIMARY KEY (version_id, position)
) WITHOUT ROWID;
CREATE TABLE legal_decision_passages (
    version_id INTEGER NOT NULL REFERENCES legal_decision_versions(id), position INTEGER NOT NULL, section TEXT NOT NULL, number TEXT NOT NULL, text TEXT NOT NULL,
    PRIMARY KEY (version_id, position)
);
CREATE TABLE legal_decision_withdrawals (
    version_id INTEGER PRIMARY KEY REFERENCES legal_decision_versions(id), recorded_at TEXT NOT NULL
);
CREATE TABLE legal_citation_runs (
    version_id INTEGER NOT NULL REFERENCES legal_decision_versions(id), rule_version TEXT NOT NULL, recorded_at TEXT NOT NULL, PRIMARY KEY (version_id, rule_version)
) WITHOUT ROWID;
CREATE TABLE legal_citations (
    id INTEGER PRIMARY KEY, version_id INTEGER NOT NULL, rule_version TEXT NOT NULL, position INTEGER, act_id TEXT NOT NULL, key TEXT NOT NULL,
    label TEXT NOT NULL, origin TEXT NOT NULL CHECK (origin IN ('source', 'text')), unclear TEXT NOT NULL,
    FOREIGN KEY (version_id, rule_version) REFERENCES legal_citation_runs(version_id, rule_version)
);
CREATE INDEX legal_citations_provision ON legal_citations(act_id, key, rule_version, version_id);
CREATE INDEX legal_citations_version ON legal_citations(version_id, rule_version);
CREATE TABLE legal_decision_runs (
    id INTEGER PRIMARY KEY, source TEXT NOT NULL, started_at TEXT NOT NULL, recorded_at TEXT NOT NULL,
    result TEXT NOT NULL CHECK (result IN ('complete', 'partial', 'failed')), detail TEXT NOT NULL, found INTEGER NOT NULL, added INTEGER NOT NULL,
    changed INTEGER NOT NULL, withdrawn INTEGER NOT NULL, failed INTEGER NOT NULL
);
CREATE TRIGGER legal_decision_passages_no_update BEFORE UPDATE ON legal_decision_passages
BEGIN SELECT RAISE(ABORT, 'Gespeicherte Rechtsquellen werden nicht geändert.'); END;
CREATE TRIGGER legal_decision_passages_no_delete BEFORE DELETE ON legal_decision_passages
WHEN NOT EXISTS (SELECT 1 FROM legal_decision_withdrawals WHERE version_id = OLD.version_id)
BEGIN SELECT RAISE(ABORT, 'Texte einer Entscheidung löscht nur ein Rückruf.'); END;
""" + "".join(f"""
CREATE TRIGGER {table}_no_{action} BEFORE {action.upper()} ON {table}
BEGIN SELECT RAISE(ABORT, 'Gespeicherte Rechtsquellen werden nicht geändert.'); END;""" for table in _IMMUTABLE_V2 for action in ("update", "delete"))

_IMMUTABLE_V3 = ("legal_position_versions", "legal_position_passages", "legal_position_citation_runs", "legal_position_citations", "legal_adoptions",
                 "legal_classifications", "legal_classification_scopes", "legal_classification_releases")

_V3 = """
ALTER TABLE legal_decision_runs RENAME TO legal_runs;
ALTER TABLE legal_decision_versions ADD COLUMN language TEXT NOT NULL DEFAULT 'de';
CREATE TABLE legal_positions (
    id TEXT PRIMARY KEY, source TEXT NOT NULL, source_state TEXT NOT NULL, format_version TEXT NOT NULL, recorded_at TEXT NOT NULL, listed_at TEXT NOT NULL
);
CREATE TABLE legal_position_versions (
    id INTEGER PRIMARY KEY, position_id TEXT NOT NULL REFERENCES legal_positions(id), kind TEXT NOT NULL, reference TEXT NOT NULL, reference_key TEXT NOT NULL,
    title TEXT NOT NULL, summary TEXT NOT NULL, status TEXT NOT NULL CHECK (status IN ('draft', 'published', 'repealed')), published_on TEXT NOT NULL,
    applicable_from TEXT NOT NULL, language TEXT NOT NULL, source_url TEXT NOT NULL, document_url TEXT NOT NULL, content_hash TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX legal_position_versions_position ON legal_position_versions(position_id, id);
CREATE INDEX legal_position_versions_date ON legal_position_versions(published_on);
CREATE TABLE legal_position_passages (
    version_id INTEGER NOT NULL REFERENCES legal_position_versions(id), position INTEGER NOT NULL, section TEXT NOT NULL, number TEXT NOT NULL, text TEXT NOT NULL,
    PRIMARY KEY (version_id, position)
);
CREATE TABLE legal_position_citation_runs (
    version_id INTEGER NOT NULL REFERENCES legal_position_versions(id), rule_version TEXT NOT NULL, recorded_at TEXT NOT NULL, PRIMARY KEY (version_id, rule_version)
) WITHOUT ROWID;
CREATE TABLE legal_position_citations (
    id INTEGER PRIMARY KEY, version_id INTEGER NOT NULL, rule_version TEXT NOT NULL, position INTEGER, act_id TEXT NOT NULL, key TEXT NOT NULL,
    label TEXT NOT NULL, unclear TEXT NOT NULL,
    FOREIGN KEY (version_id, rule_version) REFERENCES legal_position_citation_runs(version_id, rule_version)
);
CREATE INDEX legal_position_citations_provision ON legal_position_citations(act_id, key, rule_version, version_id);
CREATE INDEX legal_position_citations_version ON legal_position_citations(version_id, rule_version);
CREATE TABLE legal_adoptions (
    id INTEGER PRIMARY KEY, reference_key TEXT NOT NULL, reference TEXT NOT NULL, title TEXT NOT NULL, published_on TEXT NOT NULL, applicable_from TEXT NOT NULL,
    statement TEXT NOT NULL, note TEXT NOT NULL, table_date TEXT NOT NULL, source_url TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX legal_adoptions_reference ON legal_adoptions(reference_key, id);
CREATE TABLE legal_classifications (
    id INTEGER PRIMARY KEY, version_id INTEGER NOT NULL REFERENCES legal_position_versions(id), adoption_id INTEGER REFERENCES legal_adoptions(id),
    adoption TEXT NOT NULL CHECK (adoption IN ('adopted', 'partial', 'rejected', 'open')),
    relation TEXT NOT NULL CHECK (relation IN ('restates', 'specifies', 'exceeds', 'contradicts', 'open')),
    stance TEXT NOT NULL CHECK (stance IN ('follow', 'deviate', 'watch', 'not_applicable')),
    reasoning TEXT NOT NULL, actor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX legal_classifications_version ON legal_classifications(version_id);
CREATE TABLE legal_classification_scopes (
    classification_id INTEGER NOT NULL REFERENCES legal_classifications(id), kind TEXT NOT NULL CHECK (kind IN ('line', 'product', 'process', 'module')),
    code TEXT NOT NULL, PRIMARY KEY (classification_id, kind, code)
) WITHOUT ROWID;
CREATE TABLE legal_classification_releases (
    classification_id INTEGER PRIMARY KEY REFERENCES legal_classifications(id), actor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
""" + "".join(f"""
CREATE TRIGGER {table}_no_{action} BEFORE {action.upper()} ON {table}
BEGIN SELECT RAISE(ABORT, 'Gespeicherte Positionen und Einordnungen werden nicht geändert.'); END;""" for table in _IMMUTABLE_V3 for action in ("update", "delete"))

_V4 = """
ALTER TABLE legal_runs ADD COLUMN open_documents INTEGER;
ALTER TABLE legal_runs ADD COLUMN ruleset TEXT NOT NULL DEFAULT '';
CREATE INDEX legal_runs_source ON legal_runs(source, recorded_at);
CREATE INDEX legal_act_versions_recorded ON legal_act_versions(recorded_at);
CREATE INDEX legal_decision_versions_recorded ON legal_decision_versions(recorded_at);
CREATE INDEX legal_position_versions_recorded ON legal_position_versions(recorded_at);
"""
_IMMUTABLE_V5 = ("legal_interpretations", "legal_interpretation_versions", "legal_interpretation_evidence", "legal_interpretation_decisions")

# Belege nennen den Zeichenbereich statt des Wortlauts, damit ein Rückruf auch das Zitat löscht.
_V5 = """
CREATE TABLE legal_interpretations (
    id INTEGER PRIMARY KEY, act_id TEXT NOT NULL REFERENCES legal_acts(id), key TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX legal_interpretations_provision ON legal_interpretations(act_id, key);
CREATE TABLE legal_interpretation_versions (
    id INTEGER PRIMARY KEY, interpretation_id INTEGER NOT NULL REFERENCES legal_interpretations(id), statement TEXT NOT NULL, reasoning TEXT NOT NULL,
    actor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX legal_interpretation_versions_interpretation ON legal_interpretation_versions(interpretation_id, id);
CREATE TABLE legal_interpretation_evidence (
    version_id INTEGER NOT NULL REFERENCES legal_interpretation_versions(id), number INTEGER NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('supports', 'limits', 'contradicts')),
    decision_version_id INTEGER REFERENCES legal_decision_versions(id), position_version_id INTEGER REFERENCES legal_position_versions(id),
    passage INTEGER NOT NULL, start INTEGER NOT NULL CHECK (start >= 0), length INTEGER NOT NULL CHECK (length > 0), quote_hash TEXT NOT NULL,
    PRIMARY KEY (version_id, number), CHECK ((decision_version_id IS NULL) <> (position_version_id IS NULL))
) WITHOUT ROWID;
CREATE TABLE legal_interpretation_decisions (
    id INTEGER PRIMARY KEY, version_id INTEGER NOT NULL REFERENCES legal_interpretation_versions(id),
    outcome TEXT NOT NULL CHECK (outcome IN ('released', 'rejected')), reason TEXT NOT NULL, actor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX legal_interpretation_decisions_version ON legal_interpretation_decisions(version_id, id);
""" + "".join(f"""
CREATE TRIGGER {table}_no_{action} BEFORE {action.upper()} ON {table}
BEGIN SELECT RAISE(ABORT, 'Gespeicherte Interpretationen werden nicht geändert.'); END;""" for table in _IMMUTABLE_V5 for action in ("update", "delete"))
_IMMUTABLE_V6 = ("legal_review_subjects", "legal_reviews", "legal_review_provisions", "legal_findings", "legal_finding_versions", "legal_finding_provisions",
                 "legal_finding_interpretations", "legal_finding_decisions")

_V6 = """
CREATE TABLE legal_review_subjects (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ('event', 'workflow', 'product', 'draft')), code TEXT NOT NULL, title TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('implemented', 'planned')), points TEXT NOT NULL CHECK (json_valid(points)), fields TEXT NOT NULL CHECK (json_valid(fields)),
    content_hash TEXT NOT NULL, actor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX legal_review_subjects_code ON legal_review_subjects(kind, code, id);
CREATE TABLE legal_reviews (
    id INTEGER PRIMARY KEY, subject_id INTEGER NOT NULL REFERENCES legal_review_subjects(id), question TEXT NOT NULL, on_date TEXT NOT NULL, actor TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
CREATE TABLE legal_review_provisions (
    review_id INTEGER NOT NULL REFERENCES legal_reviews(id), number INTEGER NOT NULL, act_id TEXT NOT NULL REFERENCES legal_acts(id), key TEXT NOT NULL,
    provision_id INTEGER NOT NULL REFERENCES legal_provision_versions(id), PRIMARY KEY (review_id, number), UNIQUE (review_id, act_id, key)
) WITHOUT ROWID;
CREATE TABLE legal_findings (
    id INTEGER PRIMARY KEY, review_id INTEGER NOT NULL REFERENCES legal_reviews(id), recorded_at TEXT NOT NULL
);
CREATE INDEX legal_findings_review ON legal_findings(review_id);
CREATE TABLE legal_finding_versions (
    id INTEGER PRIMARY KEY, finding_id INTEGER NOT NULL REFERENCES legal_findings(id), point TEXT NOT NULL,
    result TEXT NOT NULL CHECK (result IN ('fulfilled', 'deviation', 'unclear', 'not_applicable')), statement TEXT NOT NULL, reasoning TEXT NOT NULL,
    uncertainty TEXT NOT NULL, to_clarify TEXT NOT NULL, author_kind TEXT NOT NULL CHECK (author_kind IN ('person', 'agent')), actor TEXT NOT NULL,
    model TEXT NOT NULL, ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, CHECK ((author_kind = 'agent') = (model <> '' AND ruleset <> ''))
);
CREATE INDEX legal_finding_versions_finding ON legal_finding_versions(finding_id, id);
CREATE TABLE legal_finding_provisions (
    version_id INTEGER NOT NULL REFERENCES legal_finding_versions(id), number INTEGER NOT NULL, provision_id INTEGER NOT NULL REFERENCES legal_provision_versions(id),
    start INTEGER NOT NULL CHECK (start >= 0), length INTEGER NOT NULL CHECK (length > 0), PRIMARY KEY (version_id, number)
) WITHOUT ROWID;
CREATE TABLE legal_finding_interpretations (
    version_id INTEGER NOT NULL REFERENCES legal_finding_versions(id), interpretation_version_id INTEGER NOT NULL REFERENCES legal_interpretation_versions(id),
    state TEXT NOT NULL CHECK (state IN ('proposed', 'released')), PRIMARY KEY (version_id, interpretation_version_id)
) WITHOUT ROWID;
CREATE TABLE legal_finding_decisions (
    id INTEGER PRIMARY KEY, version_id INTEGER NOT NULL REFERENCES legal_finding_versions(id),
    outcome TEXT NOT NULL CHECK (outcome IN ('released', 'rejected')), reason TEXT NOT NULL, actor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX legal_finding_decisions_version ON legal_finding_decisions(version_id, id);
""" + "".join(f"""
CREATE TRIGGER {table}_no_{action} BEFORE {action.upper()} ON {table}
BEGIN SELECT RAISE(ABORT, 'Gespeicherte Prüfaufträge und Befunde werden nicht geändert.'); END;""" for table in _IMMUTABLE_V6 for action in ("update", "delete"))
_IMMUTABLE_V7 = ("legal_agent_orders", "legal_agent_runs", "legal_agent_answers", "legal_agent_results", "legal_model_checks")

_V7 = """
ALTER TABLE legal_interpretation_versions ADD COLUMN author_kind TEXT NOT NULL DEFAULT 'person' CHECK (author_kind IN ('person', 'agent'));
ALTER TABLE legal_interpretation_versions ADD COLUMN model TEXT NOT NULL DEFAULT '';
ALTER TABLE legal_interpretation_versions ADD COLUMN ruleset TEXT NOT NULL DEFAULT '' CHECK ((author_kind = 'agent') = (model <> '' AND ruleset <> ''));
CREATE TABLE legal_agent_orders (
    id INTEGER PRIMARY KEY, task TEXT NOT NULL CHECK (task IN ('review', 'interpretation')), review_id INTEGER REFERENCES legal_reviews(id),
    act_id TEXT REFERENCES legal_acts(id), key TEXT, actor TEXT NOT NULL, recorded_at TEXT NOT NULL,
    CHECK ((task = 'review') = (review_id IS NOT NULL)), CHECK ((task = 'interpretation') = (act_id IS NOT NULL AND key IS NOT NULL))
);
CREATE INDEX legal_agent_orders_review ON legal_agent_orders(review_id);
CREATE INDEX legal_agent_orders_provision ON legal_agent_orders(act_id, key);
CREATE TABLE legal_agent_runs (
    id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES legal_agent_orders(id), model TEXT NOT NULL, ruleset TEXT NOT NULL, started_at TEXT NOT NULL
);
CREATE INDEX legal_agent_runs_order ON legal_agent_runs(order_id, id);
CREATE TABLE legal_agent_answers (
    id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES legal_agent_runs(id), target TEXT NOT NULL, attempt INTEGER NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('stored', 'not_applicable', 'rejected', 'empty', 'known')), detail TEXT NOT NULL, content TEXT NOT NULL CHECK (json_valid(content)),
    prompt_tokens INTEGER NOT NULL, completion_tokens INTEGER NOT NULL, milliseconds INTEGER NOT NULL,
    finding_version_id INTEGER REFERENCES legal_finding_versions(id), interpretation_version_id INTEGER REFERENCES legal_interpretation_versions(id), recorded_at TEXT NOT NULL,
    CHECK ((outcome = 'stored') = ((finding_version_id IS NULL) <> (interpretation_version_id IS NULL)))
);
CREATE INDEX legal_agent_answers_run ON legal_agent_answers(run_id, id);
CREATE TABLE legal_agent_results (
    run_id INTEGER PRIMARY KEY REFERENCES legal_agent_runs(id), result TEXT NOT NULL CHECK (result IN ('complete', 'partial', 'interrupted')), detail TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
CREATE TABLE legal_model_checks (
    id INTEGER PRIMARY KEY, model TEXT NOT NULL, ruleset TEXT NOT NULL, cases TEXT NOT NULL, rules TEXT NOT NULL, passed INTEGER NOT NULL CHECK (passed IN (0, 1)),
    figures TEXT NOT NULL CHECK (json_valid(figures)), recorded_at TEXT NOT NULL
);
CREATE INDEX legal_model_checks_model ON legal_model_checks(model, id);
""" + "".join(f"""
CREATE TRIGGER {table}_no_{action} BEFORE {action.upper()} ON {table}
BEGIN SELECT RAISE(ABORT, 'Gespeicherte Aufträge, Läufe und Messungen des KI-Agenten werden nicht geändert.'); END;""" for table in _IMMUTABLE_V7 for action in ("update", "delete"))
_IMMUTABLE_V8 = ("legal_prediction_sets", "legal_prediction_cases", "legal_prediction_provisions", "legal_prediction_runs", "legal_prediction_answers", "legal_prediction_results")

_V8 = """
CREATE TABLE legal_prediction_sets (
    id INTEGER PRIMARY KEY, ruleset TEXT NOT NULL, criteria TEXT NOT NULL CHECK (json_valid(criteria)), recorded_at TEXT NOT NULL
);
CREATE TABLE legal_prediction_cases (
    set_id INTEGER NOT NULL REFERENCES legal_prediction_sets(id), position INTEGER NOT NULL, version_id INTEGER NOT NULL REFERENCES legal_decision_versions(id),
    expected TEXT NOT NULL CHECK (expected IN ('dismissed', 'partly', 'granted')), simple TEXT NOT NULL CHECK (simple IN ('dismissed', 'partly', 'granted')),
    PRIMARY KEY (set_id, position)
) WITHOUT ROWID;
CREATE TABLE legal_prediction_provisions (
    set_id INTEGER NOT NULL, position INTEGER NOT NULL, number INTEGER NOT NULL, provision_id INTEGER NOT NULL REFERENCES legal_provision_versions(id),
    cited INTEGER NOT NULL CHECK (cited IN (0, 1)), PRIMARY KEY (set_id, position, number), FOREIGN KEY (set_id, position) REFERENCES legal_prediction_cases(set_id, position)
) WITHOUT ROWID;
CREATE TABLE legal_prediction_runs (
    id INTEGER PRIMARY KEY, set_id INTEGER NOT NULL REFERENCES legal_prediction_sets(id), model TEXT NOT NULL, ruleset TEXT NOT NULL, knowledge TEXT NOT NULL,
    with_law INTEGER NOT NULL CHECK (with_law IN (0, 1)), started_at TEXT NOT NULL
);
CREATE TABLE legal_prediction_answers (
    run_id INTEGER NOT NULL REFERENCES legal_prediction_runs(id), position INTEGER NOT NULL, result TEXT CHECK (result IN ('dismissed', 'partly', 'granted', 'undecidable')),
    chosen TEXT NOT NULL CHECK (json_valid(chosen)), detail TEXT NOT NULL, attempts INTEGER NOT NULL,
    prompt_tokens INTEGER NOT NULL, completion_tokens INTEGER NOT NULL, milliseconds INTEGER NOT NULL, recorded_at TEXT NOT NULL, PRIMARY KEY (run_id, position)
) WITHOUT ROWID;
CREATE TABLE legal_prediction_reasonings (
    run_id INTEGER NOT NULL, position INTEGER NOT NULL, text TEXT NOT NULL, PRIMARY KEY (run_id, position), FOREIGN KEY (run_id, position) REFERENCES legal_prediction_answers(run_id, position)
) WITHOUT ROWID;
CREATE TRIGGER legal_prediction_reasonings_no_update BEFORE UPDATE ON legal_prediction_reasonings
BEGIN SELECT RAISE(ABORT, 'Gespeicherte Fallsammlungen und Vorhersagen werden nicht geändert.'); END;
CREATE TRIGGER legal_prediction_reasonings_no_delete BEFORE DELETE ON legal_prediction_reasonings
WHEN NOT EXISTS (SELECT 1 FROM legal_prediction_runs r JOIN legal_prediction_cases c ON c.set_id = r.set_id AND c.position = OLD.position
                 JOIN legal_decision_withdrawals w ON w.version_id = c.version_id WHERE r.id = OLD.run_id)
BEGIN SELECT RAISE(ABORT, 'Begründungen werden nur mit einer zurückgezogenen Entscheidung gelöscht.'); END;
CREATE TABLE legal_prediction_results (
    run_id INTEGER PRIMARY KEY REFERENCES legal_prediction_runs(id), better INTEGER NOT NULL CHECK (better IN (0, 1)), figures TEXT NOT NULL CHECK (json_valid(figures)), recorded_at TEXT NOT NULL
);
""" + "".join(f"""
CREATE TRIGGER {table}_no_{action} BEFORE {action.upper()} ON {table}
BEGIN SELECT RAISE(ABORT, 'Gespeicherte Fallsammlungen und Vorhersagen werden nicht geändert.'); END;""" for table in _IMMUTABLE_V8 for action in ("update", "delete"))

# Frontier-Modelle der Anbieter sind nur Maßstab. Bisherige Messungen betrafen selbst betriebene Modelle.
_V9 = """
ALTER TABLE legal_model_checks ADD COLUMN kind TEXT NOT NULL DEFAULT 'candidate' CHECK (kind IN ('candidate', 'reference'));
ALTER TABLE legal_prediction_runs ADD COLUMN kind TEXT NOT NULL DEFAULT 'candidate' CHECK (kind IN ('candidate', 'reference'));
"""
_IMMUTABLE_V10 = ("legal_run_orders", "legal_run_order_feeds", "legal_run_order_results")

# Von Hand gestartete Abrufe. Die Läufe selbst stehen weiter in ``legal_runs``.
_V10 = """
CREATE TABLE legal_run_orders (id INTEGER PRIMARY KEY, actor TEXT NOT NULL, recorded_at TEXT NOT NULL);
CREATE TABLE legal_run_order_feeds (
    order_id INTEGER NOT NULL REFERENCES legal_run_orders(id), source TEXT NOT NULL, PRIMARY KEY (order_id, source)
) WITHOUT ROWID;
CREATE TABLE legal_run_order_results (
    order_id INTEGER NOT NULL, source TEXT NOT NULL, outcome TEXT NOT NULL CHECK (outcome IN ('run', 'busy')), run_id INTEGER REFERENCES legal_runs(id),
    recorded_at TEXT NOT NULL, PRIMARY KEY (order_id, source), FOREIGN KEY (order_id, source) REFERENCES legal_run_order_feeds(order_id, source),
    CHECK ((outcome = 'run') = (run_id IS NOT NULL))
) WITHOUT ROWID;
""" + "".join(f"""
CREATE TRIGGER {table}_no_{action} BEFORE {action.upper()} ON {table}
BEGIN SELECT RAISE(ABORT, 'Gespeicherte Aufträge für Abrufe werden nicht geändert.'); END;""" for table in _IMMUTABLE_V10 for action in ("update", "delete"))
_IMMUTABLE_V11 = ("legal_opinion_versions", "legal_opinion_ratings", "legal_opinion_sources", "legal_opinion_decisions")

_V11 = """
CREATE TABLE legal_opinion_versions (
    id INTEGER PRIMARY KEY, code TEXT NOT NULL, content TEXT NOT NULL CHECK (json_valid(content)), content_hash TEXT NOT NULL,
    actor TEXT NOT NULL, model TEXT NOT NULL, ruleset TEXT NOT NULL, recorded_at TEXT NOT NULL, UNIQUE (code, content_hash)
);
CREATE TABLE legal_opinion_ratings (
    version_id INTEGER NOT NULL REFERENCES legal_opinion_versions(id), number INTEGER NOT NULL, event TEXT NOT NULL, title TEXT NOT NULL,
    level TEXT NOT NULL CHECK (level IN ('0', '1', '2', '3', '4', 'open')), reason TEXT NOT NULL, provisions TEXT NOT NULL CHECK (json_valid(provisions)),
    PRIMARY KEY (version_id, number), CHECK ((event = '') <> (title = ''))
) WITHOUT ROWID;
CREATE TABLE legal_opinion_sources (
    version_id INTEGER NOT NULL REFERENCES legal_opinion_versions(id), number INTEGER NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('supports', 'limits', 'contradicts')), provision_id INTEGER REFERENCES legal_provision_versions(id),
    decision_version_id INTEGER REFERENCES legal_decision_versions(id), position_version_id INTEGER REFERENCES legal_position_versions(id),
    passage INTEGER, start INTEGER NOT NULL, length INTEGER NOT NULL CHECK (length > 0), quote_hash TEXT NOT NULL,
    PRIMARY KEY (version_id, number), CHECK ((provision_id IS NOT NULL) + (decision_version_id IS NOT NULL) + (position_version_id IS NOT NULL) = 1),
    CHECK ((provision_id IS NULL) = (passage IS NOT NULL))
) WITHOUT ROWID;
CREATE TABLE legal_opinion_decisions (
    id INTEGER PRIMARY KEY, version_id INTEGER NOT NULL REFERENCES legal_opinion_versions(id), outcome TEXT NOT NULL CHECK (outcome IN ('released', 'rejected')),
    reason TEXT NOT NULL, actor TEXT NOT NULL, recorded_at TEXT NOT NULL, CHECK (outcome = 'released' OR length(reason) >= 10)
);
CREATE INDEX legal_opinion_decisions_version ON legal_opinion_decisions(version_id, id);
""" + "".join(f"""
CREATE TRIGGER {table}_no_{action} BEFORE {action.upper()} ON {table}
BEGIN SELECT RAISE(ABORT, 'Gespeicherte Gutachten werden nicht geändert.'); END;""" for table in _IMMUTABLE_V11 for action in ("update", "delete"))
_V12 = """
CREATE TABLE legal_fetch_rates (
    id INTEGER PRIMARY KEY, source TEXT NOT NULL, per_minute INTEGER NOT NULL CHECK (per_minute >= 1), actor TEXT NOT NULL, recorded_at TEXT NOT NULL
);
CREATE INDEX legal_fetch_rates_source ON legal_fetch_rates(source, id);
""" + "".join(f"""
CREATE TRIGGER legal_fetch_rates_no_{action} BEFORE {action.upper()} ON legal_fetch_rates
BEGIN SELECT RAISE(ABORT, 'Gespeicherte Abfrageraten werden nicht geändert.'); END;""" for action in ("update", "delete"))
MIGRATIONS = (_V1, _V2, _V3, _V4, _V5, _V6, _V7, _V8, _V9, _V10, _V11, _V12)


def _migrate(db):
    if db.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS):
        return
    # Zwei Prozesse können gleichzeitig starten, daher zählt der Stand erst mit der Schreibsperre.
    db.execute("BEGIN IMMEDIATE")
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            raise RuntimeError("Die Rechtsdatenbank stammt aus einer neueren Programmversion.")
        for number, script in enumerate(MIGRATIONS[version:], version + 1):
            for statement in _statements(script):
                db.execute(statement)
            db.execute(f"PRAGMA user_version = {number}")
        db.commit()
    except BaseException:
        db.rollback()
        raise


@contextmanager
def writing():
    path = legal_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA secure_delete = ON")  # Zurückgezogene Texte überschreiben
        _migrate(db)
        db.execute("BEGIN IMMEDIATE")
        try:
            yield db
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise


@contextmanager
def reading():
    """Ohne ersten Abruf gibt es noch keine Datei, dann ist der Bestand leer. Lesen legt keine an.

    ``mode=rw`` erlaubt SQLite, einen abgebrochenen Abruf zurückzurollen. ``query_only`` verhindert Änderungen.
    """
    path = legal_path()
    if not path.is_file():
        yield None
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=10, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only = ON")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if not version:  # Ein anderer Prozess legt sie gerade an.
            yield None
            return
        if version < len(MIGRATIONS):  # Ältere Datei: erst auf den heutigen Stand bringen.
            db.execute("PRAGMA query_only = OFF")
            _migrate(db)
            db.execute("PRAGMA query_only = ON")
        yield db


def record_success(act, source_version, parsed, **fetch):
    with writing() as db:
        return repository.record_success(db, act, source_version, parsed, **fetch)


def record_unchanged(act, source_version, **fetch):
    with writing() as db:
        repository.record_unchanged(db, act, source_version, **fetch)


def record_failure(act, source_version, detail, **fetch):
    with writing() as db:
        repository.record_failure(db, act, source_version, detail, **fetch)


def known_etag(act_id, source_version, format_version):
    with reading() as db:
        return repository.known_etag(db, act_id, source_version, format_version) if db else ""


def stored_act_versions(act_id):
    with reading() as db:
        return repository.stored_versions(db, act_id) if db else {}


def overview(today):
    with reading() as db:
        return repository.overview(db, today)


def act_details(act_id, today, on=None, known=None):
    with reading() as db:
        return repository.act_details(db, act_id, today, on, known)


def provision_details(act_id, key, today):
    with reading() as db:
        return repository.provision_details(db, act_id, key, today)


def stored_decisions(source):
    with reading() as db:
        return decision_repository.stored(db, source) if db else {}


def record_decision(source, decision_id, decision, **fetch):
    with writing() as db:
        return decision_repository.record(db, source, decision_id, decision, **fetch)


def withdraw_decision(decision_id, now):
    with writing() as db:
        return decision_repository.withdraw(db, decision_id, now)


def record_run(source, **run):
    with writing() as db:
        updates.record_run(db, source, **run)


def fetch_rate(feed):
    """Eingestellte Abrufe je Minute, sonst ``None``."""
    with reading() as db:
        return updates.stored_rate(db, feed) if db else None


def record_rates(rates, actor, now):
    updates.check_rates(rates)  # Ungültige Angaben legen keine Datenbank an
    with writing() as db:
        return updates.record_rates(db, rates, actor, now)


def rate_changes():
    with reading() as db:
        return updates.rate_changes(db)


def order_runs(feeds, actor, now):
    with writing() as db:
        return updates.order_runs(db, feeds, actor, now)


def finish_run_order(order_id, feed, now, *, busy=False):
    with writing() as db:
        updates.finish_run_order(db, order_id, feed, now, busy=busy)


def run_orders():
    with reading() as db:
        return updates.run_orders(db)


def last_complete_run(source):
    with reading() as db:
        return decision_repository.last_complete(db, source) if db else None


def due_feeds(now):
    with reading() as db:
        return updates.due(db, now)


def update_status(now):
    with reading() as db:
        return updates.status(db, now)


def recorded_changes(**filters):
    with reading() as db:
        return updates.changes(db, **filters)


def change_days():
    with reading() as db:
        return updates.days(db)


def analyse_pending(now, batch=50):
    """Wertet gespeicherte Entscheidungen nach einer Regeländerung neu aus, in kleinen Transaktionen."""
    total = 0
    while True:
        with writing() as db:
            pending = decision_repository.pending_analyses(db, batch)
            decision_repository.analyse_versions(db, pending, now)
        total += len(pending)
        if len(pending) < batch:
            return total


def decision_overview():
    with reading() as db:
        return decision_repository.overview(db)


def search_decisions(query, court, page):
    with reading() as db:
        return decision_repository.search(db, query, court, page)


def citing_decisions(act_id, key, page):
    with reading() as db:
        return decision_repository.citing(db, act_id, key, page)


def decision_details(decision_id):
    with reading() as db:
        return decision_repository.details(db, decision_id)


def stored_positions(source):
    with reading() as db:
        return position_repository.stored(db, source) if db else {}


def record_position(source, position_id, position, **fetch):
    with writing() as db:
        return position_repository.record(db, source, position_id, position, **fetch)


def position_listed(position_ids, now):
    with writing() as db:
        position_repository.listed(db, position_ids, now)


def record_adoptions(table_date, rows, **fetch):
    with writing() as db:
        return position_repository.record_adoptions(db, table_date, rows, **fetch)


def analyse_pending_positions(now):
    with writing() as db:
        return position_repository.analyse_pending(db, now)


def position_overview():
    with reading() as db:
        return position_repository.overview(db)


def search_positions(today, **filters):
    with reading() as db:
        return position_repository.search(db, today, **filters)


def citing_positions(act_id, key, page, today):
    with reading() as db:
        return position_repository.citing(db, act_id, key, page, today)


def adoptions():
    with reading() as db:
        return position_repository.adoptions(db)


def position_details(position_id, today):
    with reading() as db:
        return position_repository.details(db, position_id, today)


def classify_position(position_id, classification, *, actor, now):
    with writing() as db:
        return classifications.record(db, position_id, classification, actor=actor, now=now)


def release_classification(position_id, classification_id, *, actor, now):
    with writing() as db:
        classifications.release(db, position_id, classification_id, actor=actor, now=now)


def provision_interpretations(act_id, key, page, today):
    with reading() as db:
        return {"interpretations": interpretations.of_provision(db, act_id, key, today), "headnotes": interpretations.headnotes(db, act_id, key, page)}


def interpretation_overview(today, state=""):
    with reading() as db:
        return interpretations.overview(db, today, state)


def propose_interpretation(act_id, key, interpretation, *, author, now, today):
    with writing() as db:
        return interpretations.propose(db, act_id, key, interpretation, author=author, now=now, today=today)


def decide_interpretation(version_id, outcome, **decision):
    with writing() as db:
        interpretations.decide(db, version_id, outcome, **decision)


def review_overview(catalog, today):
    with reading() as db:
        return reviews.overview(db, catalog, today)


def review_counts():
    with reading() as db:
        return reviews.counts(db)


def review_details(review_id, catalog, today):
    with reading() as db:
        return reviews.details(db, review_id, catalog, today)


def review_package(review_id, catalog, today):
    """Unterlagen eines Prüfauftrags für den Agenten."""
    with reading() as db:
        return reviews.package(db, review_id, catalog, today)


def save_draft(title, fields, replaces, *, actor, now):
    with writing() as db:
        return reviews.save_draft(db, title, fields, replaces, actor=actor, now=now)


def create_review(kind, code, question, provisions, on_date, catalog, *, actor, now):
    with writing() as db:
        return reviews.create(db, kind, code, question, provisions, on_date, catalog, actor=actor, now=now)


def create_reviews(items, on_date, catalog, *, actor, now):
    """Mehrere Prüfaufträge in einer Transaktion. ``items`` nennt je Auftrag Art, Kennung, Frage und Vorschriften."""
    with writing() as db:
        return [reviews.create(db, *item, on_date, catalog, actor=actor, now=now) for item in items]


def propose_finding(review_id, finding, catalog, *, author, now, today):
    with writing() as db:
        return reviews.propose(db, review_id, finding, catalog, author=author, now=now, today=today)


def decide_finding(version_id, outcome, catalog, **decision):
    with writing() as db:
        reviews.decide(db, version_id, outcome, catalog, **decision)


def opinion_threads(subjects, today):
    with reading() as db:
        return opinions.threads(db, subjects, today)


def opinion_counts():
    with reading() as db:
        return opinions.counts(db)


def opinion_obstacles(texts, today):
    """Je Kennung, warum ein geprüfter Text nicht übernommen werden kann. Übernommene und übernehmbare fehlen."""
    with reading() as db:
        found = {code: opinions.obstacle(db, code, opinion, today) for code, opinion in texts.items()}
    return {code: reason for code, reason in found.items() if reason}


def new_opinions(texts):
    """Kennungen der Texte, die noch nicht übernommen sind."""
    with reading() as db:
        return [code for code, opinion in texts.items() if db and not opinions.known(db, code, opinion)]


def take_over_opinion(code, opinion, *, now, today):
    with writing() as db:
        return opinions.take_over(db, code, opinion, now=now, today=today)


def decide_opinion(version_id, outcome, subjects, **decision):
    with writing() as db:
        opinions.decide(db, version_id, outcome, subjects, **decision)


def review_obstacle(package):
    return agent_repository.obstacle(package)


def open_review_points(review_id, catalog, author, today):
    with reading() as db:
        return agent_repository.open_points(db, review_id, catalog, author, today)


def interpretation_package(act_id, key, today):
    """Unterlagen einer Vorschrift für den Agenten."""
    with reading() as db:
        return agent_repository.interpretation_package(db, act_id, key, today)


def order_agent_review(review_id, catalog, *, actor, now, today):
    with writing() as db:
        return agent_repository.order_review(db, review_id, catalog, actor=actor, now=now, today=today)


def order_agent_interpretation(act_id, key, *, actor, now, today):
    with writing() as db:
        return agent_repository.order_interpretation(db, act_id, key, actor=actor, now=now, today=today)


def next_agent_order(tasks=("review", "interpretation")):
    with reading() as db:
        return agent_repository.next_order(db, tasks)


def agent_orders(**chosen):
    with reading() as db:
        return agent_repository.orders(db, **chosen)


def start_agent_run(order_id, model, now):
    with writing() as db:
        return agent_repository.start(db, order_id, model, now)


def record_agent_answer(run_id, target, attempt, outcome, **content):
    with writing() as db:
        agent_repository.answer(db, run_id, target, attempt, outcome, **content)


def finish_agent_run(run_id, result, detail, now):
    with writing() as db:
        agent_repository.finish(db, run_id, result, detail, now)


def record_model_check(model, passed, figures, now, kind="candidate"):
    with writing() as db:
        return agent_repository.record_check(db, model, passed, figures, now, kind)


def model_released(model):
    with reading() as db:
        return agent_repository.released(db, model)


def model_checks():
    with reading() as db:
        return agent_repository.checks(db)


def create_prediction_set(size, *, now, today):
    with writing() as db:
        return prediction_repository.create(db, size, now=now, today=today)


def prediction_sets():
    with reading() as db:
        return prediction_repository.sets(db)


def begin_prediction(model, knowledge, with_law, now, kind="candidate"):
    with writing() as db:
        return prediction_repository.begin(db, model, knowledge, with_law, now, kind)


def open_prediction_cases(run_id):
    with reading() as db:
        return prediction_repository.open_cases(db, run_id)


def record_prediction(run_id, position, **answer):
    with writing() as db:
        prediction_repository.answer(db, run_id, position, **answer)


def finish_prediction(run_id, now, prices=None):
    with writing() as db:
        return prediction_repository.finish(db, run_id, now, prices)


def newest_prediction_cases():
    """Fälle der neuesten Sammlung, ohne einen Lauf zu beginnen."""
    with reading() as db:
        return prediction_repository.cases(db, prediction_repository.newest_set(db))


def model_benchmarks():
    """Ranglisten der gemessenen Modelle je Aufgabe."""
    with reading() as db:
        return {"agent": agent_repository.compared_checks(db), "prediction": prediction_repository.compared(db)}


def prediction_runs():
    with reading() as db:
        return prediction_repository.runs(db)


def prediction_details(run_id):
    with reading() as db:
        return prediction_repository.details(db, run_id)
