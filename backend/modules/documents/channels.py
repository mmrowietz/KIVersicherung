"""Versandwege. Beide sind lokal: Das Portal zeigt gespeicherte Dokumente ohnehin an, die Post ist simuliert.

Ein Weg erhält die Auftragsnummer als Schlüssel gegen doppelte Annahme und das Dokument. Er meldet Fehler als Ausnahme.
"""
LABELS = {"portal": "Kundenportal", "post": "Post"}


def _portal(key, document):
    """Keine weitere Handlung nötig. Den Hinweis per E-Mail sendet ``mail_store`` vorher."""


def _post(key, document):
    """Simuliert, es entsteht kein Brief."""


SENDERS = {"portal": _portal, "post": _post}


def send_with_proof(key, document):
    """Brief mit Zustellnachweis. Simuliert, es entsteht kein Brief."""


def proof_of(key, sent_on):
    """Tag der Zustellung laut Post, ``None`` ohne Rückmeldung. Die Simulation meldet den Tag des Versands."""
    return sent_on
