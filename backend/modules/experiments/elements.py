"""Schutzstufen aus dem Elementkatalog der Webapp und die umgesetzten Varianten je Stelle."""
import hashlib
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

STANDARD = "standard"
_SOURCE = Path(__file__).resolve().parents[3] / "webapp" / "shared" / "elements.mjs"


@dataclass(frozen=True)
class Variant:
    code: str
    label: str
    keeps_standard: bool = True  # Der heutige Weg bleibt vollständig und mindestens so sichtbar


# Eine Variante ist erst wählbar, wenn das Portal sie darstellen kann, siehe webapp/shared/experiments.mjs.
VARIANTS = {
    "portal.mailbox.new_form": (Variant(STANDARD, "Formular unter den Nachrichten"), Variant("first", "Formular über den Nachrichten")),
    "portal.dispute.file_button": (Variant(STANDARD, "Link „Einspruch einlegen“ an der Entscheidung"),
                                   Variant("button", "Link und zusätzlicher Knopf „Einspruch erheben“ an der Entscheidung")),
}


@cache
def catalogue():
    """Version, Prüfsumme und Schutzstufe je Element. Die Datei der Webapp ist die einzige Quelle."""
    text = _SOURCE.read_text(encoding="utf-8")
    entries = {key: (stage, label) for key, stage, label in re.findall(r"^  \['([\w.]+)', '(fixed|rights|open)', '([^']+)'\],$", text, re.M)}
    version = re.search(r"VERSION = '([\w-]+)'", text)
    if version is None or not set(VARIANTS) <= set(entries):
        raise ValueError("Der Elementkatalog ist unvollständig.")
    digest = hashlib.sha256("\n".join(f"{key}|{stage}" for key, (stage, _) in sorted(entries.items())).encode()).hexdigest()
    return {"version": version[1], "checksum": digest, "elements": entries}


def require_allowed(element, released):
    """Ohne Freigabe der Schutzliste gilt jedes Element als ``fixed``."""
    if not isinstance(element, str) or element not in catalogue()["elements"]:
        raise ValueError("Dieses Element steht nicht im Elementkatalog.")
    if not released:
        raise ValueError("Die Schutzstufen sind nicht freigegeben. Bis dahin sind an keinem Element Varianten erlaubt.")
    stage = catalogue()["elements"][element][0]
    if stage == "fixed":
        raise ValueError("Zu diesem Element sind keine Varianten erlaubt.")
    if element not in VARIANTS:
        raise ValueError("Für dieses Element gibt es noch keine umgesetzte Variante.")
    if stage == "rights" and not all(variant.keeps_standard for variant in VARIANTS[element]):
        raise ValueError("An diesem Element muss jede Variante den heutigen Weg enthalten.")
    return stage
