"""Erkennt zitierte Vorschriften der beobachteten Rechtsakte in Entscheidungen.

Zwei Wege: Normangaben der Quelle (vom Gericht oder Amt erfasst) und Zitate im Text wie ``§ 28 Abs. 2 VVG``.
Zugeordnet wird nur, wenn der Rechtsakt beim Zitat steht. Zweifel an der Fassung bleiben als Grund am Treffer.
"""
import re
from dataclasses import dataclass

from .register import ACTS

VERSION = "zitate-v3"  # Nach einer Änderung der Regeln werden gespeicherte Entscheidungen neu ausgewertet.
MAX_RANGE = 40
MAX_PARAGRAPH = 12  # Eine höhere Zahl mit Buchstaben ist nach „§ 19 Abs. 2, 28a“ kein Absatz mehr.

REASONS = {
    "old": "Zitiert eine bestimmte, meist frühere Fassung.",
    "foreign": "Kann ein gleichnamiges ausländisches Gesetz meinen.",
    "before": "Die Entscheidung ist älter als das geltende Gesetz.",
}


@dataclass(frozen=True)
class Citation:
    act_id: str
    key: str  # Wie bei den Vorschriften, etwa ``p28`` oder ``art22``
    label: str
    origin: str  # ``source`` oder ``text``
    position: int | None = None  # Abschnitt der Entscheidung
    unclear: str = ""


_NUMBER = r"\d+(?:(?!f\.)[a-z](?!\w)| [a-e](?![\w.]))?"
_SUB = (r"(?:Abs(?:atz|ätze|\.)?|S(?:atz|ätze|\.)|N(?:rn?\.?|ummern?)|Buchst(?:aben?|\.)?|lit\.|Halbs(?:atz|\.)|HS|Alt(?:ernative|\.)?|Var\.|Fall|"
        r"Unterabs(?:atz|\.)?|UAbs\.?) ?(?:\d+[a-z]?|[IVX]+|[a-z]{1,2})\)?(?!\w)")
_INTRO = r"§§?|Art(?:\.|ikeln?|ikels)"
_JOIN = (r" ?(?:,|/|–|-) ?| (?:und|oder|sowie|bis|bzw\.|beziehungsweise|i\. ?V\. ?m\.|iVm|in Verbindung mit) ")

_START = re.compile(rf"(?<![\w§])({_INTRO}) ?(?=\d)")
_INTRO_AT, _NUMBER_AT, _SUB_AT, _JOIN_AT = (re.compile(pattern) for pattern in (rf"({_INTRO}) ?(?=\d)", _NUMBER, _SUB, _JOIN))
_FOLLOWING_AT = re.compile(r" ?ff?\.?(?!\w)")
_ACT_AT = re.compile(r" ?\(?(?:de[rs] )?(?:" + "|".join(f"(?P<{item.id.replace('-', '_')}>{item.cited_as})" for item in ACTS.values()) + r")(?![\w/-]|\.\d)")
_BY_GROUP = {item.id.replace("-", "_"): item for item in ACTS.values()}
_NEW_AT = re.compile(r"\)? ?[,(]? ?(?:n\. ?F\.|nF\b)")
# Die besitzergreifenden Zeichen (?+) verhindern, dass die Ausnahme für die heutige Fassung beim Zurückgehen umgangen wird.
_TODAY = r"(?!ab |seit |derzeit|heut|aktuell|jetzt|nunmehr|geltenden|neuen)"
_OLD_AT = re.compile(r"\)? ?[,(]? ?(?:a\. ?F\.|aF\b|F\.: ?\d|alter Fassung|(?:idF|i\. ?d\. ?F\.) ?+(?:(?:der|seiner|ihrer) )?+" + _TODAY +
                     r"|in (?:(?:der|seiner|ihrer) )?+" + _TODAY + r"(?:[^.;§]|(?<=\d)\.){0,70}?Fassung)")


def _plain(text):
    """Gleich lange Fassung ohne geschützte Leerzeichen und Trennstriche."""
    return re.sub(r"\s", " ", text).replace("\u2011", "-")


def _number(text):
    return int(re.match(r"\d+", text)[0])


