"""Merkmalskatalog: Angaben, an denen sich entscheidet, ob eine Leistung einen Schaden deckt.

Eigene Leistungen, Schäden und Marktprodukte verwenden dieselben Schlüssel. Ein Schlüssel oder Wert wird nie umgedeutet
und nie wiederverwendet. Neue kommen hinzu und erhöhen die Version.
"""
from dataclasses import dataclass

VERSION = "deckungsmerkmale-v1"


@dataclass(frozen=True)
class Feature:
    key: str
    label: str
    values: tuple[tuple[str, str], ...]


_YES_NO = (("yes", "Ja"), ("no", "Nein"))

FEATURES = {feature.key: feature for feature in (
    Feature("damage_type", "Art des Schadens", (("property", "Sache beschädigt oder zerstört"), ("injury", "Mensch verletzt oder getötet"),
                                                 ("financial", "Reiner Vermögensschaden"), ("loss", "Sache verloren"))),
    Feature("object", "Betroffene Sache", (("third_party", "Fremde Sache"), ("rented_room", "Gemietete Räume"), ("borrowed", "Geliehene oder gemietete bewegliche Sache"),
                                            ("private_key", "Schlüssel aus privatem Anlass"), ("work_key", "Beruflich überlassener Schlüssel"), ("own", "Eigene Sache"))),
    Feature("activity", "Anlass", (("private", "Privat"), ("favour", "Unentgeltliche Gefälligkeit"), ("professional", "Beruf, Gewerbe oder Amt"))),
    Feature("causer", "Verursacher", (("insured", "Versicherte Person"), ("young_child", "Mitversichertes Kind, das für den Schaden nicht verantwortlich ist"),
                                       ("other", "Andere Person"))),
    Feature("claimant", "Geschädigter", (("third_party", "Dritter"), ("household", "Person im selben Haushalt oder mitversicherte Person"), ("insured", "Versicherte Person selbst"))),
    Feature("intent", "Vorsatz", _YES_NO),
    Feature("vehicle", "Gebrauch eines versicherungspflichtigen Fahrzeugs", _YES_NO),
    Feature("wear", "Abnutzung oder Verschleiß", _YES_NO),
    Feature("place", "Ort", (("germany", "Deutschland"), ("europe", "Übriges Europa"), ("world", "Außerhalb Europas"))),
    Feature("enforceable_title", "Rechtskräftiger Titel, Vollstreckung erfolglos", _YES_NO),
)}


@dataclass(frozen=True)
class Condition:
    """Das Merkmal hat einen dieser Werte."""
    feature: str
    values: tuple[str, ...]

    def __post_init__(self):
        feature = FEATURES.get(self.feature)
        if feature is None:
            raise ValueError(f"Das Merkmal {self.feature} steht nicht im Merkmalskatalog.")
        if not self.values or len(set(self.values)) != len(self.values) or not set(self.values) <= set(dict(feature.values)):
            raise ValueError(f"Für das Merkmal {self.feature} werden eindeutige Werte aus dem Katalog benötigt.")

    def describe(self):
        feature = FEATURES[self.feature]
        labels = dict(feature.values)
        return {"feature": self.feature, "label": feature.label, "values": [{"code": value, "label": labels[value]} for value in self.values]}


@dataclass(frozen=True)
class Exclusion:
    """Nicht versichert, wenn alle Bedingungen zutreffen. ``except_for`` nennt Leistungen, für die ein allgemeiner Ausschluss nicht gilt."""
    id: str
    text: str
    when: tuple[Condition, ...]
    except_for: tuple[str, ...] = ()

    def __post_init__(self):
        if not self.id or not self.text or not self.when:
            raise ValueError("Ein Ausschluss benötigt Kennung, Text und mindestens ein Merkmal.")

    def describe(self):
        return {"id": self.id, "text": self.text, "when": [condition.describe() for condition in self.when], "except_for": list(self.except_for)}


def require_unique(conditions):
    if len({condition.feature for condition in conditions}) != len(conditions):
        raise ValueError("Je Leistung oder Ausschluss steht ein Merkmal nur einmal.")
