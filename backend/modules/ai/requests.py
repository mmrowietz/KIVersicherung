"""Anfrage an ein Sprachmodell und wörtliche Zitate. Beides nutzen alle Anwendungen, die mit Modellen arbeiten."""
import json
import re
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Request:
    messages: tuple[dict, ...]
    schema: dict
    read: Callable  # Antwort des Modells zu geprüften Vorschlägen

    def again(self, answer, errors):
        """Zweiter Versuch mit den Gründen der Ablehnung."""
        text = "Diese Antwort wurde abgelehnt:\n" + "\n".join(f"- {error}" for error in errors) + "\nKorrigiere sie. Zitate müssen zeichengetreu im Feld „text“ stehen."
        return Request((*self.messages, {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)}, {"role": "user", "content": text}), self.schema, self.read)


def object_schema(**properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def messages(rules, data):
    return ({"role": "system", "content": rules}, {"role": "user", "content": json.dumps(data, ensure_ascii=False)})


def fields(value, names):
    if not isinstance(value, dict) or set(value) != set(names):
        raise ValueError("Die Antwort hat nicht den verlangten Aufbau.")
    return value


def find_quote(quote, text):
    """Beginn und Ende der wörtlichen Fundstelle. Nur Leerraum und Zeilenumbrüche dürfen abweichen, Wörter müssen vollständig sein."""
    found = re.search(r"(?<!\w)" + r"\s+".join(map(re.escape, quote.split())) + r"(?!\w)", text)
    return found and found.span()
