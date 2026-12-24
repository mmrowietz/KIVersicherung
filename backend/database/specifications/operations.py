"""Operative Abläufe außerhalb des grafischen Prozesskatalogs."""
from .types import WorkflowSpec, step

OPERATIONS = (
    WorkflowSpec("authentication", "1", (
        step("login", "implemented", "atomic", "Passwort prüfen, Versuch festhalten und Sitzung anlegen.",
             reads=("accounts",), appends=("accounts",), revises=("accounts",),
             rules=("Nach fünf Fehlversuchen 15 Minuten gesperrt. Nur Hashwerte speichern.",)),
    ), False),
    WorkflowSpec("account-management", "1", (
        step("change-account", "implemented", "atomic", "Konto anlegen, Rollen ändern, sperren oder freigeben.",
             reads=("accounts", "customers"), appends=("accounts",), revises=("accounts",),
             rules=("Nur die Rolle admin. Der letzte aktive Admin bleibt erhalten. Jede Änderung wird protokolliert.",)),
        step("change-password", "implemented", "atomic", "Passwort ändern oder zurücksetzen und Sitzungen beenden.",
             reads=("accounts",), appends=("accounts",), revises=("accounts",),
             rules=("Startpasswörter müssen bei der ersten Anmeldung geändert werden. Nur Hashwerte speichern.",)),
    ), False),
    WorkflowSpec("identity-review", "1", (
        step("resolve", "implemented", "atomic", "Interne Zuordnung und Antragsprüfung gemeinsam speichern.",
             reads=("identity_review", "customers", "customer_versions", "policy_intervals", "application_prices"),
             appends=("identity_review", "assignments", "application_decisions"), revises=("applications",),
             rules=("Vollständige historische Treffer nicht erneut anlegen.",)),
    ), False),
    WorkflowSpec("customer-change", "1", (
        step("change", "implemented", "atomic", "Kundenversion und betroffene Vertragsänderungen gemeinsam speichern.",
             reads=("customer_versions", "customer_intervals", "policies", "policy_intervals", "products"),
             appends=("customer_versions", "policy_changes", "policy_versions", "policy_prices", "events", "billing", "documents"),
             projects=("customer_intervals", "policy_intervals"),
             rules=("Anschrift berücksichtigt betroffene Verträge und Produktpreisregeln.",
                    "Je betroffenem Vertrag Nachtrag und Beitragsausgleich speichern."),
             events=("PolicyChanged", "PolicyChangeRevised")),
    ), False),
    WorkflowSpec("customer-merge", "1", (
        step("merge", "implemented", "atomic", "Zusammenführung und Rücknahme jeweils historisieren.",
             reads=("customers", "customer_merges", "policy_intervals", "products"), appends=("customer_merges",),
             rules=("Zusammenführung bei kollidierenden Vertragsgrenzen ablehnen.",)),
    ), False),
    WorkflowSpec("follow-up-billing", "1", (
        step("start", "implemented", "atomic", "Beginn und Regelversion des Tageslaufs festhalten.", appends=("job_runs",)),
        step("invoice", "implemented", "atomic", "Fehlende Versicherungsjahre je Vertrag in eigener Transaktion berechnen.",
             reads=("policies", "policy_versions", "policy_intervals", "application_prices", "policy_prices", "customer_intervals", "billing"),
             appends=("billing", "documents", "job_runs"),
             rules=("Je Vertrag und Versicherungsjahr genau eine Beitragsrechnung.", "30 Tage Vorlauf, verpasste Jahre werden nachgeholt.",
                    "Keine Rechnung über das Vertragsende hinaus.")),
        step("finish", "implemented", "atomic", "Anzahl und Fehler des Laufs festhalten.", revises=("job_runs",),
             rules=("Fehler eines Vertrags stoppen die übrigen nicht.",)),
    ), False),
    WorkflowSpec("application-withdrawal", "1", (
        step("withdraw", "implemented", "atomic", "Fristprüfung, Entscheidung und gegebenenfalls Policenrücknahme.",
             reads=("applications", "application_prices", "products", "policy_versions", "policy_changes"),
             appends=("termination_requests", "application_decisions", "policy_versions", "events", "billing", "documents"),
             projects=("policy_intervals",), rules=("Nur Produktgründe und gültige Fristen akzeptieren.",
             "Bei wirksamem Widerruf bleibt frühere Kenntnis erhalten."), events=("PolicyApplicationRevoked",)),
    ), False),
    WorkflowSpec("cancellation-reversal", "1", (
        step("reverse", "implemented", "atomic", "Stornorücknahme mit erneuter Vertragsgrenzenprüfung.",
             reads=("policy_versions", "policy_intervals", "products", "policy_changes"),
             appends=("policy_versions", "policy_prices", "policy_changes", "events", "billing", "documents"),
             projects=("policy_intervals",), rules=("Frühere Stornoversion bleibt erhalten.",
             "Gutgeschriebenen Beitrag erneut berechnen und Rücknahme bestätigen."),
             events=("PolicyCancellationWithdrawn", "PolicyChangeRevised")),
    ), False),
    WorkflowSpec("legacy-assignment", "1", (
        step("assign", "implemented", "atomic", "Altantrag ohne Vertrag einem Kunden zuordnen.",
             reads=("customers", "customer_versions", "policy_intervals", "application_prices"),
             appends=("assignments", "identity_review", "application_decisions"),
             revises=("applications",), rules=("Nur bisher unzugeordnete Anträge bearbeiten. Verträge ohne Kunden gibt es nicht.",)),
    ), False),
    WorkflowSpec("premium-calculation", "1", (
        step("calculate", "implemented", "atomic", "Jede eigenständige Beitragsberechnung speichern.",
             reads=("products",), appends=("standalone_prices",),
             rules=("Frühere Berechnungen bleiben erhalten. Antragsberechnungen nutzen application_prices.",)),
    ), False),
    WorkflowSpec("event-processing", "1", (
        step("process", "implemented", "atomic", "Outbox-Eintrag, vorherigen Stand und Folgeentscheidung speichern.",
             reads=("events", "automation"), appends=("automation",), revises=("automation",),
             rules=("Unbekannte Ereignisse gehen zur Prüfung. Es erfolgt kein Versand.",)),
    ), False),
    WorkflowSpec("compliance-assessment", "1", (
        step("assess", "partial", "read_only", "Beispielprüfung im Arbeitsspeicher ohne persistente Befunde.",
             rules=("Rechtsquellen und Freigabehistorie sind für den Ausbau vorgesehen.",)),
    ), False),
    WorkflowSpec("compliance-source-update", "1", (
        step("refresh", "planned", "planned", "Rechtsquellen abrufen und Fassungen historisieren.",
             reads=("legal_sources",), appends=("legal_sources",),
             rules=("Quellenstand und fehlgeschlagene Abrufe nachvollziehbar halten.",)),
    ), False),
    WorkflowSpec("compliance-agent", "1", (
        step("review", "planned", "planned", "Belegbare Prozessbefunde mit fachlicher Freigabe speichern.",
             reads=("legal_sources",), appends=("reports",),
             rules=("Quellenfassungen und Prüfentscheidungen referenzieren.",)),
    ), False),
    WorkflowSpec("policy-customer-assignment", "1", (
        step("assign", "planned", "planned", "Künftige Zuordnung und Umzuordnung bestehender Policen.",
             reads=("customers", "policies", "policy_intervals", "products"), appends=("assignments", "events"),
             rules=("Produktregeln für zulässige Policen und erneute Vertragsgrenzenprüfung festlegen.",
                    "Wirksamkeitszeit und Kenntniszeit historisieren.")),
    ), False),
)
