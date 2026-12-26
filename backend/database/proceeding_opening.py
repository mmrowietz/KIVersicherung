"""Eröffnung eines Verfahrens in der Transaktion des Aufrufers: Zuständigkeit nach Regel, Reserve und Schutz vor doppelter Erfassung."""
from ..auth import service as auth
from ..modules.disputes import proceedings

ACTOR = "Regel"


def eligible(db, item):
    """Aktive Konten mit der Rolle ``legal``, die nicht für die Gegenseite zuständig sind, siehe ``proceedings.opposing``."""
    involved = proceedings.opposing(db, item)
    return [name for name in auth.staff_names("legal") if name not in involved]


def assign_by_rule(db, proceeding_id, recorded):
    """Person mit den wenigsten laufenden Verfahren. Ohne eine passende bleibt der Fall sichtbar offen."""
    item = proceedings.find(db, proceeding_id)
    staff = eligible(db, item)
    if item["assignee"] in staff:
        return False
    chosen = proceedings.least_busy(db, staff)
    if chosen:
        proceedings.add(db, proceeding_id, "assignment", ACTOR, recorded, assignee=chosen)
    return bool(chosen)


def start(db, owner, kind, details, actor, recorded, previous=None, item_ids=(), amounts=None):
    """``owner`` nennt Einspruch, Schaden oder Forderungssache, bei einer Abwehr dazu geschädigte Person, Forderung und in ``item_ids`` die Teilschäden.

    ``amounts`` nennt bei einem eigenen Verfahren den eingereichten Betrag je Forderung.
    """
    known = (proceedings.of_claim(db, owner["claim_id"]) if "claim_id" in owner else proceedings.of_recovery(db, owner["recovery_id"])
             if "recovery_id" in owner else proceedings.of_dispute(db, owner["dispute_id"]))
    if any(item["state"] != "ended" and (item["kind"], item["body"], item["reference"]) == (kind, details["body"], details["reference"]) for item in known):
        raise ValueError("Dieses Verfahren ist bereits gespeichert.")
    proceeding_id = proceedings.create(db, owner, kind, details, actor, recorded, previous)
    proceedings.link_items(db, proceeding_id, item_ids, actor, recorded)
    proceedings.link_amounts(db, proceeding_id, amounts or {}, actor, recorded)
    assign_by_rule(db, proceeding_id, recorded)
    proceedings.update_reserve(db, proceeding_id, recorded)
    return proceeding_id
