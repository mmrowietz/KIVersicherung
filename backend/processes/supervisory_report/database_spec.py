from ...database.specifications.types import WorkflowSpec, step

_FIGURES = ("policies", "policy_versions", "policy_intervals", "policy_prices", "application_prices", "billing", "payments", "customer_merges", "claims", "claim_decisions",
            "claim_payments", "claim_reserves", "disputes", "recoveries", "proceedings", "proceeding_costs")

SPEC = WorkflowSpec("supervisory-report", "2", (
    step("scope", "implemented", "read_only", "Beendete Quartale nach dem letzten Bericht und den Kenntnisstand bestimmen.", reads=("reports", "policy_intervals", "automation_controls"),
         rules=("Nur Quartale, bis zu deren Ende es einen Vertrag gab.", "Eine Person kann jedes beendete Quartal selbst wählen.")),
    step("data", "implemented", "atomic", "Kennzahlen je Produkt für das Quartal und das Vorquartal zum selben Kenntnisstand berechnen.", reads=_FIGURES,
         rules=("Regel quartalsbericht-v1: Es zählt nur, was bis zum Kenntnisstand erfasst war.", "Beträge werden in ganzen Cent addiert.")),
    step("draft", "implemented", "atomic", "Fassung mit Prüfungen, offenen Punkten, Änderungen am Vorquartal und Prüfsumme speichern.", reads=("reports", "automation_controls"),
         appends=("reports", "job_runs"), revises=("job_runs",), rules=("In derselben Transaktion wie die Berechnung.", "Ohne geänderte Zahl entsteht keine weitere Fassung.")),
    step("review", "implemented", "atomic", "Freigabe oder Rückgabe mit Begründung speichern.", reads=("reports", "accounts"), appends=("reports",),
         rules=("Nur mit der Rolle management.", "Nur die neueste Fassung, je Fassung eine Entscheidung.", "Keine Übermittlung an Behörden (E10e).")),
    step("export", "implemented", "read_only", "Tabelle, CSV und Nachrechnung einer Fassung ausgeben.", reads=("reports", *_FIGURES)),
))
