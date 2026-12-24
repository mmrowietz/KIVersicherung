"""Fachliche Datenbestände und ihre derzeitige physische Ablage."""
from .types import DataSet

DATASETS = (
    DataSet("customers", ("customers",), "identity", "Dauerhafte Kundenidentität"),
    DataSet("customer_versions", ("customer_versions", "customer_change_reasons"), "bitemporal", "Kundenmerkmale und Änderungsgründe"),
    DataSet("customer_intervals", ("customer_time_intervals",), "projection", "Bitemporale Kundensichten"),
    DataSet("identity_review", ("identity_requests", "identity_candidates", "identity_decisions"), "append", "Antragsmerkmale, Treffer und Zuordnungsentscheidungen"),
    DataSet("customer_merges", ("customer_merges", "customer_merge_reversals"), "append", "Zusammenführungen und Rücknahmen"),
    DataSet("applications", ("applications",), "state", "Antragsdaten und aktueller Bearbeitungsstand"),
    DataSet("assignments", ("customer_assignments",), "append", "Zuordnung von Anträgen zu Kunden"),
    DataSet("application_prices", ("application_calculations",), "append", "Tarifeingaben und Beitragsberechnungen im Antrag"),
    DataSet("application_decisions", ("application_decisions",), "append", "Antragsstatus und Produktprüfung"),
    DataSet("policies", ("issued_policies",), "state", "Policenidentität und Vertragszuordnung"),
    DataSet("policy_versions", ("policy_versions",), "bitemporal", "Vertragsjournal einschließlich Rücknahmen"),
    DataSet("policy_intervals", ("policy_time_intervals",), "projection", "Technische und fachliche Vertragsintervalle"),
    DataSet("policy_changes", ("policy_changes", "policy_change_evaluations"), "append", "Änderungsvorgänge und Preisentscheidungen"),
    DataSet("policy_prices", ("policy_premium_calculations",), "append", "Neuberechnete Vertragsbeiträge"),
    DataSet("termination_requests", ("termination_requests",), "append", "Storno- und Widerrufsprüfungen samt Grund und Frist"),
    DataSet("events", ("policy_snapshots", "domain_events", "event_outbox"), "append", "Vertragsereignisse und transaktionale Outbox"),
    DataSet("automation", ("event_outbox", "event_outbox_history", "action_decisions"), "history", "Bearbeitung und Entscheidung über Folgeaktionen"),
    DataSet("standalone_prices", ("premium_calculations",), "append", "Separater Beitragsrechner in calculations.db"),
    DataSet("claims", (), "planned", "Schadenmeldungen und Entscheidungen", True),
    DataSet("billing", (), "planned", "Beitragspläne, Abrechnungen und Zahlungen", True),
    DataSet("documents", (), "planned", "Dokumente und Versandstände", True),
    DataSet("reports", (), "planned", "Aufsichtsberichte und Freigaben", True),
    DataSet("legal_sources", (), "planned", "Rechtsquellen und Compliance-Befunde", True),
    DataSet("products", (), "code", "Produktversionen und Regeln im Produktkatalog"),
)
