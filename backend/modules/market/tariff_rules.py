"""Feste Regeln, die Tarifnamen und Leistungen auf einer Produktseite erkennen. Das Ergebnis ist ein Vorschlag, keine Angabe."""
import re
from dataclasses import dataclass
from html.parser import HTMLParser

from .page_text import _AMOUNT, _WORDS, amounts, decode
from .topics import TOPICS

VERSION = "tariferkennung-v1"


@dataclass(frozen=True)
class Adoption:
    """Übernahme ohne Bestätigung (E43): erst nach genug geprüften Vorschlägen mit wenigen Fehlern."""
    version: str
    reviewed: int        # Von Personen entschiedene Vorschläge
    error_percent: int
    sample_every: int    # Jeder so vielte Vorschlag bleibt bei der Person, damit die Quote gemessen bleibt


ADOPTION = Adoption("tarifuebernahme-v1", reviewed=200, error_percent=2, sample_every=20)
ACTOR = "Tarifregel"
BASES = {"table": "Vergleichstabelle", "cards": "Tarife nebeneinander", "heading": "Überschrift"}
MAX_TARIFFS, MAX_NAME, MAX_EXCERPT = 20, 60, 300
_SKIPPED = {"script", "style", "noscript", "template", "title"}
_BREAKS = {"address", "article", "aside", "br", "button", "dd", "div", "dl", "dt", "figure", "footer", "form", "header", "hr", "li", "main", "nav", "ol", "p", "section", "ul",
           "h1", "h2", "h3", "h4", "h5", "h6", "table", "option"}
_HEADINGS = {f"h{level}": level for level in range(1, 7)}
_HIDDEN = re.compile("[\u00ad\u200b\u200c\u200d\ufeff]")
_BASIC = ("property", "injury", "financial")
_GENERIC = re.compile(r"(leistung|vorteil|jetzt|mehr\b|unser|ihre?\b|alle\b|empf[eo]hl|beliebt|top-?seller|testsieger|bestseller|ab\b|monat|jähr|preis|beitr[aä]g|online|angebot|berechn|"
                      r"beantrag|vergleich|überblick|übersicht|detail|highlight|info|was\b|wie\b|warum|wann|häufig|fragen|kontakt|download|dokument|service|neu$|gut$|sehr gut|weiter|"
                      r"tarif(e|en|vergleich|rechner|wechsel|merkmale?|übersicht|details)?$|tarife?\b.*(rechner|berechn|vergleich|wechsel|überblick|übersicht|finden|wählen))", re.IGNORECASE)
_TYPICAL = re.compile(r"\b(basis|basic|komfort|comfort|premium|classic|klassik|plus|exklusiv|exclusive|kompakt|smart|standard|optimal|einfach|top|best|start|balance|"
                      r"prestige|platin|gold|silber|bronze|vario|tarif|xl|xxl)\b", re.IGNORECASE)
_NAMED = re.compile(r"(?:Tarif|Unser Tarif|Der Tarif)[: ]+[„\"]?([A-ZÄÖÜ0-9][\w+.&/ -]{0,40}?)[“\"]?|([A-ZÄÖÜ][\w+]{1,30})-Tarif")
_UNCLEAR = ("optional", "aufpreis", "zubuch", "zuwähl", "zuschlag", "baustein", "selbstb", "teilweise", "beitrag", "monat", "jährlich", "wählbar", "auf anfrage")
_YES = {"ja", "✓", "✔", "☑", "✅", "√", "enthalten", "versichert", "mitversichert", "inklusive", "inkl", "haken", "häkchen", "check", "checkmark", "yes"}
_NO = {"nein", "–", "-", "—", "✗", "✘", "✕", "✖", "❌", "×", "nicht versichert", "nicht enthalten", "nicht mitversichert", "kreuz", "no"}
_FILLER = {"bis", "zu", "zur", "max", "maximal", "je", "pro", "schaden", "schadenfall", "versicherungsfall", "pauschal", "in", "höhe", "von", "der", "versicherungssumme", "deckungssumme"}


def _clean(text):
    return " ".join(_HIDDEN.sub("", text).split())


class _Cell:
    def __init__(self):
        self.pieces, self._parts = [], []

    def add(self, text):
        self._parts.append(text)

    def close(self):
        text = _clean("".join(self._parts))
        self._parts = []
        if text:
            self.pieces.append(text)

    @property
    def text(self):
        return " ".join(self.pieces)


def _span(attrs, name, most):
    value = attrs.get(name) or ""
    return min(max(int(value), 1), most) if value.isascii() and value.isdigit() and len(value) < 5 else 1


