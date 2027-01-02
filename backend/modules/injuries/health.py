"""Gesundheitsakte: Arten von Einträgen, Einwilligungen und wer lesen darf. Die Daten liegen in ``health.db``."""
from ...database.clock import effective_date
from ..claims import models

VERSION = "gesundheitsakte-demo-v1"
MAX_TEXT = 4000
ENTRIES = {"injury": "Verletzung", "treatment": "Behandlung", "outlook": "Dauerfolgen und Prognose", "earnings": "Erwerbsfähigkeit", "needs": "Vermehrte Bedürfnisse", "other": "Sonstiges"}
SCOPES = {"single": "Nur diese Anfrage", "general": "Alle Anfragen zu diesem Schaden"}
ORIGINS = {"injured": "Von der verletzten Person", "provider": "Von Arzt, Krankenhaus oder anderer Stelle"}
# Wonach das Protokoll Zugriffe unterscheidet
ACTIONS = {"open": "Akte angelegt", "read": "Akte gelesen", "entry": "Angaben ergänzt", "consent": "Einwilligung erfasst", "withdrawal": "Widerruf erfasst", "members": "Zuständige geändert",
           "upload": "Unterlage gespeichert", "download": "Unterlage geöffnet", "release": "Unterlage für ein Gutachten freigegeben"}
NOTICE = ("Der Versicherer darf Gesundheitsdaten nur mit Ihrer Einwilligung bei Ärzten, Krankenhäusern und anderen Stellen erheben. Sie können einer Erhebung widersprechen, die Einwilligung jederzeit "
          "widerrufen und verlangen, dass wir vor jeder einzelnen Anfrage fragen (§ 213 VVG).")


def text(value, label):
    return models.text(value, label, MAX_TEXT, required=True)


def read_entry(kind, content):
    if kind not in tuple(ENTRIES):
        raise ValueError("Bitte eine Art der Angabe wählen.")
    return {"kind": kind, "content": text(content, "Der Text")}


def read_consent(scope, source, informed_on, given_on, today):
    """Vor der Einwilligung steht der Hinweis auf die Rechte nach § 213 VVG."""
    if scope not in tuple(SCOPES):
        raise ValueError("Bitte den Umfang der Einwilligung wählen.")
    informed_on, given_on = effective_date(informed_on), effective_date(given_on)
    if not informed_on <= given_on <= today:
        raise ValueError("Die verletzte Person ist vor ihrer Einwilligung über ihre Rechte zu informieren. Beide Tage liegen nicht in der Zukunft.")
    return {"scope": scope, "source": models.text(source, "Arzt, Krankenhaus oder andere Stelle", models.MAX_SHORT, required=True), "informed_on": informed_on, "given_on": given_on}


def usable(consent):
    """Warum diese Einwilligung keine weitere Unterlage erlaubt, oder ``None``."""
    if consent["ended_at"]:
        return "Die Einwilligung ist widerrufen. Von dieser Stelle dürfen keine weiteren Unterlagen kommen."
    if consent["scope"] == "single" and consent["documents"]:
        return "Diese Einwilligung galt nur für eine Anfrage. Für weitere Unterlagen ist eine neue nötig."
    return None
