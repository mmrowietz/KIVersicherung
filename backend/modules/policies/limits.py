"""Versionierte fachliche Vertragsgrenzen für die Demo."""
RULESET = "contract-limits-v1"
PRODUCT_LINES = {"phv-demo": "privathaftpflicht"}
LIMITS = {"privathaftpflicht": 1}


def rule_for(product):
    line = PRODUCT_LINES.get(product)
    if line not in LIMITS:
        raise ValueError("Für dieses Produkt fehlt eine Vertragsgrenzenregel.")
    return {"line": line, "maximum": LIMITS[line], "ruleset": RULESET}


def peak_overlap(intervals, start, end=None):
    """Ermittelt die höchste gleichzeitige Anzahl im beantragten Zeitraum."""
    events = []
    for left, right in intervals:
        left = max(left, start)
        if end is not None and left >= end or right is not None and right <= left:
            continue
        events.append((left, 1))
        if right is not None and (end is None or right < end):
            events.append((right, -1))
    count = peak = 0
    for _, delta in sorted(events):  # Enden zählen vor Starts am selben Tag.
        count += delta
        peak = max(peak, count)
    return peak