class _Table:
    """Raster aus Zeilen und Spalten. Verbundene Zellen stehen an jeder Stelle, die sie bedecken."""

    def __init__(self):
        self.rows, self.cell, self._waiting = [], None, {}

    def row(self):
        self.end()
        if len(self.rows) < 400:
            self.rows.append({})
        for column, (cell, left) in list(self._waiting.items()):
            self.rows[-1][column] = cell
            self._waiting[column] = (cell, left - 1)
            if left <= 1:
                del self._waiting[column]

    def start(self, attrs):
        self.end()
        if not self.rows:
            self.row()
        self.cell, column, below = _Cell(), 0, _span(attrs, "rowspan", 50) - 1
        while column in self.rows[-1]:
            column += 1
        for place in range(column, column + _span(attrs, "colspan", 20)):
            self.rows[-1][place] = self.cell
            if below:
                self._waiting[place] = (self.cell, below)

    def end(self):
        if self.cell:
            self.cell.close()
            self.cell = None

    def grid(self):
        self.end()
        width = max((max(row) + 1 for row in self.rows if row), default=0)
        empty = _Cell()
        return [[row.get(column, empty) for column in range(width)] for row in self.rows if row]


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.blocks = [], []  # Blöcke: (Ebene der Überschrift oder 0, Text)
        self._open, self._block, self._level, self._skip, self._drawing, self._title = [], _Cell(), 0, 0, 0, False

    def _close(self):
        self._block.close()
        self.blocks += [(self._level, text) for text in self._block.pieces]
        self._block = _Cell()

    def _target(self):
        return self._open[-1].cell if self._open and self._open[-1].cell else self._block

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "svg":
            self._drawing += 1
        if self._drawing:
            self._title = tag == "title"
            self._target().add(f" {attrs.get('aria-label') or ''} ")
            return
        if tag in _SKIPPED:
            self._skip += 1
            return
        if tag == "table":
            self._close()
            self._open.append(_Table())
        elif self._open and tag == "tr":
            self._open[-1].row()
        elif self._open and tag in ("td", "th"):
            self._open[-1].start(attrs)
        elif tag in _BREAKS:
            if self._target() is self._block:
                self._close()
                self._level = _HEADINGS.get(tag, 0 if tag in _HEADINGS or not self._level else self._level)
            else:
                self._target().close()
        if tag == "img" or tag not in ("table", "tr", "td", "th") and attrs.get("aria-label") and self._target() is not self._block:
            self._target().add(f" {attrs.get('alt' if tag == 'img' else 'aria-label') or ''} ")

    def handle_endtag(self, tag):
        if self._drawing:
            self._title = False
            self._drawing -= tag == "svg"
        elif tag in _SKIPPED:
            self._skip = max(0, self._skip - 1)
        elif tag == "table" and self._open:
            self.tables.append(self._open.pop().grid())
        elif self._open and tag in ("td", "th", "tr"):
            self._open[-1].end()
        elif tag in _BREAKS:
            if self._target() is self._block:
                self._close()
                if tag in _HEADINGS:
                    self._level = 0
            else:
                self._target().close()

    def handle_data(self, data):
        if self._title or not self._drawing and not self._skip:
            self._target().add(data)

    def finish(self):
        self.close()
        while self._open:
            self.tables.append(self._open.pop().grid())
        self._close()
        return self


def topics_of(label):
    """Vergleichsthemen einer Zeile. Ein besonderer Fall geht den allgemeinen Schadenarten vor."""
    text = label.lower()
    if "selbstb" in text:
        return []
    found = {topic for topic, words in _WORDS.items() if any(word in text for word in words)}
    if "schlüssel" in text:
        found = found - {"private_key", "work_key"} | ({"work_key"} if "beruf" in text or "dienst" in text else set())
        if "work_key" not in found or "privat" in text:
            found.add("private_key")
    found |= {topic for topic, sign in (("injury", "personen-"), ("property", "sach-")) if sign in text and "financial" in found}
    if found - set(_BASIC):
        found -= set(_BASIC)
    return [topic for topic in TOPICS if topic in found]


def verdict(text):
    """Zustand und Grenze einer Zelle. Alles nicht Eindeutige ist „nicht bekannt“."""
    lowered = re.sub(r"\*+|[¹²³]|\b\d\)", " ", text.lower()).strip(" .!")
    if lowered in _NO:
        return "not_insured", None
    rest = _AMOUNT.sub(" ", lowered)
    words = [word for word in re.split(r"[\s.,;:()/]+", rest) if word]
    if any(sign in lowered for sign in _UNCLEAR) or any(character.isdigit() for character in rest) or not set(words) <= _YES | _FILLER:
        return "unknown", None
    found = amounts(lowered)
    if not found and not set(words) & (_YES | {"versicherungssumme", "deckungssumme"}):
        return "unknown", None
    return "insured", found[0] if len(found) == 1 else None


