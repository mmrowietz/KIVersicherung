"""Hinweis auf weitere Wege in Schreiben, die den Kunden belasten. Vor einem echten Betrieb rechtlich zu prüfen."""
from ..disputes.journal import RULES

VERSION = "rechtsbehelf-demo-v1"
FURTHER = ("Unabhängig davon können Sie sich an eine Schlichtungsstelle oder die Versicherungsaufsicht wenden oder vor Gericht klagen. "
           "Schlichtungsstelle und Aufsichtsbehörde sind für die Demo nicht festgelegt.")


def notice(where="im Kundenportal unter „Einsprüche“ oder mit einem Schreiben an uns"):
    return ["", "Sind Sie nicht einverstanden?",
            f"Sie können ohne besondere Form Einspruch einlegen, {where}. Wir bestätigen den Eingang und antworten innerhalb von "
            f"{RULES.answer_days} Tagen. Zuständig ist eine Person, die an der Entscheidung nicht beteiligt war.",
            FURTHER, f"Fassung dieses Hinweises: {VERSION}"]


_EFFECTS = {
    "invoice": "Bis zur Klärung mahnen wir den bestrittenen Betrag nicht und kündigen deswegen nicht.",
    "dunning_notice": "Bis zur Klärung mahnen wir die Beträge aus dieser Mahnung nicht weiter und kündigen deswegen nicht.",
    "insurer_cancellation": "Der Einspruch hält die Kündigung nicht auf. Solange Ihr Vertrag noch läuft, bearbeiten wir ihn vorrangig.",
    "application_refusal": "Bis zu einer neuen Entscheidung besteht kein Versicherungsschutz aus diesem Antrag."}


def _subject(item):
    return "Beschwerde" if item["decision_kind"] == "complaint" else "Einspruch"


_TITLES = {"receipt": "Eingangsbestätigung", "withdrawal": "Rücknahme bestätigt", "question": "Rückfrage", "interim": "Zwischenbescheid",
           "decision": "Entscheidung", "proceeding": "Ergebnis des Verfahrens"}
_RESULTS = {
    "granted": "Sie haben recht. Wir helfen Ihrem Anliegen ab.", "partly_granted": "Wir helfen Ihrem Anliegen teilweise ab.",
    "rejected": "Wir haben unsere Entscheidung geprüft und bleiben dabei.", "settled": "Wir haben uns mit Ihnen auf eine Lösung geeinigt."}


def title(item, write):
    start = _TITLES[write]
    return f"{start}: Ihr{'e' if _subject(item) == 'Beschwerde' else ''} {_subject(item)} {item['number']}"


def _answer(item, about, content, outcome, remedy, agreed_on):
    """Antwort mit Ergebnis, Begründung und weiteren Wegen. Die interne Bewertung bleibt ungenannt."""
    return [_RESULTS[outcome], about, *([f"Sie haben der Lösung am {agreed_on} zugestimmt."] if agreed_on else []),
            *(["", "Das ändert sich:", *remedy] if remedy else []), "", "Begründung:", content,
            *(["", "Der Schutz vor Mahnungen endet. Vor einer Kündigung wegen eines noch offenen Betrags haben Sie erneut mindestens zwei Wochen Zeit zu zahlen."]
              if item["decision_kind"] in ("invoice", "dunning_notice") else []),
            *([] if outcome == "granted" else [
                "", "Sind Sie weiter nicht einverstanden?",
                "Mit neuen Tatsachen können Sie sich jederzeit wieder an uns wenden. Darüber entscheidet dann eine andere Person.", FURTHER])]


def _proceeding(item, about, found, content, remedy):
    """Ende oder Umsetzung eines Verfahrens außerhalb des Hauses."""
    where = f"{found['kind_label']}, {found['body']}" + (f", Aktenzeichen {found['reference']}" if found["reference"] else "")
    return [about, f"Verfahren: {where}", f"Ergebnis: {found['outcome_label']}.", *(["", "Das ändert sich:", *remedy] if remedy else []),
            *(["", "Erläuterung:", content] if content else []),
            *(["", "Das Urteil ist noch nicht rechtskräftig. Entscheidet ein höheres Gericht anders, können wir Leistungen zurückfordern."] if found["provisional"] else []),
            *(["", "Der Schutz vor Mahnungen endet. Vor einer Kündigung wegen eines noch offenen Betrags haben Sie erneut mindestens zwei Wochen Zeit zu zahlen."]
              if item["decision_kind"] in ("invoice", "dunning_notice") and not found["protected"] else [])]


def lines(item, decision, write, today, *, content=None, due_on=None, outcome=None, remedy=(), agreed_on=None, proceeding=None):
    """Text eines Schreibens. ``write`` ist einer der Schlüssel in ``_TITLES``, ``remedy`` beschreibt die ausgeführte Abhilfe."""
    word, own = _subject(item), "Ihre" if item["decision_kind"] == "complaint" else "Ihren"
    about = f"Es geht um: {decision.label}" + (f", vom {decision.day}." if decision.day else ".")
    if write == "decision":
        return _answer(item, about, content, outcome, remedy, agreed_on)
    if write == "proceeding":
        return _proceeding(item, about, proceeding, content, remedy)
    if write == "question":
        return [about, "Damit wir entscheiden können, brauchen wir noch Angaben von Ihnen:", content, "",
                f"Antworten Sie im Kundenportal unter „Einsprüche“ oder mit einem Schreiben an uns. Nennen Sie dabei {item['number']}.",
                f"Unsere Antwort erhalten Sie weiterhin bis zum {item['due_on']}."]
    if write == "interim":
        return [about, "Wir brauchen für unsere Antwort länger als angekündigt.", f"Grund: {content}", f"Sie erhalten unsere Antwort bis zum {due_on}.",
                "Bis dahin bleibt der Schutz aus Ihrem laufenden Fall bestehen.", "", FURTHER]
    if write == "withdrawal":
        return [f"Sie haben {own} {word} zurückgenommen. Der Fall ist damit beendet.", about,
                *(["Der Schutz vor Mahnungen endet. Vor einer Kündigung wegen dieses Betrags haben Sie erneut mindestens zwei Wochen Zeit zu zahlen."]
                  if item["decision_kind"] in ("invoice", "dunning_notice") else []),
                "Mit neuen Angaben können Sie sich jederzeit wieder an uns wenden."]
    return [f"Wir haben {own} {word} am {item['received_on']} erhalten.", about,
            f"Wir antworten bis zum {item['due_on']}." if item["due_on"] >= today else "Die übliche Antwortfrist ist schon abgelaufen. Wir bearbeiten den Fall vorrangig.",
            *([_EFFECTS[item["decision_kind"]]] if item["decision_kind"] in _EFFECTS else []),
            "Weitere Angaben können Sie jederzeit nachreichen.", "", FURTHER]
