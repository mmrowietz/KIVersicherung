"""Technische Modulansicht mit Verweisen auf den Prozesskatalog."""
from ..processes.catalog import process_catalog
from .profiles import PROFILES
from .registry import MODULES


def module_catalog():
    processes = process_catalog()
    result = []
    for module in MODULES:
        usage = []
        for process in processes:
            steps = [{"id": step["id"], "title": step["title"]} for step in process["steps"]
                     if module["id"] in step["modules"]]
            if steps:
                usage.append({"id": process["id"], "title": process["title"], "steps": steps})
        result.append({**module, **PROFILES[module["id"]], "processes": usage})
    return result
