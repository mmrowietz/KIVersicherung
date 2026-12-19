"""Katalog der verfügbaren Prozessdefinitionen."""

from dataclasses import asdict

from ..modules.registry import MODULES
from .cancellation.definition import DEFINITION as CANCELLATION
from .claim_handling.definition import DEFINITION as CLAIM_HANDLING
from .policy_change.definition import DEFINITION as POLICY_CHANGE
from .policy_issuance.definition import DEFINITION as POLICY_ISSUANCE
from .renewal.definition import DEFINITION as RENEWAL
from .supervisory_report.definition import DEFINITION as SUPERVISORY_REPORT
from .service import validate_process

PROCESSES = (POLICY_ISSUANCE, CLAIM_HANDLING, POLICY_CHANGE, CANCELLATION, RENEWAL, SUPERVISORY_REPORT)


def process_catalog() -> list[dict]:
    module_ids = {module["id"] for module in MODULES}
    if len({process.id for process in PROCESSES}) != len(PROCESSES):
        raise ValueError("Prozess-IDs müssen eindeutig sein.")
    for process in PROCESSES:
        validate_process(process, module_ids)
    return [asdict(process) for process in PROCESSES]
