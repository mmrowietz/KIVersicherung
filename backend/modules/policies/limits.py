"""Vertragsgrenzen der jeweils verwendeten Produktversion."""
from ..products.catalog import product_version


def rule_for(product, version):
    rules = product_version(product, version).acceptance_rules
    return {"line": rules.line_id, "maximum": rules.max_active_contracts, "ruleset": rules.version}


def peak_overlap(intervals, start, end=None):
    """Ermittelt die höchste gleichzeitige Anzahl im beantragten Zeitraum."""
    events = []
    for left, right in intervals:
        left = max(left, start)
        if (end is not None and left >= end) or (right is not None and right <= left):
            continue
        events.append((left, 1))
        if right is not None and (end is None or right < end):
            events.append((right, -1))
    count = peak = 0
    for _, delta in sorted(events):
        count += delta
        peak = max(peak, count)
    return peak
