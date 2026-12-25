"""Zerlegt Entscheidungen des Bundes (LegalDocML) und des Gerichtshofs der EU (HTML) in Abschnitte mit Randnummern."""
import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import date
from html.parser import HTMLParser

from .formats import MAX_XML, FormatError, _clean, _name, _render, _root

VERSION = "entscheidungen-v1"

LEAD, TITLE = "Leitsatz", "Titelzeile"


@dataclass(frozen=True)
class Passage:
    section: str
    number: str  # Randnummer, leer ohne Zählung
    text: str


@dataclass(frozen=True)
class Norm:
    name: str
    label: str
    as_of: str = ""


@dataclass(frozen=True)
class Decision:
    court: str
    panel: str
    kind: str
    decided_on: str
    file_numbers: str
    ecli: str
    norms: tuple[Norm, ...]
    passages: tuple[Passage, ...]
    language: str = "de"

    @property
    def hash(self):
        content = asdict(self)
        if self.language == "de":  # Prüfsummen aus der Zeit vor der Angabe der Sprache bleiben gültig.
            del content["language"]
        return hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _checked(decision, text_required=True):
    try:
        if date.fromisoformat(decision.decided_on).isoformat() != decision.decided_on:
            raise ValueError
    except ValueError:
        raise FormatError("Das Datum der Entscheidung fehlt.") from None
    if not decision.court or not decision.file_numbers:
        raise FormatError("Gericht oder Aktenzeichen fehlt.")
    if text_required and not any(item.number or item.section in ("Tenor", LEAD) for item in decision.passages):
        raise FormatError("Die Entscheidung enthält keinen lesbaren Text.")
    return decision


_BLOCKS = {"p", "tr", "table", "div", "li", "h1", "h2", "h3", "h4"}


def german_decision(content):
    root = _root(content)
    by_name = {}
    for node in root.iter():
        by_name.setdefault(_name(node), []).append(node)

    def first(name):
        return _clean("".join(by_name[name][0].itertext())) if name in by_name else ""

    def child(node, name):
        return next((_clean("".join(item.itertext())) for item in node.iter() if _name(item) == name), "")
    alias = {node.get("name"): node.get("value") or "" for node in by_name.get("FRBRalias", ())}
    dates = {node.get("name"): node.get("date") for node in by_name.get("FRBRdate", ())}
    # Ohne Verkündung nennt die Quelle nur den Tag der Zustellung.
    decided_on = dates.get("entscheidungsdatum") or dates.get("datumDerZustellungAnVerkuendungsStatt") or ""
    court = next((node for node in by_name.get("gericht", ()) if any(_name(item) == "spruchkoerper" for item in node)), None)
    if court is None:  # Ohne Spruchkörper steht das erkennende Gericht in den Metadaten nach den Vorinstanzen.
        court = by_name["gericht"][-1] if "gericht" in by_name else None
    meta = next((node for node in by_name.get("meta", ()) if any(_name(item) == "dokumenttyp" for item in node)), None)
    listed = by_name.get("aktenzeichenListe", [None])[0]
    numbers = [_clean(item.text or "") for item in listed] if listed is not None else [alias.get("aktenzeichen", "")]
    norms = tuple(Norm(child(node, "abkuerzung"), child(single, "bezeichnung"), child(single, "fassungsdatum"))
                  for node in by_name.get("referenzNorm", ()) for single in node if _name(single) == "einzelnorm")
    passages = [Passage(TITLE, "", _render(node, {"p"})) for node in by_name.get("titelzeile", ())]
    for part in by_name["judgmentBody"][0] if "judgmentBody" in by_name else ():
        section = next((value for key, value in part.attrib.items() if key.endswith("domainTerm")), "") or "Text"
        for node in part:
            number = next((_clean("".join(item.itertext())) for item in node if _name(item) == "num"), "") if _name(node) == "hcontainer" else ""
            body = next((item for item in node if _name(item) == "content"), node) if _name(node) == "hcontainer" else node
            text = _render(body, _BLOCKS, ("border-number-link",))
            if text:
                passages.append(Passage(section, number, text))
    return _checked(Decision(court.get("showAs") or child(court, "gerichtstyp") if court is not None else "", child(court, "spruchkoerper") if court is not None else "",
                             child(meta, "dokumenttyp") if meta is not None else "", decided_on, "; ".join(filter(None, numbers)),
                             alias.get("ecli", ""), norms, tuple(passages)))


