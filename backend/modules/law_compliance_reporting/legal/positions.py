"""Zerlegung von Aufsichtspositionen: Seiten und PDF-Texte von BaFin, EIOPA, Datenschutzkonferenz und EDSA, Übernahmetabelle der BaFin.

Der Wortlaut bleibt in der Sprache der Quelle. Status und Datum stammen aus Angaben der Quelle, sonst bleiben sie offen.
"""
import hashlib
import io
import json
import re
import zipfile
import zlib
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from html import unescape
from html.parser import HTMLParser
from xml.etree import ElementTree

from .formats import MAX_XML, FormatError

VERSION = "aufsicht-v1"

# Dokumentart: Bezeichnung und Stufe der Verbindlichkeit
KINDS = {
    "circular": ("Rundschreiben", "practice"),
    "interpretation": ("Auslegungsentscheidung", "practice"),
    "notice": ("Merkblatt", "guidance"),
    "supervisory_notice": ("Aufsichtsmitteilung", "guidance"),
    "guideline": ("Leitlinie", "comply_or_explain"),
    "recommendation": ("Empfehlung", "comply_or_explain"),
    "supervisory_statement": ("Aufsichtliche Stellungnahme", "guidance"),
    "opinion": ("Stellungnahme", "guidance"),
    "consultation": ("Konsultation", "guidance"),
    "dsk_decision": ("Beschluss der Datenschutzkonferenz", "practice"),
    "dsk_guide": ("Orientierungshilfe", "practice"),
    "dsk_paper": ("Kurzpapier", "guidance"),
    "dsk_notice": ("Anwendungshinweis", "guidance"),
    "edpb_guideline": ("Leitlinie des EDSA", "practice"),
    "edpb_recommendation": ("Empfehlung des EDSA", "practice"),
    "edpb_opinion": ("Stellungnahme des EDSA", "practice"),
}
STATUS = ("draft", "published", "repealed")
_MONTHS = {name: number for number, names in enumerate((
    ("january", "januar"), ("february", "februar"), ("march", "märz"), ("april",), ("may", "mai"), ("june", "juni"), ("july", "juli"), ("august",),
    ("september",), ("october", "oktober"), ("november",), ("december", "dezember")), 1) for name in names}
_REPEALED = re.compile(r"\b(?:aufgehoben|außer Kraft|no longer in force|outdated|repealed|withdrawn)\b", re.I)
# Nur Sätze über das Dokument selbst. „The previous guidelines are repealed“ meint ein anderes.
_SELF_REPEALED = re.compile(r"\b(?:This|These) (?:joint |supervisory )?(?:guidelines?|opinion|statement|recommendations?) (?:has|have|is|are|was|were) "
                            r"(?:been |now )?(?:repealed|withdrawn|no longer (?:in force|applicable))", re.I)


@dataclass(frozen=True)
class Passage:
    section: str
    number: str
    text: str


