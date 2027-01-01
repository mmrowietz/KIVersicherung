"""Liest die Formate der Anbieter und zerlegt Rechtsakte in Vorschriften.

Fremde Dateien sind nicht vertrauenswürdig: Größe und Entitäten sind begrenzt, unbekannte Strukturen führen zu einem Fehler
statt zu einem unvollständigen Text.
"""
import hashlib
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass

VERSION = "zerlegung-v1"  # Ändert sich die Zerlegung, wird auch eine unveränderte Quelle neu gelesen.
MAX_XML = 80 * 1024 * 1024
IMAGE = "[Abbildung in der Quelle]"


class FormatError(ValueError):
    """Die Quelle hat nicht den erwarteten Aufbau."""


@dataclass(frozen=True)
class Provision:
    key: str  # Stabil und für Adressen geeignet, etwa ``p28`` oder ``art22``
    label: str
    title: str
    text: str
    note: str = ""

    @property
    def hash(self):
        return _hash(self.label, self.title, self.text, self.note)


@dataclass(frozen=True)
class ParsedAct:
    title: str
    status: str  # Standangabe der Quelle
    provisions: tuple[Provision, ...]

    @property
    def hash(self):
        return _hash(self.title, self.status, *(f"{item.key}:{item.hash}" for item in self.provisions))


def _hash(*parts):
    return hashlib.sha256("\x1f".join(parts).encode()).hexdigest()


def _root(content):
    if len(content) > MAX_XML:
        raise FormatError("Die Datei ist zu groß.")
    if b"<!ENTITY" in content:
        raise FormatError("Eigene Entitäten sind nicht erlaubt.")
    try:
        return ET.fromstring(content)
    except ET.ParseError as error:
        raise FormatError(f"Die Datei ist kein gültiges XML: {error}") from None


def _name(element):
    return element.tag.rsplit("}", 1)[-1]


def _clean(text):
    lines = (re.sub(r"[ \t\r\f\v\u00a0]+", " ", line).strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def _render(element, blocks, skip=()):
    """Text mit Zeilenumbruch je Absatz. Aufzählungszeichen stehen in der Zeile ihres Punkts."""
    parts = []

    def walk(node):
        name = _name(node)
        if node.get("class") in skip:
            return
        if name in blocks:
            parts.append("\n")
        if name.lower() == "img":
            parts.append(f" {IMAGE} ")
        parts.append(re.sub(r"\s+", " ", node.text or ""))
        for child in node:
            walk(child)
            parts.append(re.sub(r"\s+", " ", child.tail or ""))
        if name in ("entry", "td", "th"):
            parts.append(" | ")
        elif name in blocks and name != "DT":
            parts.append("\n")
        elif name in ("DT", "BR", "br"):
            parts.append(" " if name == "DT" else "\n")

    walk(element)
    text = re.sub(r"[ ]*\|[ ]*(?=\n|$)", "", "".join(parts))
    return _clean(text)


def _unique(provisions):
    if not provisions:
        raise FormatError("Die Datei enthält keine Vorschriften.")
    seen = set()
    for item in provisions:
        if item.key in seen:
            raise FormatError(f"Die Vorschrift {item.label} kommt mehrfach vor.")
        seen.add(item.key)
    return tuple(provisions)


_GERMAN = {"P", "DL", "DT", "row", "Title", "table", "pre", "Footnote"}


def _german_key(label):
    """Schlüssel aus der Bezeichnung. Bereiche weggefallener Paragraphen behalten beide Grenzen."""
    numbers = re.findall(r"\d+[a-z]*", label)
    if "§" in label and numbers:
        return "p" + "-".join(numbers)
    return re.sub(r"[^a-z0-9]+", "-", label.lower().translate(str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}))).strip("-")


def _selected(label, sections):
    if not sections:
        return True
    number = re.search(r"§+\s*(\d+)", label)
    return bool(number) and any(first <= int(number[1]) <= last for first, last in sections)


