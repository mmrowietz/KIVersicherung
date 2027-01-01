"""Fallbestand je Anwendung: feste Prüffälle und die Fälle übernommener Läufe „Modelle prüfen Modelle“ (E65).

Der Name des Bestands nennt jeden übernommenen Lauf. Ändert er sich, gelten Messungen und Freigaben der Anwendung nicht mehr. Eine neue
Anwendung braucht einen Eintrag in ``AREAS`` oder ``FIXED``, ohne ihn arbeitet kein Modell für sie.
"""
from dataclasses import dataclass
from typing import Callable

from ..database import cross_test_store
from ..modules.ai import cross_test
from ..modules.ai.measurement import Basis
from ..modules.claims import analysis, analysis_cases
from ..modules.customers import triage, triage_cases
from ..modules.disputes import letter_cases, letters
from ..modules.law_compliance_reporting.legal import agent, generated_cases, model_cases
from .models import own_server

AREAS = {"legal-review": "review", "legal-interpretation": "interpretation"}  # Auch mit erzeugten Fällen
FIXED = {analysis.EXTRACTION: (analysis_cases.EXTRACTIONS, Basis(analysis.RULESET, analysis_cases.VERSION)),
         analysis.COVERAGE: (analysis_cases.ASSESSMENTS, Basis(analysis.RULESET, analysis_cases.VERSION)),
         triage.APPLICATION: (triage_cases.MESSAGES, Basis(triage.AI_RULESET, triage_cases.VERSION)),
         letters.APPLICATION: (letter_cases.LETTERS, Basis(letters.AI_RULESET, letter_cases.VERSION))}  # Nur mit festen Fällen, je mit ihrer Grundlage
APPLICATIONS = (*AREAS, *FIXED)


@dataclass(frozen=True)
class Case:
    id: str
    expected: str
    careful: bool
    unchecked: bool  # Der Wahrheitswert stammt nur von einem Modell.
    request: object
    read: Callable


def family(model):
    """Familie eines eingerichteten Modells (E58)."""
    return cross_test.family(model.path, model.name, model.path not in own_server.PLACES)


def basis(application):
    """Heutige Grundlage der Messungen, ``None`` ohne Prüffälle."""
    if application in FIXED:
        return FIXED[application][1]
    if application not in AREAS:
        return None
    runs, changes = cross_test_store.adopted_runs(AREAS[application])
    name = "+".join((model_cases.VERSION, *(f"lauf-{run}" for run in runs)))
    return Basis(agent.RULESET, f"{name}, Stand {changes}" if changes else name)  # Auch ein zurückgezogener Lauf ergibt einen neuen Stand, keine alte Freigabe lebt wieder auf.


def cases(application, model=None):
    """Alle Fälle der Anwendung, mit ``model`` ohne die erzeugten Fälle seiner eigenen Familie (E57)."""
    if application in FIXED:
        return [Case(case.id, case.expected, case.careful, False, *case.question()) for case in FIXED[application][0]]
    area = AREAS[application]
    found = [Case(name, expected, careful, False, request, read) for name, expected, careful, request, read in model_cases.questions(area)]
    own = model and family(model)
    for item in cross_test_store.adopted_cases(area):
        if item["family"] != own:
            found.append(Case(f"lauf-{item['run_id']}-fall-{item['id']}", item["expected"], item["careful"], item["unchecked"], *generated_cases.question(area, item["content"])))
    return found
