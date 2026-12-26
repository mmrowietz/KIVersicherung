"""Stand eines Angebots. Er folgt aus Annahme und Gültigkeit und wird nicht gespeichert. Die Gültigkeit legt die Produktversion fest."""
STATES = {"open": "Offen", "accepted": "Angenommen", "expired": "Abgelaufen"}


def state(offer, today):
    return "accepted" if offer["application_id"] else "expired" if offer["valid_until"] < today else "open"
