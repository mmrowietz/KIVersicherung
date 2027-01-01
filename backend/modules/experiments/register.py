"""Prüfung der Eingaben zum Register, abgeleiteter Status und feste Regeln."""
import re
from dataclasses import dataclass
from datetime import timedelta

from . import elements, statistics

METRICS = {"interaction": "Element benutzt", "customer_message": "Nachricht im Postfach geschrieben", "dispute_filing": "Einspruch eingelegt"}
STATES = {"draft": "Entwurf", "approved": "Freigegeben", "running": "Läuft", "ended": "Beendet", "shut_down": "Abgeschaltet"}
FINDINGS = {"effect": "Unterschied belegt", "no_effect": "Kein Unterschied belegt", "too_small": "Zu wenige Kunden für eine Aussage", "uneven": "Aufteilung fehlerhaft, nicht auswertbar"}
KINDS = {"view": "Stelle angezeigt", "start": "Eingabe begonnen", "click": "Angeklickt", "submit": "Abgeschickt", "abort": "Eingabe abgebrochen"}
_VISIT = re.compile(r"[0-9a-f]{32}")


@dataclass(frozen=True)
class Rules:
    version: str
    shortest_days: int
    longest_days: int
    keep_days: int       # Einzelne Zuweisungen und Ereignisse nach dem Ende
    events_per_day: int  # Je Kunde und Experiment, schützt vor überlangen Protokollen
    batch: int


RULES = Rules("experiment-demo-v1", shortest_days=7, longest_days=365, keep_days=365, events_per_day=200, batch=20)


def _fields(data, required, optional=()):
    if not isinstance(data, dict) or not set(required) <= set(data) <= set(required) | set(optional):
        raise ValueError("Bitte alle Felder und keine unbekannten angeben.")
    return data


def text(value, label, length):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > length:
        raise ValueError(f"{label} wird als Text mit höchstens {length} Zeichen benötigt.")
    return value.strip()


def _metric(value):
    if not isinstance(value, str) or value not in METRICS:
        raise ValueError("Bitte eine bekannte Kennzahl wählen.")
    return value


def _share(value, label):
    if type(value) not in (int, float) or not 0.1 <= value <= 99.9:
        raise ValueError(f"{label} wird als Prozentwert von 0,1 bis 99,9 benötigt.")
    return round(value / 100, 6)


def experiment(data, released):
    """Alles, was vor dem Start feststeht. Die nötige Gruppengröße folgt aus den erwarteten Anteilen."""
    data = _fields(data, ("title", "hypothesis", "element", "primary_metric", "secondary_metrics", "usual_share", "relevant_share", "days", "stop_rule"))
    elements.require_allowed(data["element"], released)
    secondary = data["secondary_metrics"]
    if not isinstance(secondary, list) or [_metric(item) for item in secondary] != list(dict.fromkeys(secondary)):
        raise ValueError("Nebenkennzahlen werden als Liste ohne Wiederholung benötigt.")
    primary = _metric(data["primary_metric"])
    if primary in secondary:
        raise ValueError("Die Hauptkennzahl ist nicht zugleich Nebenkennzahl.")
    usual, relevant = _share(data["usual_share"], "Der übliche Anteil"), _share(data["relevant_share"], "Der bedeutsame Anteil")
    if usual == relevant:
        raise ValueError("Üblicher und bedeutsamer Anteil müssen sich unterscheiden.")
    if type(data["days"]) is not int or not RULES.shortest_days <= data["days"] <= RULES.longest_days:
        raise ValueError(f"Die Laufzeit beträgt {RULES.shortest_days} bis {RULES.longest_days} Tage.")
    variants = elements.VARIANTS[data["element"]]
    return {"title": text(data["title"], "Ein Titel", 120), "hypothesis": text(data["hypothesis"], "Eine Hypothese", 1000), "element": data["element"],
            "standard": elements.STANDARD, "variants": [variant.code for variant in variants], "primary_metric": primary, "secondary_metrics": secondary,
            "usual_share": usual, "relevant_share": relevant, "min_group": statistics.needed_group(usual, relevant, len(variants) - 1),
            "days": data["days"], "stop_rule": text(data["stop_rule"], "Eine Abbruchregel", 1000)}


def approval(data, legal):
    """Die Rolle ``legal`` hält zusätzlich Rechtsgrundlage, Abwägung und Folgenabschätzung fest."""
    data = _fields(data, ("reason", "assessment") if legal else ("reason",))
    return {"reason": text(data["reason"], "Eine Begründung", 1000), "assessment": text(data["assessment"], "Eine Abwägung mit Folgenabschätzung", 4000) if legal else None}


def require_second_approval(former, actor, legal):
    if any(item["actor"] == actor for item in former):
        raise ValueError("Die zweite Freigabe gibt eine andere Person.")
    if former and not legal and not any(item["legal"] for item in former):
        raise ValueError("Eine der beiden Freigaben gibt eine Person mit der Rolle legal.")


