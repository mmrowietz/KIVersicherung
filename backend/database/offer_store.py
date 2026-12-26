"""Angebote speichern, anzeigen und in der Transaktion des Antrags annehmen."""
from contextlib import closing
from uuid import uuid4

from . import application_calculations as calculations
from . import clock
from .store import open_store
from ..modules.offers import repository as offers
from ..modules.offers import service
from ..modules.products.catalog import product_version

LIMIT = 100


class UnknownOffer(ValueError):
    pass


def _described(row, today):
    calculation = calculations.unpack(row)
    state = service.state(row, today)
    return {**{key: row[key] for key in ("id", "recorded_at", "effective_at", "effective_until", "valid_until", "channel",
                                         "recorded_by", "payment_frequency", "application_id")},
            "inputs": calculation["inputs"], "quote": calculation["quote"], "status": state, "status_label": service.STATES[state]}


def create_offer(inputs, quote, start, *, end=None, payment_frequency="yearly", channel, actor=None, path=None):
    product = product_version(quote["product"], quote["version"])
    product.payment_plan_rules.surcharge(payment_frequency)
    if product.offer_rules is None:
        raise ValueError("Zu dieser Produktversion gibt es keine Angebote.")
    recorded = clock.utc_now()
    offer = {"id": str(uuid4()), "recorded_at": recorded, "effective_at": start, "effective_until": end,
             "valid_until": product.offer_rules.valid_until(clock.business_day(recorded), start), "channel": channel, "recorded_by": actor,
             "ruleset": product.offer_rules.version, "payment_frequency": payment_frequency}
    with closing(open_store(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        offers.insert(db, offer, inputs, quote)
        return _described(offers.by_id(db, offer["id"]), clock.business_day(recorded))


def get_offer(offer_id, path=None):
    with closing(open_store(path)) as db:
        row = offers.by_id(db, offer_id)
        if row is None:
            raise UnknownOffer("Angebot nicht gefunden.")
        return _described(row, clock.today())


def list_offers(path=None):
    with closing(open_store(path)) as db:
        today = clock.today()
        return {"offers": [_described(row, today) for row in offers.latest(db, LIMIT)],
                "total": db.execute("SELECT COUNT(*) FROM offers").fetchone()[0]}


def require_open(offer):
    if offer["status"] != "open":
        raise ValueError({"accepted": "Zu diesem Angebot gibt es bereits einen Antrag.",
                          "expired": f"Das Angebot war bis zum {offer['valid_until']} gültig."}[offer["status"]])


def accept(db, offer_id, application_id, recorded):
    """Prüft das Angebot unter der Schreibsperre des Antrags erneut und verbraucht es."""
    row = offers.by_id(db, offer_id)
    if row is None:
        raise UnknownOffer("Angebot nicht gefunden.")
    require_open(_described(row, clock.business_day(recorded)))
    offers.accept(db, offer_id, application_id, recorded)
