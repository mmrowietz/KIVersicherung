"""Datenbankverträge zur Beschreibung und Prüfung von Prozessdefinitionen."""
from dataclasses import dataclass

OPERATIONS = {"read", "append", "revise", "project"}
STATES = {"implemented", "partial", "planned"}
TRANSACTIONS = {"read_only", "atomic", "separate", "planned"}


@dataclass(frozen=True)
class DataSet:
    id: str
    tables: tuple[str, ...]
    history: str
    description: str
    planned: bool = False


@dataclass(frozen=True)
class Access:
    data: str
    operation: str

    def __post_init__(self):
        if not self.data or self.operation not in OPERATIONS:
            raise ValueError("Ungültiger Datenzugriff.")


@dataclass(frozen=True)
class StepSpec:
    id: str
    state: str
    transaction: str
    scope: str
    accesses: tuple[Access, ...]
    rules: tuple[str, ...] = ()
    events: tuple[str, ...] = ()

    def __post_init__(self):
        if not self.id or self.state not in STATES or self.transaction not in TRANSACTIONS or not self.scope:
            raise ValueError("Ungültige Schritt-Spezifikation.")
        if len(set(self.accesses)) != len(self.accesses):
            raise ValueError("Doppelter Datenzugriff.")


@dataclass(frozen=True)
class WorkflowSpec:
    id: str
    version: str
    steps: tuple[StepSpec, ...]
    catalogued: bool = True

    def __post_init__(self):
        if not self.id or not self.version or not self.steps or len({s.id for s in self.steps}) != len(self.steps):
            raise ValueError("Ungültige Prozess-Datenbankspezifikation.")


def step(id, state, transaction, scope, *, reads=(), appends=(), revises=(), projects=(), rules=(), events=()):
    accesses = tuple(Access(data, operation) for operation, items in (
        ("read", reads), ("append", appends), ("revise", revises), ("project", projects)
    ) for data in items)
    return StepSpec(id, state, transaction, scope, accesses, rules, events)
