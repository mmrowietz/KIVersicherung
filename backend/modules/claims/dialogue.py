"""Schadendialog: feste Fragen zu den Deckungsmerkmalen, die für die Leistungen des Tarifs noch offen sind.

Fragen und Antworten stehen im Wortlaut im Transkript. Geänderte Texte brauchen eine neue Version.
"""
from dataclasses import dataclass

from . import coverage
from ..products.coverage_features import FEATURES, VERSION as FEATURE_VERSION

VERSION = "schadendialog-v1"
MAX_TEXT = 2000
UNKNOWN_LABEL = "Das weiß ich nicht"
NOTICE = ("Ihre Antworten helfen uns zu prüfen, welche Leistungen Ihres Tarifs gelten. Der Dialog ist freiwillig, und Sie können ihn jederzeit unterbrechen. "
          "Antworten Sie bitte so, wie es war. Wenn Sie etwas nicht wissen, wählen Sie „Das weiß ich nicht“. "
          "Ohne Dialog oder bei unklaren Angaben prüft eine Person Ihren Schaden. Das kann länger dauern, hat aber allein keine Nachteile für Ihren Anspruch.")


@dataclass(frozen=True)
class Question:
    feature: str
    text: str
    options: tuple[tuple[str, str], ...]


# In dieser Reihenfolge. Jede Antwort ist ein Wert des Merkmalskatalogs.
QUESTIONS = {question.feature: question for question in (
    Question("damage_type", "Was ist passiert?", (
        ("property", "Eine Sache wurde beschädigt oder zerstört"), ("injury", "Ein Mensch wurde verletzt oder getötet"),
        ("loss", "Eine Sache ging verloren"), ("financial", "Jemand hat nur einen finanziellen Nachteil"))),
    Question("causer", "Wer hat den Schaden verursacht?", (
        ("insured", "Ich oder eine mitversicherte Person"), ("young_child", "Ein mitversichertes Kind, das wegen seines Alters nicht haftet, in der Regel unter 7 Jahren"),
        ("other", "Eine andere Person"))),
    Question("claimant", "Wer hat den Schaden erlitten?", (
        ("third_party", "Eine Person außerhalb meines Haushalts oder eine Firma"), ("household", "Eine Person aus meinem Haushalt oder eine mitversicherte Person"),
        ("insured", "Ich selbst"))),
    Question("object", "Welche Sache ist betroffen?", (
        ("third_party", "Eine fremde Sache, die ich weder gemietet noch geliehen hatte"), ("rented_room", "Eine gemietete Wohnung, ein Ferienzimmer oder fest eingebaute Teile davon"),
        ("borrowed", "Eine geliehene oder gemietete bewegliche Sache"), ("private_key", "Ein fremder Schlüssel, den ich privat bekommen habe"),
        ("work_key", "Ein Schlüssel von meinem Arbeitgeber"), ("own", "Meine eigene Sache"))),
    Question("activity", "Wobei ist es passiert?", (
        ("private", "In der Freizeit oder im Alltag"), ("favour", "Als ich jemandem unentgeltlich geholfen habe"), ("professional", "Bei meiner Arbeit, im Gewerbe oder im Amt"))),
    Question("enforceable_title", "Gibt es ein rechtskräftiges Urteil gegen den Verursacher, und war die Vollstreckung erfolglos?", (("yes", "Ja, beides"), ("no", "Nein"))),
    Question("vehicle", "Ist der Schaden durch ein Auto, Motorrad oder ein anderes Fahrzeug entstanden, das eine eigene Versicherung braucht?", (("yes", "Ja"), ("no", "Nein"))),
    Question("wear", "Ist der Schaden durch normale Abnutzung entstanden?", (("yes", "Ja"), ("no", "Nein"))),
    Question("intent", "Wollte die verursachende Person den Schaden herbeiführen?", (("yes", "Ja"), ("no", "Nein"))),
    Question("place", "Wo ist es passiert?", (("germany", "In Deutschland"), ("europe", "Im übrigen Europa"), ("world", "Außerhalb Europas"))),
)}

for _question in QUESTIONS.values():
    if {code for code, _ in _question.options} != {code for code, _ in FEATURES[_question.feature].values}:
        raise ValueError(f"Die Antworten zu {_question.feature} passen nicht zum Merkmalskatalog.")


def next_question(version, facts):
    """Nächste Frage, die für mindestens eine noch mögliche Leistung zählt. ``None``: Der Dialog ist vollständig."""
    needed = {feature for item in coverage.results(version, facts).values() if item["state"] == "open" for feature in item["features"]}
    return next((question for feature, question in QUESTIONS.items() if feature in needed and feature not in facts), None)


def describe(question):
    return question and {"question": question.feature, "text": question.text,
                         "options": [{"code": code, "label": label} for code, label in (*question.options, (coverage.UNKNOWN, UNKNOWN_LABEL))]}


def current(entries):
    """Neueste Antwort je Frage."""
    return {entry["question"]: entry["answer"] for entry in entries if entry["kind"] == "answer"}


def completed(entries):
    """Antworten bis zum letzten Abschluss mit der Nummer des Abschlusses, ``None`` ohne Abschluss."""
    last = max((entry["id"] for entry in entries if entry["kind"] == "completion"), default=None)
    return None if last is None else {"entry_id": last, "facts": current([entry for entry in entries if entry["id"] < last]),
                                      "features": next(entry["features"] for entry in entries if entry["id"] == last)}


def status(entries):
    return "none" if not entries else "completed" if entries[-1]["kind"] == "completion" else "open"


def _free_text(value):
    """Freitext bleibt genau so, wie er eingegeben wurde."""
    if value is not None and not isinstance(value, str):
        raise ValueError("Der Freitext muss ein Text sein.")
    if value and len(value) > MAX_TEXT:
        raise ValueError(f"Der Freitext darf höchstens {MAX_TEXT} Zeichen enthalten.")
    return value if value and value.strip() else None


def _entry(version, kind, content, **values):
    return {"kind": kind, "content": content, "tree": VERSION, "features": FEATURE_VERSION, "product_version": version.version, **values}


def answer(version, entries, question, value, content=None):
    """Geprüfter Eintrag. Möglich sind die nächste Frage und die Korrektur einer schon beantworteten."""
    facts, following = current(entries), next_question(version, current(entries))
    if not isinstance(question, str) or question not in facts and (following is None or question != following.feature):
        raise ValueError("Diese Frage ist gerade nicht offen. Bitte den Schaden neu öffnen.")
    asked = QUESTIONS[question]
    labels = dict((*asked.options, (coverage.UNKNOWN, UNKNOWN_LABEL)))
    if not isinstance(value, str) or value not in labels:
        raise ValueError("Bitte eine der vorgegebenen Antworten auswählen.")
    return _entry(version, "answer", _free_text(content), question=question, question_text=asked.text, answer=value, answer_text=labels[value])


def complete(version, entries, content=None):
    if status(entries) != "open":
        raise ValueError("Es gibt keine neuen Antworten." if entries else "Bitte zuerst die Fragen beantworten.")
    if next_question(version, current(entries)):
        raise ValueError("Bitte zuerst alle Fragen beantworten.")
    return _entry(version, "completion", _free_text(content))
