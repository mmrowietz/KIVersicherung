"""Hilfen für Tests rund um die Aufsicht über automatische Abläufe."""
from contextlib import closing

from backend.database import applications as store
from backend.modules.oversight import journal


def approve(adjustment_id, *persons):
    """Beschluss einer Beitragsanpassung durch zwei Personen der Geschäftsleitung."""
    for person in persons or ("bernd", "carla"):
        result = store.approve_adjustment(adjustment_id, person)
    return result


def release(code, ruleset):
    """Gibt eine Regelversion frei, die nur ein Test verwendet."""
    with closing(store.open_store()) as db, db:
        journal.insert(db, "automation_releases", {"process": code, "ruleset": ruleset, "origin": "person", "test": "Test", "impact": "Test",
                                                   **journal.entry("tester", "2020-01-01T00:00:00+00:00")})
