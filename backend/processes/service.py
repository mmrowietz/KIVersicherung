"""Prüfung und Ausführung einzelner Prozessschritte."""

from collections.abc import Callable, Mapping
from typing import Any

from .types import Process, Step


def validate_process(process: Process, module_ids: set[str]) -> None:
    if not process.id or not process.steps:
        raise ValueError("Ein Prozess benötigt eine ID und mindestens einen Schritt.")
    steps = {step.id: step for step in process.steps}
    if len(steps) != len(process.steps) or "" in steps:
        raise ValueError("Schritt-IDs müssen eindeutig und ausgefüllt sein.")
    for step in process.steps:
        if not step.modules or not set(step.modules) <= module_ids:
            raise ValueError(f"Unbekannte oder fehlende Module in {step.id}.")
        if not set(step.depends_on) <= steps.keys():
            raise ValueError(f"Unbekannte Voraussetzung in {step.id}.")

    visited: set[str] = set()
    visiting: set[str] = set()

    def visit(step_id: str) -> None:
        if step_id in visiting:
            raise ValueError("Zyklische Prozessabhängigkeit.")
        if step_id in visited:
            return
        visiting.add(step_id)
        for dependency in steps[step_id].depends_on:
            visit(dependency)
        visiting.remove(step_id)
        visited.add(step_id)

    for step_id in steps:
        visit(step_id)


def run_step(
    process: Process,
    step_id: str,
    completed: frozenset[str],
    handlers: Mapping[str, Callable[[Step, Any], Any]],
    context: Any,
) -> tuple[frozenset[str], Any]:
    """Ruft eine bereitgestellte Behandlung auf. Transaktionen verwaltet der Aufrufer."""
    steps = {step.id: step for step in process.steps}
    if not completed <= steps.keys():
        raise ValueError("Unbekannte abgeschlossene Schritte.")
    if any(not set(steps[item].depends_on) <= completed for item in completed):
        raise ValueError("Abgeschlossene Schritte haben offene Voraussetzungen.")
    if step_id not in steps or step_id in completed:
        raise ValueError("Schritt ist unbekannt oder bereits abgeschlossen.")
    step = steps[step_id]
    if not set(step.depends_on) <= completed:
        raise ValueError("Voraussetzungen des Schritts sind noch offen.")
    if step_id not in handlers:
        raise ValueError("Keine Behandlung für diesen Schritt vorhanden.")
    result = handlers[step_id](step, context)
    return completed | {step_id}, result
