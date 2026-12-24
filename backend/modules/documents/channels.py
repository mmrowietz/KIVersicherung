"""Versandwege. Beide sind lokal: Das Portal zeigt gespeicherte Dokumente ohnehin an, die Post ist simuliert.

Ein Weg erhält die Auftragsnummer als Schlüssel gegen doppelte Annahme und das Dokument. Er meldet Fehler als Ausnahme.
"""
LABELS = {"portal": "Kundenportal", "post": "Post"}


def _portal(key, document):
    """Keine weitere Handlung nötig. Eine Benachrichtigung per E-Mail fehlt."""


def _post(key, document):
    """Simuliert, es entsteht kein Brief."""


SENDERS = {"portal": _portal, "post": _post}