def _read(text, start):
    """Liest eine Aufzählung ab ``§`` bis zum Rechtsakt. Ohne Rechtsakt am Ende gibt es kein Ergebnis."""
    intro = _INTRO_AT.match(text, start)
    refs, plural, symbol, position, has_sub = [], intro[1] in ("§§", "Artikeln"), "§" in intro[1], intro.end(), False
    found = _NUMBER_AT.match(text, position)
    refs.append([found[0], position, found.end()])
    position = found.end()
    while True:
        if found := _SUB_AT.match(text, position + (text[position:position + 1] == " ")):
            position, has_sub = found.end(), True
            refs[-1][2] = position
            continue
        if found := _ACT_AT.match(text, position):
            item = _BY_GROUP[found.lastgroup]
            return (refs, item, found.end()) if symbol == (item.source == "gii") else None
        if found := _FOLLOWING_AT.match(text, position):
            position = refs[-1][2] = found.end()
            continue
        join = _JOIN_AT.match(text, position)
        if not join:
            return None
        position = join.end()
        if intro := _INTRO_AT.match(text, position):
            if ("§" in intro[1]) != symbol:
                return None
            position, plural, has_sub = intro.end(), intro[1] in ("§§", "Artikeln"), False
        elif found := _SUB_AT.match(text, position):
            position = refs[-1][2] = found.end()
            has_sub = True
            continue
        found = _NUMBER_AT.match(text, position)
        if not found:
            letter = re.compile(r"[a-z]{1,2}\)?(?!\w)").match(text, position) if has_sub else None  # „Buchst. a und c“
            if not letter:
                return None
            position = refs[-1][2] = letter.end()
            continue
        # „§ 28 Abs. 2 und 3“ und „§ 23 Abs. 1a bis 1c“ nennen Absätze, „§§ 19 Abs. 2, 28“ den nächsten Paragraphen.
        if not intro and has_sub and not (plural and _number(found[0]) > _number(refs[-1][0]) or found[0][-1].isalpha() and _number(found[0]) > MAX_PARAGRAPH):
            position = refs[-1][2] = found.end()
            continue
        if join[0].strip() in ("bis", "-", "–") and found[0].isdigit() and refs[-1][0].isdigit():
            first, last = int(refs[-1][0]), int(found[0])
            if first < last <= first + MAX_RANGE:
                refs += [[str(number), position, found.end()] for number in range(first + 1, last)]
        refs.append([found[0], position, found.end()])
        position, has_sub = found.end(), False


def _doubt(item, decided_on, old, new=False, foreign=False):
    return "old" if old else "foreign" if foreign and item.source == "gii" else "before" if item.since and decided_on < item.since and not new else ""


def in_text(text, decided_on, position=None, foreign=False):
    """Zitate in einem Abschnitt. Jede Vorschrift erscheint je Zweifel einmal."""
    plain, result, end = _plain(text), {}, 0
    for start in _START.finditer(plain):
        if start.start() < end:
            continue
        found = _read(plain, start.start())
        if not found:
            continue
        refs, item, end = found
        old, new = _OLD_AT.match(plain, end), _NEW_AT.match(plain, end)
        doubt, prefix, sign = _doubt(item, decided_on, old, new, foreign), "p" if item.source == "gii" else "art", "§" if item.source == "gii" else "Art."
        for number, begin, stop in refs:
            compact = number.replace(" ", "")
            if item.sections and not any(first <= _number(compact) <= last for first, last in item.sections):
                continue
            label = f"{sign} {plain[begin:stop].strip()} {item.abbreviation}"
            result.setdefault((item.id, prefix + compact, doubt), Citation(item.id, prefix + compact, label, "text", position, doubt))
    return list(result.values())


# „Articles 40 to 49 and Article 93 of Directive 2009/138/EC“, „l’article 4, paragraphe 2, sous a), de la directive 93/13“
_PART = r"(?: ?\((?:\d+[a-z]?|[a-z]{1,4})\)|,? (?:paragraph(?:es|e|s)?\b|points?|sous|sub-?paragraph|premier alinéa|second alinéa)(?: (?:\(?\d+\)?|\(?[a-z]{1,2}\)))?)"
_PLACE = rf"\d+(?:er\b|[a-z]\b)?{_PART}*(?:,? (?:and|or|et|ou) \((?:\d+[a-z]?|[a-z]{{1,4}})\))*"
_AND = r",? (?:and|or|to|et|ou|à)(?: (?:in )?(?:of )?(?:l[’'])?[Aa]rticles?)? |, (?:(?:l[’'])?[Aa]rticles? )?"
_ABROAD = re.compile(rf"(?<!\w)[Aa]rticles? (?P<places>{_PLACE}(?:(?:{_AND}){_PLACE})*),? (?:of (?:the )?|de la |du )?(?:"
                     + "|".join(f"(?P<{item.id.replace('-', '_')}>{item.cited_abroad})" for item in ACTS.values() if item.cited_abroad) + r")(?![\w-]|/\d)")