def state(entries, today):
    """Status aus dem Protokoll. Ist die Laufzeit um, gilt das Experiment auch vor dem Eintrag des Tageslaufs als beendet."""
    kinds = [item["kind"] for item in entries]
    if "shutdown" in kinds:
        return "shut_down"
    if "start" in kinds:
        return "ended" if "end" in kinds or today > next(item["until"] for item in entries if item["kind"] == "start") else "running"
    return "approved" if kinds.count("approval") == 2 else "draft"


def last_day(first, days):
    return (first + timedelta(days=days - 1)).isoformat()


def observations(data):
    data = _fields(data, ("visit", "events"))
    if not isinstance(data["visit"], str) or not _VISIT.fullmatch(data["visit"]):
        raise ValueError("Der Seitenbesuch ist unbekannt.")
    if not isinstance(data["events"], list) or not 1 <= len(data["events"]) <= RULES.batch:
        raise ValueError(f"Bitte 1 bis {RULES.batch} Ereignisse angeben.")
    for item in data["events"]:
        _fields(item, ("element", "variant", "kind"))
        if not all(isinstance(value, str) for value in item.values()) or item["element"] not in elements.VARIANTS or item["kind"] not in KINDS \
                or item["variant"] not in {variant.code for variant in elements.VARIANTS[item["element"]]}:
            raise ValueError("Unbekanntes Element, unbekannte Variante oder unbekanntes Ereignis.")
    return data


# Testarten (E42): Innerhalb einer freigegebenen Art startet eine Regel Experimente ohne eigene Freigabe.

@dataclass(frozen=True)
class StartRules:
    version: str
    abort_group: int  # Je Gruppe nötig, bevor die Abbruchregel greift


START_RULES = StartRules("experiment-start-v1", abort_group=100)
RULE_ACTOR = "Testregel"


def kind(data, released):
    """Art von Tests: welche Elemente, wie lange, welche Kennzahlen und wann die Regel abbricht. Elemente mit Rechten starten nie von selbst."""
    data = _fields(data, ("title", "elements", "max_days", "metrics", "abort_points", "stop_rule", "reason", "assessment"))
    chosen = data["elements"]
    if not isinstance(chosen, list) or not chosen or chosen != list(dict.fromkeys(chosen)):
        raise ValueError("Bitte mindestens eine Stelle ohne Wiederholung wählen.")
    if any(elements.require_allowed(item, released) != "open" for item in chosen):
        raise ValueError("Stellen mit Rechten des Kunden brauchen je Experiment zwei Freigaben.")
    metrics = data["metrics"]
    if not isinstance(metrics, list) or not metrics or [_metric(item) for item in metrics] != list(dict.fromkeys(metrics)):
        raise ValueError("Bitte mindestens eine Kennzahl ohne Wiederholung wählen.")
    if type(data["max_days"]) is not int or not RULES.shortest_days <= data["max_days"] <= RULES.longest_days:
        raise ValueError(f"Die längste Laufzeit beträgt {RULES.shortest_days} bis {RULES.longest_days} Tage.")
    if type(data["abort_points"]) is not int or not 1 <= data["abort_points"] <= 50:
        raise ValueError("Die Abbruchschwelle beträgt 1 bis 50 Prozentpunkte.")
    return {"title": text(data["title"], "Ein Titel", 120), "elements": chosen, "max_days": data["max_days"], "metrics": metrics, "abort_points": data["abort_points"],
            "stop_rule": text(data["stop_rule"], "Eine Abbruchregel", 1000), "reason": text(data["reason"], "Eine Begründung", 1000),
            "assessment": text(data["assessment"], "Eine Abwägung mit Folgenabschätzung", 4000)}


def fits(item, approved, stage):
    """Gründe, aus denen ein Experiment nicht in diese Art passt. Leer heißt: Die Regel darf starten."""
    checks = (("Die Stelle gehört nicht zur Art.", item["element"] in approved["elements"]), ("An der Stelle geht es um Rechte des Kunden.", stage == "open"),
              ("Die Laufzeit ist länger.", item["days"] <= approved["max_days"]),
              ("Es werden weitere Daten ausgewertet.", {item["primary_metric"], *item["secondary_metrics"]} <= set(approved["metrics"])),
              ("Die Abbruchregel weicht ab.", item["stop_rule"] == approved["stop_rule"]))
    return [reason for reason, holds in checks if not holds]


def harmful(groups, standard, points, minimum=START_RULES.abort_group):
    """Variante mit deutlich mehr abgebrochenen Eingaben als der Standard. ``groups``: je Variante ``(zugeteilt, abgebrochen)``."""
    size, aborted = groups.get(standard, (0, 0))
    if size < minimum:
        return None
    return next((code for code, (n, a) in groups.items() if code != standard and n >= minimum and (a / n - aborted / size) * 100 > points), None)
