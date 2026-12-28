"""Vorlagen des Begründungskatalogs: Vorgänge mit ihren Ausgängen, Platzhalter und fertiger Wortlaut.

Der Server setzt den Wortlaut zusammen. Was der Fall schon sagt, füllt er selbst (``auto``). Den Rest gibt die entscheidende Person an.
"""
import re
from dataclasses import dataclass
from datetime import date

MAX_TITLE, MAX_TEXT, MAX_FIELD, MAX_WORDING = 100, 500, 300, 1000

# Je Vorgang die Ausgänge, zu denen eine Begründung gehört. ``favour`` gibt an, für wen der Ausgang ausfällt.
EVENTS = {
    "claim_decision": ("Entscheidung über Teilschäden", {
        "full": ("Leistung", "customer"), "partial": ("Teilleistung", "insurer"), "rejected": ("Ablehnung", "insurer"),
        "closed": ("Ohne Entscheidung geschlossen", "neutral")}),
    "claim_advance_decision": ("Entscheidung über einen Abschlag", {
        "granted": ("Abschlag gewährt", "customer"), "customer_delay": ("Abgelehnt, Kunde verzögert die Prüfung", "insurer"),
        "no_minimum": ("Abgelehnt, kein Mindestbetrag", "insurer")}),
    "payment_default": ("Kündigung wegen Zahlungsverzugs", {"ended": ("Kündigung", "insurer")}),
    "first_premium_rescission": ("Rücktritt wegen nicht gezahlten Erstbeitrags", {"ended": ("Rücktritt", "insurer")}),
    "insurer_ordinary": ("Ordentliche Kündigung durch den Versicherer", {"ended": ("Kündigung", "insurer")}),
    "insurer_after_claim": ("Kündigung durch den Versicherer nach einem Schaden", {"ended": ("Kündigung", "insurer")}),
    "termination_proposal_rejection": ("Ablehnung eines Kündigungsvorschlags", {"kept": ("Vertrag bleibt bestehen", "customer")}),
}
_CLAIM = ("claim_decision",)
_CLAIMS = ("claim_decision", "claim_advance_decision")
_UNPAID = ("payment_default", "first_premium_rescission", "termination_proposal_rejection")


@dataclass(frozen=True)
class Placeholder:
    label: str
    events: tuple[str, ...]
    source: str = "person"  # auto: aus dem Fall, person: Eingabe, choice: Auswahl aus Werten des Falls
    kind: str = "text"  # text, percent oder date


PLACEHOLDERS = {
    "coverage": Placeholder("Leistung des Tarifs", _CLAIM, "auto"),
    "cover_reason": Placeholder("Ergebnis der Deckungsprüfung", _CLAIM, "auto"),
    "limit": Placeholder("Leistungsgrenze", _CLAIM, "auto"),
    "deductible": Placeholder("Selbstbeteiligung", _CLAIM, "auto"),
    "open_premium": Placeholder("Offener Beitrag aus dem Mahnverfahren", _UNPAID, "auto"),
    "renewal_finding": Placeholder("Grund gegen die Verlängerung", ("insurer_ordinary", "termination_proposal_rejection"), "auto"),
    "exclusion": Placeholder("Ausschluss aus den Bedingungen", _CLAIM, "choice"),
    "other_claim": Placeholder("Schadennummer der anderen Meldung", _CLAIM, "choice"),
    "evidence": Placeholder("Belege oder Angaben, auf die Sie sich stützen", _CLAIMS),
    "missing": Placeholder("Was fehlt?", _CLAIMS),
    "asked_on": Placeholder("Tag der Anfrage", ("claim_advance_decision",), kind="date"),
    "share": Placeholder("Anteil in Prozent", _CLAIM, kind="percent"),
    "promised_on": Placeholder("Zugesagter Zahltag", ("termination_proposal_rejection",), kind="date"),
    "explanation": Placeholder("Was ist geschehen, und warum folgt daraus dieses Ergebnis?", tuple(EVENTS)),
}
_MARK = re.compile(r"\{([a-z_]+)\}")
_CODE = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+){1,7}")
_PERCENT = re.compile(r"[1-9][0-9]?")


def placeholders(text):
    return tuple(dict.fromkeys(_MARK.findall(text)))


