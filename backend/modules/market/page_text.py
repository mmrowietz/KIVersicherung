"""Feste Regeln für abgerufene Seiten: Text, Textstellen je Vergleichsthema und verlinkte Dokumente. Vorschläge für Menschen, keine Angaben."""
import hashlib
import re
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit

VERSION = "textstellen-v1"
MAX_PASSAGES, MAX_LENGTH, MAX_DOCUMENTS = 3, 300, 40
_SKIPPED = {"script", "style", "noscript", "template", "svg"}
_INLINE = {"a", "abbr", "b", "bdi", "cite", "em", "font", "i", "mark", "q", "s", "small", "span", "strong", "sub", "sup", "u", "wbr"}
_WORDS = {
    "property": ("sachschäden", "sachschaden", "deckungssumme", "versicherungssumme"), "injury": ("personenschäden", "personenschaden", "deckungssumme", "versicherungssumme"),
    "financial": ("vermögensschäden", "vermögensschaden"), "rented_room": ("mietsachschäden", "mietsachschaden", "gemieteten räumen", "gemietete räume"),
    "borrowed": ("geliehene", "gemietete sachen", "gemieteten sachen"), "favour": ("gefälligkeit",), "private_key": ("schlüssel",),
    "work_key": ("berufliche schlüssel", "beruflicher schlüssel", "beruflichen schlüssel", "dienstschlüssel"), "young_child": ("deliktunfähig", "deliktsunfähig", "schuldunfähig"),
    "bad_debt": ("forderungsausfall", "ausfalldeckung", "ausfallversicherung"), "abroad": ("ausland", "weltweit"),
}
_AMOUNT = re.compile(r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+|\d{1,9})(?:,(\d{1,2}))?\s*(mio\.?|millionen|million)?\s*(?:€|eur\b|euro\b)", re.IGNORECASE)
_DOCUMENTS = (("ipid", ("ipid", "produktinformationsblatt", "informationsblatt")), ("terms", ("bedingung", "avb")), ("product_page", ("leistungsübersicht", "leistungsuebersicht", "tarif")))


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.links, self._parts, self._skip, self._link = [], [], [], 0, None

    def _close(self):
        text = " ".join("".join(self._parts).split())
        self._parts = []
        if text:
            self.blocks.append(text)

    def handle_starttag(self, tag, attrs):
        if tag in _SKIPPED:
            self._skip += 1
        elif tag in ("td", "th"):
            self._parts.append(" ")
        elif tag == "a":
            self._link = [dict(attrs).get("href") or "", []]
        elif tag not in _INLINE:
            self._close()

    def handle_endtag(self, tag):
        if tag in _SKIPPED:
            self._skip = max(0, self._skip - 1)
        elif tag == "a" and self._link:
            self.links.append((self._link[0], " ".join("".join(self._link[1]).split())))
            self._link = None
        elif tag not in _INLINE and tag not in ("td", "th"):
            self._close()

    def handle_data(self, data):
        if not self._skip:
            self._parts.append(data)
            if self._link:
                self._link[1].append(data)


def is_html(media_type):
    return media_type in ("text/html", "application/xhtml+xml")


def decode(content):
    try:
        return content.decode("utf-8")
    except UnicodeError:
        return content.decode("cp1252", "replace")


def _read(content):
    reader = _Reader()
    reader.feed(decode(content))
    reader.close()
    reader._close()
    return reader


def blocks(content):
    return _read(content).blocks


def digest(content, media_type):
    """Prüfsumme des sichtbaren Textes, damit wechselnde technische Kennungen einer Seite nicht als Änderung zählen."""
    return hashlib.sha256("\n".join(blocks(content)).encode()).hexdigest() if is_html(media_type) else None


def amounts(text):
    """Beträge in EUR ohne Tausenderpunkte, etwa ``50000000`` für „50 Mio. Euro“."""
    found = []
    for whole, cents, millions in _AMOUNT.findall(text):
        value = int(whole.replace(".", "")) * 100 + int((cents or "0").ljust(2, "0"))
        value *= 1_000_000 if millions else 1
        if 0 < value < 10**14:
            found.append(f"{value // 100}" + (f".{value % 100:02d}" if value % 100 else ""))
    return list(dict.fromkeys(found))


def _excerpt(text, place):
    if len(text) <= MAX_LENGTH:
        return text
    start = max(0, min(place - MAX_LENGTH // 3, len(text) - MAX_LENGTH))
    return ("… " if start else "") + text[start:start + MAX_LENGTH].strip() + (" …" if start + MAX_LENGTH < len(text) else "")


def passages(texts):
    """Je Thema höchstens drei Stellen, solche mit Betrag zuerst."""
    result = {}
    for topic, words in _WORDS.items():
        found = {}
        for text in texts:
            lowered = text.lower()
            places = [place for word in words if (place := lowered.find(word)) >= 0]
            if places:
                excerpt = _excerpt(text, min(places))
                found.setdefault(excerpt, amounts(excerpt))
        if found:
            result[topic] = [{"text": text, "amounts": values} for text, values in sorted(found.items(), key=lambda item: not item[1])[:MAX_PASSAGES]]
    return result


def documents(content, url):
    """Verlinkte Dokumente beim selben Anbieter, die nach Produktinformationsblatt, Bedingungen oder Tarif klingen."""
    host, result = urlsplit(url).hostname, {}
    for target, label in _read(content).links:
        try:
            address = urldefrag(urljoin(url, target.strip()))[0]
            parts = urlsplit(address)
            same = parts.scheme == "https" and parts.hostname == host and parts.port in (None, 443) and not parts.username
        except ValueError:
            continue
        words = f"{label} {parts.path}".lower()
        kind = next((kind for kind, signs in _DOCUMENTS if any(sign in words for sign in signs)), None)
        if same and kind and address != url and len(address) <= 500 and not re.search(r"[\s\\]", address):
            result.setdefault(address, {"url": address, "label": (label or parts.path.rsplit("/", 1)[-1])[:120], "kind": kind})
    return list(result.values())[:MAX_DOCUMENTS]