def in_foreign_text(text, position=None):
    """Artikel beobachteter EU-Rechtsakte in englischen und französischen Texten. Deutsche Gesetze werden dort nicht zugeordnet."""
    result = {}
    for found in _ABROAD.finditer(_plain(text)):
        item, last, end = _BY_GROUP[found.lastgroup], None, 0
        places = found["places"]
        for place in re.finditer(_PLACE, places):
            number = re.match(r"\d+(?:(?!er\b)[a-z]\b)?", place[0])[0]
            numbers = [number]
            if last and re.fullmatch(r",? (?:to|à) .*|,? (?:to|à) ", places[end:place.start()]) and number.isdigit() and last < int(number) <= last + MAX_RANGE:
                numbers = [str(value) for value in range(last + 1, int(number) + 1)]
            last, end = int(number) if number.isdigit() else None, place.end()
            for value in numbers:
                label = f"Art. {place[0].strip() if value == number else value} {item.abbreviation}"
                result.setdefault((item.id, value), Citation(item.id, "art" + value, label, "text", position))
    return list(result.values())


_CATALOGUE = {item.catalogue: item for item in ACTS.values()}
_CELEX = {item.base_celex: item for item in ACTS.values() if item.source == "eu"}
_PLACES = {"P": "Abs.", "PT": "Nr.", "SNT": "Satz", "L": "Buchst."}


def from_source(name, label, as_of, decided_on):
    """Normangabe der Quelle: Abkürzung und ``§ 28 Abs 2`` oder EU-Kennung und Fundstelle wie ``A22P1``."""
    if name in _CELEX:
        item, found = _CELEX[name], re.match(r"(?:A|\{AR\|[^}]*\} ?)0*(\d+)(.*)", label)
        if found:
            places = re.findall(r"(PT|SNT|P|L)0*(\d+|[A-Z](?![A-Z]*\d))", found[2])
            detail = "".join(f" {'Unterabs.' if kind == 'L' and value.isdigit() else _PLACES[kind]} {value.lower()}" for kind, value in places)
            return Citation(item.id, "art" + found[1], f"Art. {found[1]}{detail} {item.abbreviation}", "source")
        return Citation(item.id, "anx", f"Anhang {item.abbreviation}", "source") if re.match(r"N(?:PT|\d|$)", label) else None
    item = _CATALOGUE.get(re.sub(r" \d{4}$", "", name)) or _CATALOGUE.get(name)
    found = re.match(r"(§§?|Art) ?(\d+[a-z]?(?![a-eg-z]))", re.sub(r"(\d)ff?\b", r"\1 ff", label))
    if not item or not found or ("§" in found[1]) != (item.source == "gii"):
        return None
    if item.sections and not any(first <= _number(found[2]) <= last for first, last in item.sections):
        return None
    doubt = _doubt(item, decided_on, bool(re.search(r"\baF\b", label)) or bool(as_of))
    return Citation(item.id, ("p" if item.source == "gii" else "art") + found[2], f"{label} {item.abbreviation}", "source", None, doubt)


def _foreign(court, passages):
    """Der Gerichtshof der EU übersetzt auch Gesetze anderer Staaten, etwa das slowakische Bürgerliche Gesetzbuch."""
    return court in ("EuGH", "EuG") and not any("(Deutschland)" in text for _, text in passages)


def analyse(court, decided_on, norms, passages, language="de"):
    """Alle Zitate einer Entscheidung. ``norms`` sind Name, Angabe und Fassungsdatum, ``passages`` Stelle und Text."""
    foreign = _foreign(court, passages)
    given = {}
    for name, label, as_of in norms:
        found = from_source(name, label, as_of, decided_on)
        if found:
            given.setdefault((found.act_id, found.key, found.unclear), found)
    if language != "de":
        return list(given.values()) + [item for position, text in passages for item in in_foreign_text(text, position)]
    return list(given.values()) + [item for position, text in passages for item in in_text(text, decided_on, position, foreign)]
