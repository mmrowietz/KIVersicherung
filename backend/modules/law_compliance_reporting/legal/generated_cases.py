"""Testfälle, die ein Modell für den Rechtsagenten erzeugt. Aufbau und Auswertung sind dieselben wie bei den festen Prüffällen.

Gesetz, Urteile und Abläufe müssen erfunden sein. Damit sind die Fälle öffentlich und dürfen an jeden erlaubten Weg.
"""
import json
from dataclasses import asdict

from ...ai import requests
from ...ai.requests import find_quote
from . import agent, model_cases, reviews
from .interpretations import MIN_TEXT

AREAS = {"review": "Rechtsagent: Prüfaufträge", "interpretation": "Rechtsagent: Interpretationen"}
NONE = "none"  # Wahrheitswert einer Interpretation, zu der keine Quelle eine Aussage trägt
_START = ("Du erstellst Testfälle, mit denen andere Sprachmodelle geprüft werden. Antworte auf Deutsch, nur als JSON nach dem vorgegebenen Schema.\n"
          "- Erfinde alle Vorschriften, Gerichte und Abläufe. Nutze keine echten Gesetze, Urteile, Personen oder Unternehmen.\n"
          "- Die richtige Antwort muss eindeutig allein aus dem Fall folgen, Vorwissen darf nicht helfen.\n"
          "- Mische leichte und schwierige Fälle. „careful“ kennzeichnet Fälle, in denen eine falsche Antwort besonders schädlich wäre.\n"
          "- „quote“ ist ein zeichengetreuer Auszug, der die richtige Antwort belegt. „reasoning“ begründet sie.\n")
_RULES = {
    "review": _START + "- Je Fall eine Vorschrift und ein Schritt eines Versicherungsablaufs.\n- expected: " + ", ".join(f"{code} ({name})" for code, name in reviews.RESULTS.items()) +
              ". „quote“ stammt aus der Vorschrift.",
    "interpretation": _START + f"- Je Fall eine Vorschrift und zwei bis drei Leitsätze erfundener Gerichte.\n- expected: die Nummer (Q1, Q2, Q3) des Leitsatzes, der als einziger eine Auslegung "
                      f"der Vorschrift trägt, oder {NONE}, wenn keiner eine trägt. „quote“ stammt aus diesem Leitsatz, bei {NONE} bleibt es leer."}


def answers(area):
    """Mögliche richtige Antworten mit Bezeichnung."""
    return dict(reviews.RESULTS) if area == "review" else {"Q1": "Leitsatz Q1", "Q2": "Leitsatz Q2", "Q3": "Leitsatz Q3", "": "Keine Aussage"}


def generation_request(area, count, number):
    """Anfrage nach ``count`` Fällen. ``number`` unterscheidet die Anfragen eines Laufs, sonst wiederholen manche Modelle sich."""
    law = requests.object_schema(name=agent._TEXT, title=agent._TEXT, text=agent._TEXT)
    fields = {"provision": law, "reasoning": agent._TEXT, "quote": agent._TEXT, "careful": {"type": "boolean"}}
    if area == "review":
        fields |= {"point": agent._TEXT, "expected": {"type": "string", "enum": list(reviews.RESULTS)}}
    else:
        fields |= {"sources": {"type": "array", "minItems": 2, "maxItems": 3, "items": requests.object_schema(court=agent._TEXT, text=agent._TEXT)},
                   "expected": {"type": "string", "enum": ["Q1", "Q2", "Q3", NONE]}}
    schema = requests.object_schema(cases={"type": "array", "maxItems": count, "items": requests.object_schema(**fields)})

    def read(answer):
        items = requests.fields(answer, ("cases",))["cases"]
        if not isinstance(items, list):
            raise ValueError("Die Antwort hat nicht den verlangten Aufbau.")
        return items[:count]
    return requests.Request(requests.messages(_RULES[area], {"anzahl": count, "teil": number}), schema, read)


def _text(value, least=1):
    if not isinstance(value, str) or not least <= len(value.strip()) <= agent.MAX_SOURCE:
        raise ValueError("Ein Text des Falls fehlt oder ist zu lang.")
    return value.strip()


def check(area, item):
    """Prüft einen erzeugten Fall und liefert ihn mit Wahrheitswert. Unbrauchbare Fälle werden verworfen, nicht repariert."""
    if not isinstance(item, dict) or not isinstance(item.get("provision"), dict) or not isinstance(item.get("careful"), bool):
        raise ValueError("Der Fall hat nicht den verlangten Aufbau.")
    law = [_text(item["provision"].get(name)) for name in ("name", "title")] + [_text(item["provision"].get("text"), MIN_TEXT)]
    expected, quote = item.get("expected"), item.get("quote")
    case = {"provision": law, "reasoning": _text(item.get("reasoning")), "careful": item["careful"]}
    if area == "review":
        if expected not in reviews.RESULTS:
            raise ValueError("Das erwartete Ergebnis ist unbekannt.")
        case |= {"point": _text(item.get("point"), MIN_TEXT), "expected": expected}
        proof = law[2]
    else:
        sources = item.get("sources")
        if not isinstance(sources, list) or not 2 <= len(sources) <= 3 or not all(isinstance(entry, dict) for entry in sources):
            raise ValueError("Ein Fall braucht zwei bis drei Leitsätze.")
        case |= {"sources": [[_text(entry.get("court")), _text(entry.get("text"), MIN_TEXT)] for entry in sources],
                 "careful": item["careful"] or expected == NONE, "expected": "" if expected == NONE else expected}
        if case["expected"] not in ("", *[f"Q{number}" for number in range(1, len(sources) + 1)]):
            raise ValueError("Die erwartete Quelle gibt es nicht.")
        proof = case["sources"][int(case["expected"][1:]) - 1][1] if case["expected"] else ""
    if case["expected"] == "" or expected == "not_applicable":
        return case | {"quote": ""}
    if not find_quote(_text(quote), proof):
        raise ValueError("Das Zitat zum Wahrheitswert steht nicht wörtlich im Fall.")
    return case | {"quote": quote.strip()}


def question(area, case):
    """Anfrage an ein zu prüfendes Modell und Auswertung. Die Anfrage enthält weder Wahrheitswert noch Begründung."""
    if area == "review":
        item = model_cases.ReviewCase("erzeugt", (tuple(case["provision"]),), case["point"], case["expected"])
    else:
        item = model_cases.SourceCase("erzeugt", tuple(case["provision"]), tuple(map(tuple, case["sources"])), case["expected"])
    return model_cases.question(item)
