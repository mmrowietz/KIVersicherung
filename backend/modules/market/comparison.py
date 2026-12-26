"""Eigene Tarife und feste Auswahlwerte für den Leistungsvergleich."""
from ..products.catalog import VERSIONS
from .models import DECISIONS, KINDS, MAX_PER_DAY, MIN_INTERVAL, ROBOTS, TERMS
from .lines import LINES
from .providers import FOUND
from .register_file import ACCESS
from .models import PAGE_KINDS
from .topics import STATES, TOPICS, VERSION, own_answers


def describe():
    own = [{"product": version.product.name, "version": version.version, "values": answers}
           for version in VERSIONS.values() if (answers := own_answers(version)) is not None]
    return {"topics": [{"key": topic.key, "label": topic.label} for topic in TOPICS.values()], "topics_version": VERSION, "states": STATES, "own": own,
            "options": {"kinds": KINDS, "robots": ROBOTS, "terms": TERMS, "decisions": DECISIONS, "lines": LINES, "found": FOUND, "access": ACCESS, "page_kinds": {kind: KINDS[kind] for kind in PAGE_KINDS}}, "limits": {"max_per_day": MAX_PER_DAY, "min_interval": MIN_INTERVAL}}
