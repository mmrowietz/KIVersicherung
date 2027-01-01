"""Schutz von Kundentexten vor einer Anfrage an ein Modell: Hinweise auf Gesundheit erkennen und Angaben zur Person schwärzen."""
import re

# Absichtlich streng. Ein falscher Treffer kostet nur die Auswertung, ein übersehener gäbe Gesundheitsdaten an ein Modell (E36).
HEALTH = re.compile(
    r"verletz|verwundet|wunde|arzt|ärzt|krank|klinik|schmerz|blut(?:et|ung|ig|erguss)|diagnos|(?<!ko)operation|operier|narbe|behinder|schwanger|medikament|therap|allerg|"
    r"depress|pflegegrad|pflegebedürftig|rollstuhl|hörgerät|prothese|knochen|(?:bein|arm|rippen|finger|nasen|schädel|hand)bruch|gehirnersch|prellung|verstauch|bewusstlos|"
    r"gestorben|verstorben|getötet|tödlich", re.IGNORECASE)
_NUMBERS = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+|\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b|(?<!\w)\+?\d(?:[ /-]?\d){7,}(?!\w)")
PERSON = ("first_name", "last_name", "street", "postal_code", "email")  # Angaben des Kunden, die geschwärzt werden


def mask(text, known):
    """Ersetzt bekannte Angaben zur Person durch gleich viele Zeichen. Die Fundstellen im Original bleiben dadurch gültig."""
    hide = lambda found: "█" * len(found.group())
    for value in sorted({value.strip() for value in known if value and len(value.strip()) > 2}, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(value)}(?!\w)", hide, text)
    return _NUMBERS.sub(hide, text)