def german_law(content, sections=()):
    """Archiv von gesetze-im-internet.de mit genau einer XML-Datei."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            files = [item for item in archive.infolist() if item.filename.lower().endswith(".xml")]
            if len(files) != 1 or files[0].file_size > MAX_XML:
                raise FormatError("Das Archiv enthält nicht genau eine zulässige XML-Datei.")
            root = _root(archive.read(files[0]))
    except zipfile.BadZipFile:
        raise FormatError("Die Datei ist kein gültiges Archiv.") from None
    norms = root.findall("norm")
    title = norms[0].findtext("metadaten/langue") if norms else None
    if not title:
        raise FormatError("Der Titel des Gesetzes fehlt.")
    status = "; ".join(_clean(item.text or "").rstrip(";") for item in norms[0].iterfind("metadaten/standangabe/standkommentar"))
    provisions = []
    for norm in norms[1:]:
        label = _clean(norm.findtext("metadaten/enbez") or "")
        # Überschriften der Gliederung haben keine eigene Bezeichnung, die Übersicht wiederholt nur Titel.
        if not label or label == "Inhaltsübersicht" or not _selected(label, sections):
            continue
        heading, text, notes = (norm.find(path) for path in ("metadaten/titel", "textdaten/text", "textdaten/fussnoten"))
        provisions.append(Provision(_german_key(label), label, "" if heading is None else _render(heading, ()).replace("\n", " "),
                                    "" if text is None else _render(text, _GERMAN), "" if notes is None else _render(notes, _GERMAN)))
    return ParsedAct(_clean(title), status, _unique(provisions))


_EU = {"p", "div", "tr", "table", "li"}
_EU_SKIP = ("modref", "arrow", "title-article-norm", "title-annex-1")
# Das Amtsblatt nennt dieselben Bausteine anders als die konsolidierte Fassung.
_JOURNAL = {"oj-ti-art": "title-article-norm", "oj-sti-art": "stitle-article-norm", "oj-doc-ti": "title-doc-first", "oj-super oj-note-tag": "modref"}


def _eu_render(element, blocks=(), skip=()):
    """Ohne Zeichen für Änderungen wie ``►M10 … ◄``, die auch mitten im Satz stehen."""
    text = re.sub(r"[►▼][A-Z]\d* ?", "", _render(element, blocks, skip))
    return _clean(re.sub(r" ?◄(?: (?=[;,.:)]))?", "", text))


def _eu_text(element):
    """Nummern stehen bei der EU in eigenen Kästen vor ihrem Text und werden mit ihm verbunden."""
    lines, pending = [], ""
    for line in _eu_render(element, _EU, _EU_SKIP).split("\n"):
        if re.fullmatch(r"(\(?\w{1,5}\)|\w{1,3}\.|[—–•-])", line):
            pending += line + " "
        elif line:
            lines.append(pending + line)
            pending = ""
    return "\n".join(lines + ([pending.strip()] if pending else []))


def _eu_containers(root):
    """Je Vorschrift Schlüssel und Element. Ältere Fassungen reihen Überschrift und Absätze ohne eigenen Kasten aneinander."""
    found = [(match[1], match[2], element) for element in root.iter()
             for match in (re.fullmatch(r"(art|anx)_([^.]+)", element.get("id") or ""),) if match]
    if found:
        return found
    body, group = next((node for node in root if _name(node) == "body"), root), None
    for child in body:
        kind = {"title-article-norm": "art", "title-annex-1": "anx"}.get(child.get("class"))
        if kind:
            number = re.sub(r"^(Artikel|ANHANG)", "", _eu_render(child), flags=re.IGNORECASE).strip()
            group = ET.Element("div")
            found.append((kind, number, group))
        elif (child.get("class") or "").startswith(("title-division", "separator")):
            group = None  # Neue Gliederung, Unterschriften oder Fußnoten
        if group is not None:
            group.append(child)
    return found


def eu_act(content, annexes=True):
    """Konsolidierte Fassung oder Amtsblatt als XHTML. Erwägungsgründe und Fußnoten sind nicht enthalten.

    ``annexes=False`` lässt Anhänge weg, etwa die Namenslisten von Sanktionen.
    """
    root = _root(content)
    for node in root.iter():
        if node.get("class") in _JOURNAL:
            node.set("class", _JOURNAL[node.get("class")])
    provisions, headings = [], 0
    for kind, number, element in _eu_containers(root):
        if kind != "art" and not annexes:
            continue
        by_class = {}
        for node in element.iter():
            by_class.setdefault(node.get("class"), node)
            headings += node.get("class") == "title-article-norm"
        label_node = by_class.get("title-article-norm" if kind == "art" else "title-annex-1")
        if label_node is None:
            raise FormatError(f"Die Bezeichnung von {kind} {number} fehlt.")
        title_node = by_class.get("stitle-article-norm" if kind == "art" else "title-annex-2")
        title = "" if title_node is None else _eu_render(title_node).replace("\n", " ")
        provisions.append(Provision((kind + re.sub(r"[^a-z0-9]+", "-", number.lower())).strip("-"), _eu_render(label_node).replace("\n", " "),
                                    title, _eu_text(element).removeprefix(title).strip()))
    if headings != sum(node.get("class") == "title-article-norm" for node in root.iter()):
        raise FormatError("Nicht jeder Artikel ließ sich zuordnen.")
    # Der Titel endet mit ``title-doc-last``. Danach folgen Titel geänderter Rechtsakte und Berichtigungen.
    names = []
    for node in root.iter():
        if node.get("class") in ("title-doc-first", "title-doc-last"):
            names.append(_eu_render(node).replace("\n", " "))
            if node.get("class") == "title-doc-last":
                break
    if not names:
        raise FormatError("Der Titel des Rechtsakts fehlt.")
    return ParsedAct(" ".join(names), "", _unique(provisions))
