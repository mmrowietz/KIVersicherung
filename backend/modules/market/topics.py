"""Vergleichsthemen: feste Fälle aus dem gemeinsamen Merkmalskatalog.

Eigene Tarife beantworten einen Fall mit ihrer Deckungsregel, Marktprodukte mit der erfassten Angabe ihrer Quelle.
"""
from dataclasses import dataclass

from ..claims import coverage
from ..products.coverage_features import FEATURES

VERSION = "marktthemen-v1"
STATES = {"insured": "Versichert", "not_insured": "Nicht versichert", "unknown": "Nicht bekannt"}
_USUAL = {"damage_type": "property", "object": "third_party", "activity": "private", "causer": "insured", "claimant": "third_party",
          "intent": "no", "vehicle": "no", "wear": "no", "place": "germany", "enforceable_title": "no"}


@dataclass(frozen=True)
class Topic:
    key: str
    label: str
    differs: tuple[tuple[str, str], ...] = ()

    def __post_init__(self):
        for feature, value in self.differs:
            if value not in dict(FEATURES[feature].values):
                raise ValueError("Ein Vergleichsthema verwendet nur Werte des Merkmalskatalogs.")

    @property
    def facts(self):
        return _USUAL | dict(self.differs)


TOPICS = {topic.key: topic for topic in (
    Topic("property", "Schaden an einer fremden Sache"),
    Topic("injury", "Verletzung eines Menschen", (("damage_type", "injury"),)),
    Topic("financial", "Reiner Vermögensschaden", (("damage_type", "financial"),)),
    Topic("rented_room", "Schaden an gemieteten Räumen", (("object", "rented_room"),)),
    Topic("borrowed", "Schaden an geliehenen oder gemieteten Sachen", (("object", "borrowed"),)),
    Topic("favour", "Schaden bei unentgeltlicher Hilfe", (("activity", "favour"),)),
    Topic("private_key", "Verlust eines privaten fremden Schlüssels", (("damage_type", "loss"), ("object", "private_key"))),
    Topic("work_key", "Verlust eines beruflichen Schlüssels", (("damage_type", "loss"), ("object", "work_key"), ("activity", "professional"))),
    Topic("young_child", "Schaden durch ein kleines Kind", (("causer", "young_child"),)),
    Topic("bad_debt", "Verursacher kann einen Schaden an Ihnen nicht bezahlen", (("causer", "other"), ("claimant", "insured"), ("enforceable_title", "yes"))),
    Topic("abroad", "Schaden außerhalb Europas", (("place", "world"),)),
)}


def own_answers(version):
    """Antwort eines eigenen Tarifs je Thema. Tarife ohne Merkmale lassen sich nicht vergleichen."""
    if not coverage.is_detailed(version):
        return None
    result = {}
    for topic in TOPICS.values():
        covering = coverage.covering(version, topic.facts)
        first = covering[0] if covering else None
        result[topic.key] = {"state": "insured" if first else "not_insured", "coverages": [item.title for item in covering],
                             "limit": first and first.limit is not None and str(first.limit) or None,
                             "deductible": first and first.deductible is not None and str(first.deductible) or None, "currency": version.premium_model.currency}
    return result