def outcomes(event_code):
    if not isinstance(event_code, str) or event_code not in EVENTS:
        raise ValueError("Für diesen Vorgang gibt es keinen Begründungskatalog.")
    return EVENTS[event_code][1]


def text(value, label, limit, *, required=True):
    if value is not None and not isinstance(value, str):
        raise ValueError(f"{label} muss ein Text sein.")
    value = " ".join((value or "").split())
    if required and not value:
        raise ValueError(f"{label} wird benötigt.")
    if len(value) > limit:
        raise ValueError(f"{label} darf höchstens {limit} Zeichen enthalten.")
    return value or None


def read(values):
    """Prüft die Angaben zu einer Vorlage und liefert sie bereinigt."""
    code = values.get("code")
    if not isinstance(code, str) or len(code) > 60 or not _CODE.fullmatch(code):
        raise ValueError("Die Kennung besteht aus Kleinbuchstaben und Ziffern, Teile getrennt durch Bindestrich.")
    known = outcomes(values.get("event_code"))
    if not isinstance(values.get("outcome"), str) or values["outcome"] not in known:
        raise ValueError("Dieser Ausgang gehört nicht zum Vorgang.")
    wording = text(values.get("text"), "Der Text", MAX_TEXT)
    if set("{}") & set(_MARK.sub("", wording)):
        raise ValueError("Platzhalter stehen in geschweiften Klammern, etwa {evidence}.")
    for name in placeholders(wording):
        if name not in PLACEHOLDERS or values["event_code"] not in PLACEHOLDERS[name].events:
            raise ValueError(f"Den Platzhalter {{{name}}} gibt es für diesen Vorgang nicht.")
    return {"code": code, "event_code": values["event_code"], "outcome": values["outcome"], "title": text(values.get("title"), "Der Kurztext", MAX_TITLE),
            "text": wording, "provisions": text(values.get("provisions"), "Die Fundstelle", MAX_FIELD),
            "condition": text(values.get("condition"), "Die Voraussetzung", MAX_FIELD)}


def fields(wording):
    """Angaben, die eine Person zu dieser Vorlage machen muss."""
    return [{"name": name, "label": PLACEHOLDERS[name].label, "source": PLACEHOLDERS[name].source, "kind": PLACEHOLDERS[name].kind}
            for name in placeholders(wording) if PLACEHOLDERS[name].source != "auto"]


def available(wording, values, choices):
    """Lässt sich die Vorlage in diesem Fall ausfüllen?"""
    return all(values.get(name) if PLACEHOLDERS[name].source == "auto" else PLACEHOLDERS[name].source == "person" or choices.get(name)
               for name in placeholders(wording))


def _checked(name, value, choices):
    known = PLACEHOLDERS[name]
    value = text(value, f"„{known.label}“", MAX_FIELD)
    if known.source == "choice":
        if value not in choices.get(name, {}):
            raise ValueError(f"„{known.label}“: Bitte einen der angebotenen Werte auswählen.")
        return choices[name][value]
    if known.kind == "percent" and not _PERCENT.fullmatch(value):
        raise ValueError(f"„{known.label}“ ist eine ganze Zahl von 1 bis 99.")
    if known.kind == "date":
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError:
            raise ValueError(f"„{known.label}“ wird im Format JJJJ-MM-TT benötigt.") from None
    return value


def render(wording, entered, values, choices):
    """Fertiger Wortlaut. ``entered`` muss genau die Angaben der Person enthalten, ``values`` kommt aus dem Fall."""
    needed = {item["name"] for item in fields(wording)}
    if not isinstance(entered, dict) or set(entered) != needed:
        raise ValueError("Bitte genau die Angaben machen, die zu dieser Begründung gehören.")
    if not available(wording, values, choices):
        raise ValueError("Diese Begründung passt nicht zu diesem Fall, weil eine Angabe dazu fehlt.")
    filled = {name: values[name] if name not in needed else _checked(name, entered[name], choices) for name in placeholders(wording)}

    def replace(match):
        value = filled[match[1]]
        return value.rstrip(".") if wording[match.end():match.end() + 1] in (".", "“") else value
    result = _MARK.sub(replace, wording)
    if len(result) > MAX_WORDING:
        raise ValueError(f"Die fertige Begründung darf höchstens {MAX_WORDING} Zeichen enthalten.")
    return result
