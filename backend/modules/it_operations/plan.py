"""Entwurf des Notfallplans aus dem Systemverzeichnis. Was nur das Unternehmen weiß, bleibt als Lücke stehen und muss vor der Vorlage ergänzt sein."""
from . import rules
from ..governance.register import MISSING


def draft(systems, place, backup):
    databases = ", ".join(item["file"] for item in systems["databases"] if item["present"]) or "noch keine"
    used = ", ".join(item["title"] for item in systems["providers"] if item["used"]) or "keine"
    last = f"Letzte Sicherung: {backup['folder']}. Letzte Probe: {'bestanden' if backup['test'] and backup['test']['outcome'] == 'passed' else 'nicht bestanden oder noch offen'}." if backup else "Es gibt noch keine Sicherung."
    return "\n\n".join((
        f"1. Auslöser und Leitung\nDer Plan gilt, wenn ein wichtiger Dienst länger als 2 Stunden ausfällt, Daten verloren gehen oder ein Angriff erkannt ist. Es leitet: {MISSING}. Vertretung: {MISSING}. Jeder Fall wird sofort unter „Vorfälle“ erfasst. Dort stehen Meldefristen und Entwürfe.",
        f"2. Ziele\nLängster Ausfall je Dienst: Portal und Schadenmeldung {MISSING}, Zahlungen {MISSING}. Höchstens verlorene Daten: ein Tag, weil täglich gesichert wird.",
        f"3. Systeme\nDatenbanken: {databases}. Dazu der Ordner anhaenge. Dienstleister im Einsatz: {used}.",
        f"4. Sicherungen\nTäglich, {rules.KEEP_DAYS} Tage aufbewahrt. Alle {rules.TEST_DAYS} Tage wird eine zur Probe wiederhergestellt. {last} Ort: {place['label']}.",
        "5. Wiederherstellen\na) Server anhalten und den beschädigten Ordner unverändert aufheben.\nb) Sicherungen anzeigen: python3 -m backend.jobs.backups list\nc) In einen neuen Ordner wiederherstellen: python3 -m backend.jobs.backups restore NAME ORDNER\n"
        "d) Server mit KIV_DATA_DIR=ORDNER starten, Anmeldung und einen Vertrag prüfen.\ne) Löschungen seit der Sicherung wiederholen und fehlende Eingänge aus Briefen, E-Mails und Kontoauszügen nachtragen.",
        f"6. Ersatzbetrieb\nSchäden, Widerrufe und Kündigungen werden so lange angenommen über: {MISSING}. Der Eingang wird mit Datum notiert.",
        f"7. Kommunikation\nMitarbeitende: {MISSING}. Kunden: Hinweis auf der Startseite und Schreiben aus „Vorfälle“. Behörden: nach den Fristen unter „Vorfälle“.",
        f"8. Übung\nDer Plan wird mindestens jährlich geübt. Nächste Übung: {MISSING}. Ergebnisse fließen in die nächste Vorlage ein."))