class _Lines(HTMLParser):
    """Absätze einer HTML-Seite. Ältere Entscheidungen sind kein gültiges XML."""
    _BREAKS = {"p", "div", "tr", "table", "h1", "h2", "h3", "h4", "li", "br", "td", "dt", "dd"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines, self.current, self.hidden = [], [], 0

    def _break(self):
        line = _clean(" ".join("".join(self.current).split()))
        self.current = []
        if line:
            self.lines.append(line)

    def handle_starttag(self, tag, attrs):
        if tag in ("head", "script", "style"):
            self.hidden += 1
        elif tag in self._BREAKS:
            self._break()

    def handle_endtag(self, tag):
        if tag in ("head", "script", "style"):
            self.hidden = max(0, self.hidden - 1)
        elif tag in self._BREAKS:
            self._break()

    def handle_data(self, data):
        if not self.hidden:
            self.current.append(data)


def _joined(lines):
    """Zeichen einer Aufzählung stehen in eigenen Feldern vor ihrem Text."""
    result, pending = [], ""
    for line in lines:
        if re.fullmatch(r"[—–•-]|\(?\w{1,4}\)|\d{1,2}\.", line):
            pending += line + " "
        else:
            result.append(pending + line)
            pending = ""
    return "\n".join(result + ([pending.strip()] if pending else []))


# Sprachen in der Reihenfolge, in der sie gesucht werden, mit dem Beginn der Schlussformel und ihrem Ende.
LANGUAGES = {
    "de": ("deu", "Aus diesen Gründen", r"(?:für Recht erkannt|(?:erkannt und )?entschieden|beschlossen) ?:?$"),
    "en": ("eng", "On those grounds", r"(?:hereby (?:rules|orders|declares)|rules|orders) ?:?$"),
    "fr": ("fra", "Par ces motifs", r"(?:dit pour droit|ordonne|déclare(?: et arrête)?|arrête) ?:?$"),
}


def _eu_passages(content, language):
    if len(content) > MAX_XML:
        raise FormatError("Die Datei ist zu groß.")
    parser = _Lines()
    parser.feed(content.decode("utf-8", "replace"))
    parser.close()
    parser._break()
    lines = parser.lines
    groups, section, number, current = [], "Einleitung", 0, []

    def close():
        if current:
            groups.append(Passage(section, str(number) if section == "Gründe" else "", _joined(current)))
            current.clear()
    # Der Tenor beginnt mit der letzten Formel nach „Aus diesen Gründen“.
    _, opening, ending = LANGUAGES[language]
    last_reason = max((index for index, line in enumerate(lines) if line.startswith(opening)), default=None)
    formula = next((index for index in range(last_reason, len(lines)) if re.search(ending, lines[index])), last_reason) if last_reason is not None else None
    for index, line in enumerate(lines):
        if formula is not None and index > formula:
            if section != "Tenor":
                close()
                section = "Tenor"
            if re.match(r"\(? ?\*|Unterschrift|Verkündet in öffentlicher|Der Kanzler$|Signatures?$|\[Signatures?\]", line):  # Unterschriften und Fußnoten
                break
        elif found := re.match(rf"{number + 1}(?:$|\s+(?=\D))", line):
            close()
            section, number, line = "Gründe", number + 1, line[found.end():]
        if line:
            current.append(line)
    close()
    return groups


_EU_COURTS = {"C": "EuGH", "T": "EuG"}


def eu_decision(content, celex, ecli, decided_on, locations, language="de"):
    """``content`` ist ``None``, wenn der Anbieter in keiner gesuchten Sprache Text hat. Dann bleiben Kennung und Vorschriften."""
    found = re.fullmatch(r"6(\d{4})([CT])([JO])(\d{4})", celex)
    if not found:
        raise FormatError("Unbekannte Art der Entscheidung.")
    year, court, kind, number = found.groups()
    passages = _eu_passages(content, language) if content is not None else []
    if passages and passages[0].section == "Einleitung":
        lines = passages[0].text.split("\n")
        subject = next((line for line in lines if re.match(r"[„“«\"]", line)), "")
        if subject:
            passages.insert(0, Passage(TITLE, "", subject.strip("„“”«»\" ")))
    norms = tuple(sorted({Norm(act, place) for act, place in locations}, key=lambda item: (item.name, item.label)))
    return _checked(Decision(_EU_COURTS[court], "", {"J": "Urteil", "O": "Beschluss"}[kind], decided_on, f"{court}-{int(number)}/{year[2:]}", ecli,
                             norms, tuple(passages), language), content is not None)
