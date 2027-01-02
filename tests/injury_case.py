"""Ausgangslage für Tests zu Personenschäden: Schaden in Prüfung durch ``anna``, besetztes Amt ``vera``, Zulassungen und Zustimmung der Geschäftsleitung."""
from contextlib import closing
from datetime import timedelta
from unittest.mock import patch

from api_client import request
from business_time import today
import large_loss
from test_schadenzahlung import PaymentCase
from backend.database import annuity_store, expert_store, health_store, injury_store
from backend.database.store import open_store
from backend.jobs import bank_sample
from backend.modules.governance import journal as governance

TODAY = today()
IBAN, OTHER_IBAN = bank_sample.PAYERS[0], bank_sample.PAYERS[1]
STAFF = ("anna", "bernd", "carla", "vera")
INTERNAL = {name: {"username": name, "roles": ["internal"], "customer_id": None} for name in STAFF}
LEADERS = {name: {"username": name, "roles": ["internal", "management"], "customer_id": None} for name in ("lena", "max")}
USERS = INTERNAL | LEADERS | {"rita": {"username": "rita", "roles": ["audit"], "customer_id": None}}
BASE = "/api/internal/injuries"


def ahead(days):
    return str(TODAY + timedelta(days=days))


class InjuryMixin:
    """Braucht die Helfer aus ``PaymentCase``."""
    def setUp(self):
        super().setUp()
        holder = patch.object(governance, "holder", lambda db, function, day: "vera" if function == "actuarial" else None)
        holder.start()
        self.addCleanup(holder.stop)

    def injury(self, *more, day=100):
        return self.confirmed(self.reviewed("personal_injury", *more, day=day, claimant="Nora Nachbarin"))

    def allow(self, claim, up_to):
        """Vorlage und Zustimmung bis zu diesem Betrag."""
        large_loss.allow(claim["id"], up_to, claim["reviewer"] or "anna")

    # Gesundheitsakte
    def admit(self, *people):
        for person in people:
            health_store.admit(person, "admitted", "Unterwiesen", "lena", STAFF)

    def file(self, **more):
        self.admit("anna")
        claim = self.injury(**more)
        health_store.open_case(claim["id"], 1, "anna")
        return claim

    # Renten
    def annuity(self, claim, monthly="100", starts_on=None, ends_on=None, actor="anna", name="Nora Nachbarin"):
        annuity_store.propose(claim["id"], 1, name, IBAN, monthly, starts_on or str(TODAY), ends_on, "Gutachten liegt vor", actor)
        return self.annuities(claim)[-1]

    def annuities(self, claim):
        with closing(open_store()) as db:
            return annuity_store.annuities.of_claim(db, claim["id"], str(TODAY))

    def reserve(self, item, amount="9000"):
        return annuity_store.confirm_reserve(item["id"], amount, "Sterbetafel und Rechnungszins", "vera")

    def decide_open(self, item, outcome="approved", reason=None, actor="bernd"):
        return annuity_store.decide(item["id"], item["open_decision"]["id"], outcome, reason, actor)

    def running(self, claim=None, **more):
        return self.decide_open(self.reserve(self.annuity(claim or self.injury(), **more)))

    # Sachverständige
    def expert(self, name="Gutachterbüro Nord", field="property", **more):
        expert_store.admit(**{"name": name, "field": field, "contact": "büro@example.invalid", "iban": OTHER_IBAN, "qualification": "Öffentlich bestellt",
                              "independence": "Keine Verbindung", "privacy": "Vertrag geprüft", **more}, actor="lena")

    def order(self, **more):
        return {"field": "property", "questions": ["repair_cost"], "facts": "Eine Vase fiel beim Umzug auf den Boden.", "fee": "800", "due_on": ahead(20), "documents": [], **more}

    def commission(self, claim, position=1, actor="anna", **more):
        data = self.order(**more)
        found = expert_store.preview(claim["id"], position, data, actor)
        expert_store.commission(claim["id"], position, data, found["sha256"], actor)
        return self.commissions(claim)[0]

    def commissions(self, claim):
        return injury_store.of_claim(claim["id"], "anna")["commissions"]

    def call(self, path, user, body=None, **more):
        return request(f"{BASE}{path}", body, USERS[user], **more)


class InjuryCase(InjuryMixin, PaymentCase):
    pass
