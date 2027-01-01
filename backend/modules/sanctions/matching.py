"""Namensabgleich mit einer Sanktionsliste. Die Regel sucht lieber zu viel: Ob ein Treffer stimmt, entscheidet immer eine Person.

Ein Name passt, wenn jeder Bestandteil des kürzeren Namens im längeren vorkommt, mindestens zwei. Schreibweise, Reihenfolge, Umlaute, Rechtsform, ein Tippfehler
je längerem Bestandteil und abgekürzte Vornamen spielen keine Rolle. Ein abweichendes Geburtsdatum schließt nichts aus, es wird nur gezeigt.
"""
import re
import unicodedata
from collections import defaultdict

RULESET = "sanktionsabgleich-demo-v1"
FUZZY_LENGTH = 5
RULES = {"exact": "gleicher Name", "similar": "ähnliche Schreibweise", "partial": "Teil des Namens"}
_IGNORED = {"und", "and", "von", "der", "de", "dr", "prof", "herr", "frau", "gmbh", "mbh", "ag", "kg", "kgaa", "ohg", "gbr", "ug", "eg", "ev", "se", "co", "ltd", "llc", "inc", "sa", "sarl", "srl",
            "bv", "plc", "ooo"}


def tokens(name):
    text = unicodedata.normalize("NFKD", (name or "").casefold())
    text = "".join(char for char in text if not unicodedata.combining(char))
    for long, short in (("ae", "a"), ("oe", "o"), ("ue", "u")):  # „Mueller“ und „Müller“ sind derselbe Name.
        text = text.replace(long, short)
    found = re.findall(r"\w+", re.sub(r"['’`]", "", text))
    return tuple(part for part in found if part not in _IGNORED) or tuple(found)


def _near(first, second):
    """Höchstens ein Zeichen fehlt, ist zu viel, anders oder mit dem Nachbarn vertauscht."""
    if abs(len(first) - len(second)) > 1 or min(len(first), len(second)) < FUZZY_LENGTH:
        return False
    at = next((n for n, (a, b) in enumerate(zip(first, second)) if a != b), min(len(first), len(second)))
    left, right = first[at:], second[at:]
    return left[1:] == right or left == right[1:] or left[1:] == right[1:] or (left[:2] == right[:2][::-1] and left[2:] == right[2:])


def _pair(short, long):
    """Ordnet jeden Bestandteil genau einem anderen zu und nennt die schwächste Art der Übereinstimmung."""
    rest, rule, full = list(long), "exact", 0
    for part in sorted(short, key=len, reverse=True):
        for test, found in ((lambda other: other == part, "exact"), (lambda other: _near(part, other), "similar"),
                            (lambda other: min(len(part), len(other)) == 1 and part[0] == other[0], "similar")):
            match = next((other for other in rest if test(other)), None)
            if match is not None:
                rest.remove(match)
                full += min(len(part), len(match)) > 1
                rule = found if rule == "exact" else rule
                break
        else:
            return None
    return rule if full else None


def compare(first, second):
    """Art der Übereinstimmung zweier zerlegter Namen, sonst ``None``."""
    if not first or not second:
        return None
    if "".join(first) == "".join(second):
        return "exact"
    short, long = sorted((first, second), key=len)
    if len(short) < 2 and len(short) != len(long):
        return None
    rule = _pair(short, long)
    return rule if rule is None or len(short) == len(long) else "partial"


def _variants(part):
    yield part
    if len(part) >= FUZZY_LENGTH:
        for n in range(len(part)):
            yield part[:n] + part[n + 1:]


class Index:
    """Findet Kandidaten über gemeinsame Bestandteile, damit nicht jeder Kunde mit jedem Eintrag verglichen wird."""

    def __init__(self, entries):
        self._names, self._by_part = [], defaultdict(set)
        for entry in entries:
            for name in entry["names"]:
                parts = tokens(name)
                if parts:
                    number = len(self._names)
                    self._names.append((entry, name, parts))
                    for key in {variant for part in parts for variant in _variants(part)} | {"".join(parts)}:
                        self._by_part[key].add(number)

    def search(self, name):
        """Je Listeneintrag die beste Übereinstimmung: ``(Eintrag, Name auf der Liste, Regel)``."""
        parts, best = tokens(name), {}
        keys = {variant for part in parts for variant in _variants(part)} | {"".join(parts)}
        for number in sorted(set().union(*(self._by_part.get(key, ()) for key in keys))):
            entry, listed, other = self._names[number]
            rule = compare(parts, other)
            if rule and (entry["id"] not in best or list(RULES).index(rule) < list(RULES).index(best[entry["id"]][2])):
                best[entry["id"]] = entry, listed, rule
        return list(best.values())
