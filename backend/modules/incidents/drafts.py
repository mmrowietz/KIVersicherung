"""Entwürfe der Meldungen mit den Pflichtangaben. Was die App nicht weiß, ist markiert und wird von einer Person ergänzt.

Inhalte: Art. 1 bis 4 der Delegierten Verordnung (EU) 2025/301 und Art. 33 Abs. 3 DSGVO.
"""
from datetime import datetime

from . import rules
from .journal import RULE
from ...database.clock import BUSINESS_ZONE

MISSING = "[bitte ergänzen]"


def moment_text(stamp):
    return datetime.fromisoformat(stamp).astimezone(BUSINESS_ZONE).strftime("%d.%m.%Y, %H:%M Uhr") if stamp else MISSING


def _list(items):
    return "; ".join(items) or MISSING


def _common(item, label):
    return [("Art der Meldung", label), ("Unternehmen mit LEI", MISSING), ("Ansprechpersonen mit Telefon und E-Mail", MISSING), ("Währung", "EUR"),
            ("Interne Kennung", item["number"])]


def _criteria(item):
    return _list([rules.CRITERIA[code][0] for code in item["assessments"][-1]["criteria"]])


def _measures(item):
    return _list([entry["text"] for entry in item["measures"]])


def _reference(item):
    return next((entry["reference"] for entry in reversed(item["submissions"]) if entry["report"] == rules.INITIAL and entry["reference"]), MISSING)


def _initial(item, officer):
    countries = "countries" in item["assessments"][-1]["criteria"]
    return [("Bekannt geworden am", moment_text(item["known_at"])), ("Als schwerwiegend eingestuft am", moment_text(rules.classified_at(item["assessments"]))),
            ("Beschreibung", item["description"]), ("Erfüllte Merkmale", _criteria(item)),
            ("Betroffene Mitgliedstaaten", MISSING if countries else "Deutschland"),
            ("Erkannt durch", "Automatische Überwachung der Anmeldungen" if item["recorded_by"] == RULE else "Meldung einer Person"),
            ("Ursprung, soweit bekannt", MISSING), ("Notfallplan ausgelöst", MISSING)]


def _intermediate(item, officer):
    return [("Zeichen der Behörde", _reference(item)), ("Eingetreten am", moment_text(item["occurred_at"])), ("Regelbetrieb wieder ab", MISSING),
            ("Ausmaß der erfüllten Merkmale", f"{_criteria(item)} {MISSING}"), ("Art des Vorfalls", MISSING), ("Bedrohungen und Vorgehen der Angreifer", MISSING),
            ("Betroffene Aufgaben und Geschäftsprozesse", MISSING), ("Betroffene Systeme", MISSING),
            ("Auswirkung auf finanzielle Interessen von Kunden", "Ja, Kunden sind betroffen" if rules.CUSTOMER_FINANCES in item["assessments"][-1]["criteria"] else "Nein"),
            ("Meldungen an andere Behörden", "Datenschutzaufsicht" if any(entry["report"] == rules.DATA_BREACH for entry in item["submissions"]) else "Keine"),
            ("Vorläufige Maßnahmen", _measures(item)), ("Spuren des Angriffs", MISSING)]


def _final(item, officer):
    return [("Zeichen der Behörde", _reference(item)), ("Grundursache", MISSING), ("Vorfall behoben am", MISSING), ("Grundursache beseitigt am", MISSING),
            ("Maßnahmen zur Behebung", _measures(item)), ("Direkte und indirekte Kosten, Erstattungen", MISSING), ("Wiederkehrender Vorfall", MISSING)]


def _reclassification(item, officer):
    return [("Zeichen der Behörde", _reference(item)), ("Herabgestuft am", moment_text(item["assessments"][-1]["recorded_at"])), ("Begründung", item["assessments"][-1]["reason"])]


def _data_breach(item, officer):
    return [("Bekannt geworden am", moment_text(item["known_at"])), ("Art der Verletzung", item["description"]), ("Kategorien und ungefähre Zahl betroffener Personen", MISSING),
            ("Kategorien und ungefähre Zahl betroffener Datensätze", MISSING), ("Datenschutzbeauftragte Person mit Kontaktdaten", f"{officer} {MISSING}" if officer else MISSING),
            ("Wahrscheinliche Folgen", f"{rules.RISKS[item['assessments'][-1]['risk']]}. {MISSING}"), ("Ergriffene und geplante Maßnahmen", _measures(item))]


_PARTS = {rules.INITIAL: _initial, rules.INTERMEDIATE: _intermediate, rules.FINAL: _final, rules.RECLASSIFICATION: _reclassification, rules.DATA_BREACH: _data_breach}


def draft(item, report, officer):
    """Text der Meldung zum Bearbeiten. ``officer`` ist die datenschutzbeauftragte Person oder ``None``."""
    label = rules.REPORTS[report][0]
    parts = ([("Art der Meldung", label), ("Interne Kennung", item["number"])] if report == rules.DATA_BREACH else _common(item, label)) + _PARTS[report](item, officer)
    return "\n".join(f"{title}: {text}" for title, text in parts)
