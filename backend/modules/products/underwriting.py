"""Deklarative, versionierte Annahme- und Ablehnungsregeln."""
from dataclasses import dataclass

FIELDS = {"age": int, "children": int, "family": str, "postal_code": str}
OPERATORS = ("eq", "gte", "gt", "lte", "lt")


@dataclass(frozen=True)
class DecisionRule:
    id: str
    field: str
    operator: str
    value: str | int
    outcome: str
    reason: str

    def __post_init__(self):
        if not self.id or not self.reason or self.field not in FIELDS or self.operator not in OPERATORS:
            raise ValueError("Ungültige Annahmeregel.")
        if type(self.value) is not FIELDS[self.field] or self.outcome not in ("accepted", "rejected"):
            raise ValueError("Ungültiger Regelwert oder Ausgang.")
        if self.operator != "eq" and type(self.value) is not int:
            raise ValueError("Geordnete Vergleiche benötigen Ganzzahlen.")

    def matches(self, inputs):
        value = inputs.get(self.field)
        if type(value) is not type(self.value):
            return False
        if self.operator == "eq":
            return value == self.value
        if self.operator == "gte":
            return value >= self.value
        if self.operator == "gt":
            return value > self.value
        if self.operator == "lte":
            return value <= self.value
        return value < self.value


@dataclass(frozen=True)
class AcceptanceRules:
    version: str
    line_id: str
    max_active_contracts: int
    rules: tuple[DecisionRule, ...]
    default_outcome: str
    default_reason: str

    def __post_init__(self):
        if not self.version or not self.line_id or type(self.max_active_contracts) is not int or self.max_active_contracts < 1:
            raise ValueError("Regelversion, Sparte und Vertragsgrenze werden benötigt.")
        if not self.rules or len({r.id for r in self.rules}) != len(self.rules):
            raise ValueError("Eindeutige Prüfregeln werden benötigt.")
        if {r.outcome for r in self.rules} | {self.default_outcome} != {"accepted", "rejected"}:
            raise ValueError("Annahme und Ablehnung müssen definiert sein.")
        if self.default_outcome not in ("accepted", "rejected") or not self.default_reason:
            raise ValueError("Eine begründete Standardentscheidung wird benötigt.")

    def evaluate(self, inputs):
        checks = []
        for rule in self.rules:
            matched = rule.matches(inputs)
            checks.append({"rule_id": rule.id, "matched": matched})
            if matched:
                return rule.outcome, rule.reason, checks
        return self.default_outcome, self.default_reason, checks