@dataclass(frozen=True)
class Position:
    kind: str
    reference: str
    title: str
    summary: str
    status: str
    published_on: str
    applicable_from: str  # Leer, wenn die Quelle kein Datum nennt
    language: str
    document_url: str  # Datei mit dem Wortlaut, leer bei Text auf der Seite
    passages: tuple[Passage, ...]

    def __post_init__(self):
        if self.kind not in KINDS or self.status not in STATUS or not self.title or not self.published_on:
            raise FormatError("Art, Titel oder Datum des Dokuments fehlt.")

    @property
    def hash(self):
        return hashlib.sha256(json.dumps(asdict(self), ensure_ascii=False, sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class Page:
    """Angaben einer Seite, bevor der Text einer verlinkten Datei bekannt ist."""
    title: str
    summary: str
    reference: str
    published_on: str
    applicable_from: str
    repealed: bool
    passages: tuple[Passage, ...]
    documents: tuple[tuple[str, str, str], ...]  # Titel, Sprache, Adresse


def _day(text):
    """Datum als ISO, leer wenn keines genannt ist."""
    try:
        if found := re.search(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", text):
            return date(int(found[3]), int(found[2]), int(found[1])).isoformat()
        if (found := re.search(r"\b(\d{1,2})\.? ([A-Za-zä]+) (\d{4})\b", text)) and found[2].lower() in _MONTHS:
            return date(int(found[3]), _MONTHS[found[2].lower()], int(found[1])).isoformat()
    except ValueError:
        pass
    return ""


def _squeeze(text):
    return re.sub(r"\s+", " ", text).strip()


class _Blocks(HTMLParser):
    """Absätze mit ihrem Element, den Klassen aller umgebenden Elemente und den Verweisen."""
    _VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
    _BLOCK = {"address", "article", "aside", "blockquote", "body", "button", "dd", "div", "dl", "dt", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6",
              "header", "li", "main", "nav", "ol", "p", "section", "table", "tbody", "td", "th", "thead", "tr", "ul"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.blocks, self.links, self._text, self._row = [], [], [], [], None

    def handle_starttag(self, tag, attributes):
        given = dict(attributes)
        if tag in self._BLOCK or tag == "br":
            self._flush("\n" if tag == "br" else "")
        if tag == "a":
            self.links.append((given.get("href") or "", given.get("hreflang") or "", self.context, len(self.blocks)))
        if tag not in self._VOID:
            self.stack.append((tag, f"{given.get('class') or ''} #{given.get('id') or ''}"))

    def handle_endtag(self, tag):
        if tag in self._BLOCK:
            self._flush()
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                return

    def handle_data(self, data):
        self._text.append(data)

    @property
    def context(self):
        return " ".join(name for _, name in self.stack)

    def _flush(self, joint=""):
        if joint:
            self._text.append("\0")
            return
        text = "\n".join(filter(None, (_squeeze(line) for line in "".join(self._text).split("\0"))))
        self._text = []
        tags = [tag for tag, _ in self.stack]
        if text and not {"script", "style", "nav", "button", "svg"} & set(tags):
            tag = next((tag for tag in reversed(tags) if tag in self._BLOCK), "")
            self.blocks.append((tag, self.context, text))


def _blocks(content):
    if len(content) > MAX_XML:
        raise FormatError("Die Datei ist zu groß.")
    parser = _Blocks()
    parser.feed(content.decode("utf-8", "replace"))
    parser.close()
    return parser


def _numbered(items):
    """Fortlaufend nummerierte Absätze. ``items`` sind Paare aus Überschrift-Kennzeichen und Text."""
    result, section, number = [], "", 0
    for heading, text in items:
        if heading:
            section = _squeeze(text)
            continue
        found = re.match(r"(\d{1,4})\.?\s+(?=\S)", text)
        if found and int(found[1]) == number + 1:
            number += 1
            result.append(Passage(section, str(number), text[found.end():]))
        elif result and result[-1].section == section:
            result[-1] = Passage(section, result[-1].number, f"{result[-1].text}\n{text}")
        else:
            result.append(Passage(section, "", text))
    return tuple(result)


def bafin_page(content):
    parser = _blocks(content)
    title = next((_squeeze(text) for tag, context, text in parser.blocks if tag == "h1" and "l-article__headline" in context), "")
    intro = [text for _, context, text in parser.blocks if "l-article__text" in context]
    file_number = next((text.split(":", 1)[1].strip() for text in intro if text.startswith("Geschäftszeichen:")), "")
    summary = "\n".join(text for text in intro if not text.startswith("Geschäftszeichen:") and _squeeze(text) != title)
    published = next((day for _, context, text in parser.blocks if "c-topline" in context or "c-docdata" in context for day in [_day(text)] if day), "")
    if not title or not published:
        raise FormatError("Titel oder Datum der Seite fehlt.")
    body = [(re.fullmatch(r"h[2-6]", tag), text) for tag, context, text in parser.blocks
            if "l-article__content" in context and not re.search(r"c-(?:docdata|related|toc|topline)|downloadAndShoppingcartLinks|l-article__toc", context)]
    documents = tuple(dict.fromkeys((title, "de", href) for href, _, context, _ in parser.links if "__blob=publicationFile" in href and ".pdf" in href
                                    and "l-article__content" in context and "c-related" not in context))
    number = re.match(r"(?:Rundschreiben|Merkblatt|Aufsichtsmitteilung)(?: \(VA\))? \d+/\d{4}(?: \([A-Z]+\))?", title)
    return Page(title, summary, " · ".join(filter(None, (number and number[0], file_number))), published, "", bool(_REPEALED.search(f"{title} {summary}")),
                _numbered(body), documents)


def eiopa_page(content):
    parser = _blocks(content)
    title = next((_squeeze(text) for tag, _, text in parser.blocks if tag == "h1"), "")
    published = summary = ""
    details, texts, section = {}, [], ""
    for tag, context, text in parser.blocks:
        if tag == "dt":
            section = text
        elif section and "ecl-description-list__definition" in context:
            details.setdefault(section, text)
        elif tag == "h2":
            section = ""
            texts.append((True, text))
        elif texts and "ecl-file" not in context:
            texts.append((False, text))
    published = _day(details.get("Publication date") or details.get("Opening date") or "")
    if not title or not published:
        raise FormatError("Titel oder Datum der Seite fehlt.")
    wanted, inside = [], False
    for heading, text in texts:
        if heading:
            inside = text in ("Description", "Why we are consulting", "Details")
        elif inside and text != "Description":
            wanted.append(text)
    summary = "\n".join(wanted)
    applicable = re.search(r"\b(?:applicable|apply|applies) (?:from|as of) (\d{1,2} \w+ \d{4})", summary, re.I)
    documents, name = [], ""
    names = [(index, _squeeze(text)) for index, (_, context, text) in enumerate(parser.blocks) if "ecl-file__title" in context]
    for href, language, context, position in parser.links:
        if "/document/download/" in href and "ecl-file" in context:
            name = next((text for index, text in reversed(names) if index < position), "")
            documents.append((name, language or (re.search(r"_([a-z]{2})(?:\?|$)", href) or ("", ""))[1], href))
    if not documents:
        documents = [(title, "en", href) for href, _, _, _ in parser.links if "/document/download/" in href and ".pdf" in href]
    number = eiopa_reference(" ".join([title] + [href for _, _, href in documents[:1]]))
    return Page(title, summary, number, published, _day(applicable[1]) if applicable else "", bool(_REPEALED.search(title) or _SELF_REPEALED.search(summary)),
                (), tuple(dict.fromkeys(documents)))


_REFERENCE = re.compile(r"EIOPA[-_ ]{0,3}(?:(BoS|CP)[-_ ]{0,3})?((?:20)?\d{2})[-_/](\d{2,4})(?:[-_ ]?(Rev\d*))?(?!\d)", re.I)


def eiopa_reference(text):
    found = _REFERENCE.search(text)
    return found[0].replace("_", "-").replace(" ", "") if found else ""


def reference_key(reference):
    """Gleicher Schlüssel für alle Schreibweisen: BoS-14/253 und BoS-14-253. Eine Überarbeitung (Rev) ist ein anderes Dokument."""
    found = _REFERENCE.search(reference)
    return "-".join(filter(None, ("cp" if (found[1] or "").lower() == "cp" else "", found[2][-2:], str(int(found[3])), (found[4] or "").lower()))) if found else ""


_SECONDARY = re.compile(r"feedback|resolution|comments|impact assessment|template|compliance table|explanatory|background|press|annex|factsheet|summary|webinar|slides", re.I)


def main_document(documents):
    """Wichtigste Datei einer Seite. Eine amtliche deutsche Fassung geht vor, sonst Englisch."""
    readable = [item for item in documents if item[1] in ("de", "en")]
    if not readable:
        return None
    first = next((item for item in readable if not _SECONDARY.search(item[0] + " " + item[2])), readable[0])
    return next((item for item in readable if item[1] == "de" and item[0] == first[0] and item[2].split("_")[0] == first[2].split("_")[0]), first)


_FOOTER = re.compile(r"(?:Seite|Page) \d+(?: (?:von|of|/) ?\d+|/\d+)?|\d+(?:/\d+)?|[-–] ?\d+ ?[-–]", re.I)
_HEADING = re.compile(r"(?:Leitlinie|Guideline|Recommendation|Empfehlung) \d+\w?(?: ?[-–:.].*)?|(?:\d+\.)*\d+\.? {1,4}[A-ZÄÖÜ][^.;:]{2,90}|(?:Anhang|Annex|Article|Artikel) ?[IVX\d]*(?: ?[-–:].*)?"
                      r"|[A-ZÄÖÜ][A-ZÄÖÜ \-–&/]{5,80}|Introduction|Einleitung|Definitions|Scope|Legal basis|Rechtsgrundlage|Final provisions.*")


def _contents(page):
    """Seite eines Inhaltsverzeichnisses: Viele Zeilen enden mit einer abgesetzten Seitenzahl."""
    lines = [line for line in page if line]
    numbered = sum(bool(re.search(r"\S(?:\s{2,}|\s?\.{3,}\s?)\d{1,3}$", line)) for line in lines)
    return numbered >= 5 and numbered >= len(lines) * 0.4


def pdf_passages(text):
    """Absätze aus dem Text einer PDF. Kopf- und Fußzeilen und Inhaltsverzeichnis entfallen, Seitenumbrüche werden geschlossen."""
    text = re.sub(r"(?<=[a-z][äöü]) (?=[a-zäöüß])", "", text)  # In Überschriften trennt die Datei manchmal hinter Umlauten.
    pages = [[line.strip() for line in page.split("\n")] for page in text.split("\f")]
    shown = [page for page in pages if any(page) and not _contents(page)]
    counts = {}
    for page in shown:
        for line in {re.sub(r"\d+", "#", _squeeze(line)) for line in page if line}:
            counts[line] = counts.get(line, 0) + 1
    repeated = {line for line, count in counts.items() if count > max(3, len(shown) * 0.4)}
    paragraphs, current = [], []

    def close():
        if current:
            paragraphs.append(" ".join(current))
            current.clear()
    for page in shown:
        for line in page + [None]:
            if line is None:  # Seitenende trennt keinen Absatz mitten im Satz.
                if current and re.search(r"[.!?:]$", current[-1]):
                    close()
                continue
            line = _squeeze(line)
            if not line:
                close()
            elif _FOOTER.fullmatch(line) or re.sub(r"\d+", "#", line) in repeated or re.search(r"\.{4,}|(?:\. ){4,}", line):
                continue
            else:
                if re.match(r"(?:\d{1,3}\.\s|[•\-–] ?\w|\(?[a-z]\)\s|(?:Leitlinie|Guideline) \d)", line):
                    close()
                current.append(line)
    close()
    # Ein leerer Zeilenabstand mitten im Satz trennt keinen Absatz.
    joined = []
    for item in paragraphs:
        if joined and re.match(r"[a-zäöü]", item) and not re.match(r"[a-z]\)", item) and not re.search(r"[.!?:;]$", joined[-1]):
            joined[-1] += " " + item
        else:
            joined.append(item)
    return _numbered([(_HEADING.fullmatch(item) and len(item) <= 140, item) for item in joined])


def position(kind, page, *, document_url="", language="", passages=None, draft=False):
    """Führt Seite und Dateitext zusammen."""
    passages = page.passages if passages is None else passages
    status = "draft" if draft or kind == "consultation" else "repealed" if page.repealed else "published"
    reference = page.reference
    if document_url and not reference and "eiopa" in document_url:
        reference = eiopa_reference(" ".join(item.text for item in passages[:12]))
    return Position(kind, reference, page.title, page.summary, status, page.published_on, page.applicable_from, language or "de", document_url, passages)


@dataclass(frozen=True)
class Listed:
    """Eintrag einer Liste der Datenschutzkonferenz."""
    title: str
    published_on: str  # Leer, wenn die Liste keinen Tag nennt
    note: str
    repealed: bool
    address: str
    state: str  # Prüfsumme des Eintrags. Sie ändert sich mit Titel, Datum oder Größe der Datei.


_MONTH_YEAR = re.compile(r"(?:Stand:? )?([A-Za-zä]+) (\d{4})", re.I)
_LISTED_DATE = re.compile(r"((?:\d{1,2}\. ?)?(?:\d{1,2}\.|[A-Za-zä]+ )\d{4}|(?:Stand:? )[A-Za-zä]+ \d{4}) [-–] (.*)", re.S)


def _month(text):
    """Erster Tag eines Monats, wenn die Quelle nur ihn nennt."""
    found = _MONTH_YEAR.search(text)
    return f"{found[2]}-{_MONTHS[found[1].lower()]:02d}-01" if found and found[1].lower() in _MONTHS else ""


def dsk_list(content):
    """Dokumente einer Seite der Datenschutzkonferenz. Anlagen und fremdsprachige Fassungen entfallen."""
    result = []
    for item in re.findall(r'(?s)<li id="[^"]+"[^>]*>(.*?)</li>', content.decode("utf-8", "replace")):
        links = {}
        for address, body in re.findall(r'(?s)<a [^>]*?href="([^"#]+\.pdf)"[^>]*>(.*?)</a>', re.sub(r"(?s)<!--.*?-->", "", item)):
            links.setdefault(unescape(address), _squeeze(unescape(re.sub(r"<[^>]+>", " ", body))))
        links = {address: name for address, name in links.items() if not re.search(r"_EN\.pdf$|anhang|anlage", address, re.I)}
        whole = _squeeze(unescape(re.sub(r"(?s)<!--.*?-->|<[^>]+>", " ", item)))
        heading = _squeeze(unescape(re.sub(r"<[^>]+>", " ", (re.search(r'(?s)<div class="headline_table">(.*?)</div>\s*</div>', item) or ("", whole))[1])))
        heading = re.split(r" (?:Direkt-Download|Link für Lesezeichen|Zur aktuellen Version)", heading)[0]
        dated = _LISTED_DATE.match(heading)
        title = dated[2] if dated else re.sub(r"^\d{1,2} (?=\D)", "", heading)
        day = _day(dated[1]) if dated else ""
        month = "" if day or not dated else _month(dated[1])
        for address, name in links.items():
            result.append(Listed(f"{title}: {name}" if len(links) > 1 and name not in title else title, day or month,
                                 f"Die Quelle nennt nur den Monat: {dated[1].removeprefix('Stand ')}." if month else "", "Zur aktuellen Version" in whole, address,
                                 hashlib.sha256(f"{whole}\0{address}".encode()).hexdigest()))
    if not result:
        raise FormatError("Die Liste nennt keine Dokumente.")
    return result


def stated_day(text, address=""):
    """Stand, den der Dateiname oder das Dokument selbst nennt, sonst leer. Ein bloßes „vom“ meint oft ein zitiertes Gesetz und zählt nicht."""
    if found := re.search(r"(?<!\d)(?:20)?(\d{2})-?(0[1-9]|1[0-2])-?(0[1-9]|[12]\d|3[01])(?!\d)", address.rsplit("/", 1)[-1]):
        return _day(f"{found[3]}.{found[2]}.20{found[1]}")
    if found := re.search(r"\bVersion \d+\.\d+\w? ?\((\d{2}\.\d{2}\.\d{4})", text):
        return _day(found[1])
    text = re.sub(r"(\bStand:? \d{1,2}\.\d{1,2}\.)(\d{2})(?!\d)", r"\g<1>20\2", text)
    # Ein Dokument aus mehreren Teilen nennt mehrere Stände, der jüngste gilt.
    days = [_day(re.sub(r"(?<=\.) (?=\d)", "", day)) for day in re.findall(r"\bStand:? (\d{1,2}\.(?: ?\d{1,2}\.| [A-Za-zä]+) ?\d{4})", text)]
    return max(filter(None, days or [_month(month) for month in re.findall(r"\bStand:? [A-Za-zä]+ \d{4}", text)]), default="")


def language_files(content):
    """Deutsche PDF aus einem Paket mit allen Sprachfassungen, sonst ``None``."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = [item for item in archive.infolist() if re.search(r"[_-]de\.pdf$", item.filename, re.I)]
            if len(names) != 1 or names[0].file_size > MAX_XML:
                return None
            return archive.read(names[0])
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, zlib.error):
        raise FormatError("Das Paket mit den Sprachfassungen ist nicht lesbar.") from None


def edpb_page(content):
    """Seite des EDSA. Liefert die Angaben, die Adresse der maßgeblichen Datei mit Sprache und ob es ein Entwurf ist."""
    parser = _blocks(content)
    title = next((_squeeze(text) for _, context, text in parser.blocks if "document-full__title" in context), "")
    published = next((day for _, context, text in parser.blocks if "document-full__date" in context for day in [_day(text)] if day), "")
    if not title or not published:
        raise FormatError("Titel oder Datum der Seite fehlt.")
    stage = " ".join(context for _, context, _ in parser.blocks if "document-full__version" in context)
    files = [(context, href) for href, _, context, _ in parser.links if "file__title" in context and href.split("?")[0].endswith(".pdf")
             and not re.search(r"at-a-glance|template|feedback|factsheet", href, re.I)]
    current = [("--latest-version" in context, href) for context, href in files if "--latest-version" in context or "files-group" not in context]
    # Anlagen stehen neben der Leitlinie. Trägt die einzige aktuelle Datei „annex“ im Namen, enthält sie beides.
    current = [item for item in current if not re.search(r"annex|summary", item[1], re.I)] or current
    chosen = max(current, key=lambda item: item[0], default=(False, ""))[1]
    if not chosen:  # Leitlinien der Vorgängergruppe liegen bei der Europäischen Kommission.
        chosen = next((href for href, *_ in parser.links if re.match(r"https?://ec\.europa\.eu/newsroom/article29/", href)), "")
    language = (re.search(r"[_-](de|en)(?:_\d+)?\.pdf", chosen, re.I) or ("", "en"))[1].lower()
    # Nach dem Ende einer Konsultation bleibt die erste Fassung ein Entwurf, bis die endgültige erscheint.
    first = re.search(r"_v1(?:[._]|$)|version[_-]?1|public-?consultation|consultation", chosen, re.I)
    draft = "consultation_ongoing" in stage or "consultation_closed" in stage and bool(first)
    number = re.search(r"\b0?(\d{1,2})/(20\d{2})\b", title)
    return Page(title, "", f"EDSA {int(number[1])}/{number[2]}" if number else "", published, "", bool(_REPEALED.search(title)), (), ((title, language, chosen),) if chosen else ()), draft


@dataclass(frozen=True)
class Adoption:
    """Zeile der Übernahmetabelle: Erklärung der BaFin zu einer Leitlinie."""
    reference: str
    title: str
    published_on: str
    applicable_from: str
    statement: str
    note: str


_SHEET = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_RELATION = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _xml(archive, name):
    if archive.getinfo(name).file_size > MAX_XML:
        raise FormatError("Die Tabelle ist zu groß.")
    content = archive.read(name)
    if b"<!DOCTYPE" in content[:2000]:
        raise FormatError("Unerwarteter Aufbau der Tabelle.")
    return ElementTree.fromstring(content)


def _cell_day(value):
    """Excel zählt Tage ab dem 30. Dezember 1899. Einzelne Zellen enthalten Text."""
    if re.fullmatch(r"\d{4,5}(?:\.0)?", value):
        return (date(1899, 12, 30) + timedelta(days=int(float(value)))).isoformat()
    return _day(value)


def adoption_table(content):
    """Zeilen des Blatts EIOPA aus der Übernahmetabelle der BaFin, als Paar mit dem Stand der Tabelle."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            strings = ["".join(text.text or "" for text in item.iter(_SHEET + "t")) for item in _xml(archive, "xl/sharedStrings.xml")]
            targets = {item.get("Id"): item.get("Target") for item in _xml(archive, "xl/_rels/workbook.xml.rels")}
            sheet = next(item for item in _xml(archive, "xl/workbook.xml").iter(_SHEET + "sheet") if item.get("name", "").strip().endswith("EIOPA"))
            rows = _xml(archive, "xl/" + targets[sheet.get(_RELATION + "id")].removeprefix("/xl/"))
    except (zipfile.BadZipFile, KeyError, StopIteration, ElementTree.ParseError, AttributeError):
        raise FormatError("Die Übernahmetabelle ist nicht lesbar.") from None
    result, stand = {}, ""
    for row in rows.iter(_SHEET + "row"):
        cells = {}
        for cell in row:
            value = cell.findtext(_SHEET + "v") or "".join(text.text or "" for text in cell.iter(_SHEET + "t"))
            if cell.get("t") == "s" and value:
                value = strings[int(value)]
            cells[re.match(r"[A-Z]+", cell.get("r", "A"))[0]] = _squeeze(value)
        stand = stand or next((_day(value) for value in cells.values() if "Stand:" in value), "")
        reference = eiopa_reference(cells.get("B", "").replace("- ", "-"))
        if reference and cells.get("G"):
            result[reference] = Adoption(reference, cells.get("C", ""), _cell_day(cells.get("E", "")), _cell_day(cells.get("F", "")), cells["G"], cells.get("H", ""))
    if not result:
        raise FormatError("Die Übernahmetabelle enthält keine Leitlinien.")
    return stand, tuple(result.values())
