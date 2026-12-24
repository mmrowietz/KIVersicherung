"""Validierung und lesbare Ausgabe der Datenbankspezifikationen."""
from dataclasses import asdict

from ...processes.catalog import PROCESSES
from ...processes.policy_issuance.database_spec import SPEC as ISSUANCE
from ...processes.cancellation.database_spec import SPEC as CANCELLATION
from ...processes.policy_change.database_spec import SPEC as CHANGE
from ...processes.claim_handling.database_spec import SPEC as CLAIM
from ...processes.renewal.database_spec import SPEC as RENEWAL
from ...processes.supervisory_report.database_spec import SPEC as REPORT
from .areas import AREAS
from .datasets import DATASETS
from .operations import OPERATIONS

WORKFLOWS = (ISSUANCE, CLAIM, CHANGE, CANCELLATION, RENEWAL, REPORT, *OPERATIONS)


def validate_specifications(workflows=WORKFLOWS, datasets=DATASETS, processes=PROCESSES, areas=AREAS):
    data = {item.id: item for item in datasets}
    specs = {item.id: item for item in workflows}
    if len(data) != len(datasets) or len(specs) != len(workflows):
        raise ValueError("Datenbestände und Prozessspezifikationen benötigen eindeutige IDs.")
    for item in datasets:
        if not item.id or not item.description or (not item.tables and item.history not in ("planned", "code")):
            raise ValueError("Ungültiger Datenbestand: " + item.id)
    if len({area.id for area in areas}) != len(areas) or sorted(d for area in areas for d in area.datasets) != sorted(data):
        raise ValueError("Jeder Datenbestand muss zu genau einem Bereich gehören.")
    catalogued = {s.id for s in workflows if s.catalogued}
    if catalogued != {p.id for p in processes}:
        raise ValueError("Prozesskatalog und Datenbankspezifikationen stimmen nicht überein.")
    for process in processes:
        if {s.id for s in specs[process.id].steps} != {s.id for s in process.steps}:
            raise ValueError("Fehlende oder unbekannte Schritte in " + process.id)
    for workflow in workflows:
        for step in workflow.steps:
            for access in step.accesses:
                if access.data not in data:
                    raise ValueError(f"Unbekannter Datenbestand {access.data} in {workflow.id}/{step.id}.")
                dataset = data[access.data]
                if dataset.planned and step.state == "implemented":
                    raise ValueError(f"Geplanter Datenbestand in implementiertem Schritt {workflow.id}/{step.id}.")
                if dataset.history == "code" and access.operation != "read":
                    raise ValueError("Produktkataloge können hier nur gelesen werden.")
                if step.transaction == "read_only" and access.operation != "read":
                    raise ValueError("Leseschritte dürfen keine Schreibzugriffe vorsehen.")
                if step.state != "planned" and step.transaction == "planned":
                    raise ValueError("Geplante Transaktion in einem umgesetzten Schritt.")
    return True


def specification_catalog():
    validate_specifications()
    return {"datasets": [asdict(item) for item in DATASETS],
            "areas": [asdict(item) for item in AREAS],
            "workflows": [asdict(item) for item in WORKFLOWS]}


def workflow_spec(process_id):
    validate_specifications()
    for workflow in WORKFLOWS:
        if workflow.id == process_id:
            return asdict(workflow)
    raise ValueError("Prozessspezifikation nicht gefunden.")