def name_of(pieces):
    """Erstes Textstück, das ein Tarifname sein kann."""
    for piece in pieces:
        name = re.sub(r"^Tarif[: ]+(?=\S)", "", piece).strip(" *:„“\"")
        if (0 < len(name) <= MAX_NAME and len(name.split()) <= 5 and re.search(r"[^\W\d_]", name) and "?" not in name and not _GENERIC.match(name)
                and not amounts(name) and "€" not in name and not topics_of(name) and verdict(name)[0] == "unknown"):
            return name
    return None


def _merge(known, new):
    """Zwei Zeilen zum selben Thema: Widersprüche ergeben „nicht bekannt“."""
    if known is None or known["state"] == new["state"] and known["limit"] == new["limit"]:
        return known or new
    same = known["state"] == new["state"]
    return known | {"state": known["state"] if same else "unknown", "limit": None, "text": f"{known['text']} / {new['text']}"[:MAX_EXCERPT]}


def _from_table(grid):
    for start, header in enumerate(grid[:3]):
        names = {}
        for column, cell in enumerate(header[1:], 1):
            name = cell is not header[0] and name_of(cell.pieces)
            if name and name.casefold() not in {known.casefold() for known in names.values()}:
                names[column] = name
        rows = [(row, topics_of(row[0].text)) for row in grid[start + 1:]]
        rows = [(row, topics) for row, topics in rows if topics and any(row[column] is not row[0] for column in names)]
        if len(names) < 2 or len(rows) < 2:
            continue
        result = []
        for column, name in names.items():
            benefits = {}
            for row, topics in rows:
                if row[column] is row[0]:
                    continue
                state, limit = verdict(row[column].text)
                entry = {"state": state, "limit": limit, "location": f"Vergleichstabelle, Zeile „{row[0].text[:120]}“", "text": row[column].text[:MAX_EXCERPT]}
                for topic in topics:
                    benefits[topic] = _merge(benefits.get(topic), entry)
            result.append({"name": name, "basis": "table", "excerpt": " | ".join(names.values())[:MAX_EXCERPT], "benefits": benefits})
        return result
    return []


def _tables(page):
    found = []
    for grid in page.tables:
        found += _from_table(grid) or _from_table([list(row) for row in zip(*grid)])
    return found


def _cards(page):
    """Gleichrangige Überschriften hintereinander, jede mit einer Textstelle zu einem Vergleichsthema."""
    groups, group = [], []
    for place, (level, text) in enumerate(page.blocks):
        if not level:
            continue
        end = next((later for later in range(place + 1, len(page.blocks)) if 0 < page.blocks[later][0] <= level), len(page.blocks))
        body = [words for _, words in page.blocks[place + 1:end]]
        name = name_of([text])
        fits = level > 1 and name and len(name.split()) <= 4 and any(topics_of(words) for words in body)
        if group and level < group[0][0] or level == (group[0][0] if group else level) and not fits:
            groups.append(group)
            group = []
        if fits and (not group or level == group[0][0]):
            group.append((level, name, next(words for words in body if topics_of(words))))
    found = []
    for group in [*groups, group]:
        if len(group) >= 2 and any(_TYPICAL.search(name) for _, name, _ in group):
            found += [{"name": name, "basis": "cards", "excerpt": f"{name}: {words}"[:MAX_EXCERPT], "benefits": {}} for _, name, words in group]
    return found


def _headings(page):
    found = []
    for level, text in page.blocks:
        match = _NAMED.fullmatch(text) if level else None
        name = match and name_of([match[1] or match[2]])
        if name and not _GENERIC.match(text):
            found.append({"name": name, "basis": "heading", "excerpt": text[:MAX_EXCERPT], "benefits": {}})
    return found


def tariffs(content):
    """Tarife einer HTML-Seite. Die sicherste Art der Fundstelle zählt, eine Tabelle vor Überschriften."""
    page = _Page()
    try:
        page.feed(decode(content))
        page = page.finish()
    except AssertionError:  # Stark beschädigtes HTML
        return []
    found = {}
    for item in _tables(page) or _cards(page) or _headings(page):
        found.setdefault(item["name"].casefold(), item)
    return list(found.values())[:MAX_TARIFFS]
