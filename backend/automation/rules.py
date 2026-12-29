"""Versionierte Entscheidungen über Vertragsereignisse.

Folgen entstehen bereits im auslösenden Vorgang. Die Regeln prüfen, ob sie vorliegen, und bereiten nichts erneut vor.
"""

RULESET = "policy-events-demo-v3"
ORIGINS = {"regular": "Regulärer Vorgang", "correction": "Korrektur", "import": "Import"}
LABELS = {
    "PolicyIssued": "Vertrag erstellt",
    "PolicyApplicationRevoked": "Vertrag widerrufen",
    "PolicyCancelled": "Vertrag beendet",
    "PolicyCancellationWithdrawn": "Beendigung zurückgenommen",
    "PolicyChanged": "Vertrag geändert",
    "PolicyRenewed": "Vertrag verlängert",
    "PolicyChangeRevised": "Änderung neu bewertet",
}
_LETTERS = ("endorsement", "policy", "holder_change", "premium_adjustment", "renewal")
# Je Ereignis Gruppen von Dokumentarten. Aus jeder Gruppe muss mindestens eine Art vorliegen.
EXPECTED = {
    "PolicyIssued": (("policy",), ("invoice",)),
    "PolicyApplicationRevoked": (("withdrawal",),),
    "PolicyCancelled": (("cancellation", "death", "reinstatement"),),
    "PolicyCancellationWithdrawn": (("reinstatement",),),
    "PolicyChanged": (("endorsement", "policy", "premium_adjustment"),),
    "PolicyRenewed": (("renewal",),),
    "PolicyChangeRevised": ((*_LETTERS, "cancellation", "death", "reinstatement"),),
}
CUSTOMER_CHANGES = ("family", "address", "tariff", "holder")


MISSING_DOCUMENT = "Zum Vorgang fehlt ein erwartetes Dokument."


def decide(kind, origin, documents=(), lapsed=None):
    """``documents``: Dokumentarten desselben Vorgangs. ``lapsed``: Art einer dadurch entfallenen Änderung."""
    if kind not in EXPECTED:
        return "manual_review", "review", "Für diesen Ereignistyp ist keine Regel definiert."
    if origin not in ("regular", "correction"):
        return "manual_review", "review", "Import oder Sonderfall erfordert fachliche Prüfung."
    if not all(set(group) & set(documents) for group in EXPECTED[kind]):
        return "manual_review", "review", MISSING_DOCUMENT
    if lapsed in CUSTOMER_CHANGES:
        return "manual_review", "review", "Eine vom Kunden veranlasste Änderung ist entfallen. Kein Schreiben weist darauf hin."
    return "none", "completed", "Alle erwarteten Dokumente sind im Vorgang entstanden."
