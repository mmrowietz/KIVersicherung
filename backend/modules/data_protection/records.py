"""Verzeichnis der Verarbeitungen, Löschplan und Entwurf der Folgenabschätzung aus den Katalogen."""
from .activities import ACTIVITIES
from ..customers.privacy import inventory
from ..oversight.register import PROCESSES
from ..governance.register import MISSING
from ...database.specifications.areas import AREAS, table_places


CONTROLLER = "KIVersicherung (Demo). Anschrift und Handelsregister trägt der Betreiber vor echtem Betrieb ein."
MEASURES = ("Rollen und Rechte mit zweiter Freigabe", "Zweiter Faktor für Mitarbeitende und sensible Aktionen der Kunden", "Tägliche Sicherung mit Probe",
            "Historisierte, unveränderliche Einträge", "Löschlauf mit Sperren und Obergrenze")


def register(events):
    """``events`` sind Paare aus Kennung und Kategorie des Vorgangskatalogs."""
    areas = {area.id: area for area in AREAS}
    places = table_places()
    personal = {table.name: table.label for table in inventory.TABLES if table.personal}
    result = []
    for activity in ACTIVITIES:
        area = areas[activity.area]
        result.append({"area": area.id, "title": area.name, "purpose": activity.purpose, "basis": activity.basis, "persons": list(activity.persons),
                       "recipients": activity.recipients, "retention": activity.retention, "provision": activity.provision, "automatic": activity.automatic,
                       "datasets": list(area.datasets), "tables": sorted(name for name, (found, _) in places.items() if found == area.id and name in personal),
                       "data": sorted({personal[name] for name, (found, _) in places.items() if found == area.id and name in personal}),
                       "events": sorted(code for code, category in events if category in activity.categories)})
    return result


def deciding():
    return [process for process in PROCESSES.values() if process.decides]


def assessment_draft():
    parts = ["Datenschutz-Folgenabschätzung für alle Abläufe, die ohne Person über Rechte oder Geld entscheiden (Art. 35 Abs. 7 DSGVO).",
             "Entwurf aus dem Verzeichnis der Abläufe. Jede markierte Stelle ist vor der Bestätigung zu ergänzen.", ""]
    for process in deciding():
        parts.append(f"## {process.title} ({process.code})\nZweck: {process.purpose}\nGrundlagen: {process.provisions}\nBei Anhalten: {process.held}")
    parts.append("## Notwendigkeit und Verhältnismäßigkeit\nDie Regeln nutzen nur Angaben, die auch eine Person für die Entscheidung bräuchte. " + MISSING)
    parts.append(f"## Risiken für die betroffenen Personen\n{MISSING}")
    parts.append(f"## Maßnahmen\nAnhalten je Ablauf, Stichproben, Begründung und Einspruch sowie Löschfristen sind umgesetzt. {MISSING}")
    return "\n\n".join(parts)
