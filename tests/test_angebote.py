"""Angebote: festgehaltener Beitrag, Gültigkeit und Annahme durch höchstens einen Antrag."""
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from dataclasses import replace
from contextlib import closing
from datetime import timedelta
from unittest.mock import patch

from business_time import today
from api_client import USERS, agree, request
from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.database import applications as store
from backend.database import application_store
from backend.jobs import erasure
from backend.modules.customers.privacy import inventory
from backend.modules.products import catalog
from backend.modules.products.demo_tariff import DEMO_VERSION, EXTENDED_DEMO_VERSION
from backend.modules.products.offer_rules import OfferRules
from backend.processes.policy_issuance import service as issuance

TODAY = today()
START = str(TODAY + timedelta(days=60))
INPUTS = {"postal_code": "10115", "birth_date": "1990-05-01", "family": "Single", "children": 1}
PERSON = {key: value for key, value in DEMO_CUSTOMER.items() if key != "postal_code"}


class OfferCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        use_empty_store()

    def offer(self, **changes):
        return issuance.offer({"inputs": INPUTS, "effective_at": START, **changes}, "internal", "anna")

    def rows(self, sql, *params):
        with closing(store.open_store()) as db:
            return [dict(row) for row in db.execute(sql, params)]

    def execute(self, sql, *params):
        with closing(store.open_store()) as db, db:
            db.execute(sql, params)

    def at(self, days):
        day = TODAY + timedelta(days=days)
        return patch("backend.database.clock.utc_now", return_value=f"{day}T10:00:00.000000+00:00")


class QuoteTests(OfferCase):
    """Der Beitrag vor dem Antrag ist derselbe wie im Antrag."""
    def quote(self, **changes):
        body = {"product": DEMO_VERSION.product.id, "version": DEMO_VERSION.version, "inputs": INPUTS, **changes}
        answer = request("/api/public/products/quote", body)
        return answer.status, answer.json()

    def test_premium_uses_the_age_at_the_start(self):
        born = TODAY.replace(year=TODAY.year - 40, day=min(TODAY.day, 28)) + timedelta(days=20)  # Der Geburtstag liegt vor dem Beginn.
        inputs = dict(INPUTS, birth_date=str(born))
        status, found = self.quote(inputs=inputs, effective_at=START)
        documents = issuance.information({"inputs": inputs, "effective_at": START}, "public")
        self.assertEqual((status, found["premium"]), (200, documents["premium"]))
        self.assertEqual(found["premium"], self.offer(inputs=inputs)["quote"]["premium"])
        with closing(sqlite3.connect(os.path.join(os.environ["KIV_DATA_DIR"], "calculations.db"))) as db:
            self.assertEqual(db.execute("SELECT age FROM premium_calculations WHERE id = ?", (found["calculation_id"],)).fetchone()[0], 40)

    def test_start_is_optional_but_checked(self):
        self.assertEqual(self.quote()[0], 200)
        for changes in ({"effective_at": str(TODAY - timedelta(days=1))}, {"effective_at": ""}, {"extra": 1}, {"version": "demo-0"}):
            with self.subTest(changes):
                self.assertEqual(self.quote(**changes)[0], 400)


class RuleTests(unittest.TestCase):
    def test_validity_ends_after_thirty_days_or_at_the_start(self):
        self.assertEqual(DEMO_VERSION.offer_rules.valid_until("2027-01-01", "2027-06-01"), "2027-01-31")
        self.assertEqual(DEMO_VERSION.offer_rules.valid_until("2027-01-01", "2027-01-10"), "2027-01-10")
        self.assertEqual(DEMO_VERSION.offer_rules.valid_until("2027-01-01", "2027-01-01"), "2027-01-01")
        with self.assertRaises(ValueError):
            DEMO_VERSION.offer_rules.valid_until("2027-01-02", "2027-01-01")
        for args in (("", 30), ("x", 0), ("x", "30")):
            with self.assertRaises(ValueError):
                OfferRules(*args)


class OfferTests(OfferCase):
    def test_each_product_version_decides_how_long_an_offer_is_valid(self):
        old = self.offer()
        changed = {("phv-demo", "demo-2"): replace(DEMO_VERSION, offer_rules=OfferRules("neu-v2", 7)),
                   ("phv-demo", "demo-3"): replace(EXTENDED_DEMO_VERSION, offer_rules=None)}
        with patch.dict(catalog.VERSIONS, changed):
            new = self.offer()
            self.assertEqual(new["valid_until"], str(TODAY + timedelta(days=7)))
            with self.assertRaisesRegex(ValueError, "keine Angebote"):
                self.offer(version="demo-3")
            versions = {item["version"]: item["offer_valid_days"] for item in request("/api/public/product-catalog").json()["lines"][0]["products"][0]["versions"]}
            self.assertEqual(versions, {"demo-2": 7, "demo-3": None, "demo-4": 30})
            stored = {row["id"]: (row["ruleset"], row["valid_until"]) for row in self.rows("SELECT id, ruleset, valid_until FROM offers")}
        self.assertEqual(stored, {old["id"]: ("phv-offer-demo-v1", str(TODAY + timedelta(days=30))), new["id"]: ("neu-v2", new["valid_until"])})

    def test_offer_creates_no_customer_and_no_application(self):
        offer = self.offer(payment_frequency="monthly")
        self.assertEqual((offer["status"], offer["valid_until"], offer["payment_frequency"]),
                         ("open", str(TODAY + timedelta(days=30)), "monthly"))
        for table in ("customers", "applications", "identity_requests"):
            self.assertEqual(self.rows(f"SELECT 1 FROM {table}"), [])

    def test_acceptance_keeps_inputs_and_premium(self):
        end = str(TODAY + timedelta(days=425))
        offer = self.offer(payment_frequency="quarterly", effective_until=end)
        app = issuance.accept_offer(offer["id"], PERSON)
        listed = store.list_applications()[0]
        self.assertEqual((app["status"], listed["inputs"], listed["quote"]), ("issued", offer["inputs"], offer["quote"]))
        self.assertEqual((listed["effective_at"], listed["effective_until"], listed["payment_frequency"]), (START, end, "quarterly"))
        self.assertEqual(listed["customer"]["postal_code"], "10115")
        found = store.get_offer(offer["id"])
        self.assertEqual((found["status"], found["application_id"]), ("accepted", app["id"]))
        self.assertTrue(app["policy_id"])

    def test_same_result_as_a_direct_application(self):
        direct = issuance.submit({"inputs": INPUTS, "effective_at": START, "customer": DEMO_CUSTOMER})
        offer = self.offer()
        self.assertEqual((direct["inputs"], direct["quote"]), (offer["inputs"], offer["quote"]))

    def test_premium_stays_when_the_tariff_is_no_longer_sold(self):
        offer = self.offer()
        with patch("backend.processes.policy_issuance.service.new_business_version", side_effect=ValueError), \
                patch("backend.modules.products.pricing.calculate_version", side_effect=ValueError):
            with self.assertRaises(ValueError):
                self.offer()
            self.assertEqual(issuance.accept_offer(offer["id"], PERSON)["quote"]["premium"], offer["quote"]["premium"])

    def test_invalid_offers_are_refused(self):
        for changes in ({"effective_at": str(TODAY - timedelta(days=1))}, {"effective_at": "2020-01-01"}, {"version": "demo-1"},
                        {"effective_until": START}, {"payment_frequency": "daily"}, {"customer": DEMO_CUSTOMER},
                        {"inputs": dict(INPUTS, birth_date=None)}, {"inputs": dict(INPUTS, postal_code="1")}, {"inputs": None},
                        {"inputs": dict(INPUTS, birth_date=str(TODAY.year - 95) + "-01-01")}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.offer(**changes)
        with self.assertRaises(ValueError):
            issuance.offer({"inputs": INPUTS, "effective_at": START, "effective_until": "2030-01-01"}, "public")
        self.assertEqual(self.rows("SELECT 1 FROM offers"), [])


class AcceptanceTests(OfferCase):
    def test_last_day_counts_and_expired_offer_stays_stored(self):
        first, second = self.offer(), self.offer()
        with self.at(30):
            self.assertEqual(issuance.accept_offer(first["id"], PERSON)["status"], "issued")
        with self.at(31):
            self.assertEqual(store.get_offer(second["id"])["status"], "expired")
            with self.assertRaisesRegex(ValueError, "gültig"):
                issuance.accept_offer(second["id"], PERSON)
        self.assertEqual((len(self.rows("SELECT 1 FROM offers")), len(self.rows("SELECT 1 FROM applications"))), (2, 1))

    def test_second_acceptance_is_refused_even_after_a_rejection(self):
        first, second = self.offer(), self.offer()
        issuance.accept_offer(first["id"], PERSON)
        self.assertEqual(issuance.accept_offer(second["id"], PERSON)["status"], "rejected")
        for offer in (first, second):
            with self.assertRaisesRegex(ValueError, "bereits einen Antrag"):
                issuance.accept_offer(offer["id"], dict(PERSON, first_name="Berta"))
        self.assertEqual(len(self.rows("SELECT 1 FROM applications")), 2)

    def test_parallel_acceptance_creates_one_application(self):
        offer, start, results = self.offer(), threading.Barrier(4), []

        def run(name):
            start.wait()
            try:
                results.append(issuance.accept_offer(offer["id"], dict(PERSON, first_name=name))["status"])
            except ValueError:
                results.append("refused")
        threads = [threading.Thread(target=run, args=(name,)) for name in ("Ada", "Berta", "Carla", "Dora")]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(sorted(results), ["issued", "refused", "refused", "refused"])
        self.assertEqual((len(self.rows("SELECT 1 FROM applications")), len(self.rows("SELECT 1 FROM customers"))), (1, 1))

    def test_failure_leaves_the_offer_open(self):
        offer = self.offer()
        with patch.object(application_store.identity, "candidates", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            issuance.accept_offer(offer["id"], PERSON)
        self.assertEqual((store.get_offer(offer["id"])["status"], self.rows("SELECT 1 FROM applications")), ("open", []))
        self.assertEqual(issuance.accept_offer(offer["id"], PERSON)["status"], "issued")

    def test_person_must_be_complete_and_cannot_change_the_offer(self):
        offer = self.offer()
        for person in (None, {}, DEMO_CUSTOMER, dict(PERSON, birth_date="1980-01-01"), dict(PERSON, email="x"),
                       {k: v for k, v in PERSON.items() if k != "city"}):
            with self.subTest(person=person), self.assertRaises(ValueError):
                issuance.accept_offer(offer["id"], person)
        self.assertEqual(store.get_offer(offer["id"])["status"], "open")

    def test_database_protects_terms_validity_and_acceptance(self):
        first, second = self.offer(), self.offer()
        app = issuance.accept_offer(first["id"], PERSON)["id"]
        other = issuance.submit({"inputs": INPUTS, "effective_at": START, "customer": dict(DEMO_CUSTOMER, last_name="Anders")})["id"]
        insert = "INSERT INTO offer_acceptances (offer_id, application_id, recorded_at, effective_at) VALUES (?, ?, ?, 'x')"
        for sql, params in (("UPDATE offers SET premium = '1.00'", ()), ("UPDATE offers SET valid_until = '2099-01-01'", ()),
                            (insert, (first["id"], other, str(TODAY))), (insert, (second["id"], app, str(TODAY))),
                            (insert, (second["id"], other, str(TODAY + timedelta(days=31)))),
                            ("UPDATE offer_acceptances SET application_id = ?", (other,))):
            with self.subTest(sql=sql[:40], params=params), self.assertRaises(sqlite3.IntegrityError):
                self.execute(sql, *params)


class OfferPrivacyTests(OfferCase):
    def test_old_offers_lose_their_personal_data(self):
        accepted, old = self.offer(), self.offer()
        with patch.object(store, "conclude", store.application_status):  # Ohne Vertrag entstehen keine Codes, die ebenfalls fällig würden.
            issuance.accept_offer(accepted["id"], PERSON)
        with self.at(120):
            self.assertEqual(erasure.preview("chefin")["items"], 0)
        with self.at(121):
            run = erasure.preview("chefin")
            self.assertEqual(run["items"], 1)
            self.assertEqual(erasure.approve(run["run_id"], "chefin")["erased"], 1)
            self.assertEqual(erasure.preview("chefin")["items"], 0)
            self.assertEqual(store.list_offers()["total"], 2)
        found = {row["id"]: row for row in self.rows("SELECT * FROM offers")}
        self.assertEqual((found[old["id"]]["postal_code"], found[old["id"]]["birth_date"], found[old["id"]]["premium"]),
                         (inventory.ERASED, None, old["quote"]["premium"]))
        self.assertEqual(found[accepted["id"]]["birth_date"], INPUTS["birth_date"])

    def test_accepted_offer_belongs_to_the_application(self):
        offer = self.offer()
        app = issuance.accept_offer(offer["id"], PERSON)
        names = {table["name"] for table in store.disclose(app["customer_id"], "Anfrage", "tester")["tables"]}
        self.assertLessEqual({"offers", "offer_acceptances"}, names)
        with closing(store.open_store()) as db, db:
            inventory.erase(db, inventory.Subject(customers=(app["customer_id"],), applications=(app["id"],)), ("application",))
        self.assertEqual(self.rows("SELECT birth_date, postal_code FROM offers"), [{"birth_date": None, "postal_code": inventory.ERASED}])


class OfferRouteTests(OfferCase):
    def test_public_offer_hides_birth_date_and_internal_results(self):
        body = {"product": "phv-demo", "version": "demo-2", "inputs": INPUTS, "effective_at": START}
        created = request("/api/public/offers", body)
        self.assertEqual(created.status, 200, created.wfile.getvalue())
        offer = created.json()
        path = "/api/public/offers/" + offer["reference"]
        shown = request(path).json()
        self.assertEqual(shown, offer)
        self.assertNotIn(INPUTS["birth_date"], json.dumps(shown))
        self.assertFalse({"damage_cost", "fixed_cost", "id", "recorded_by"} & set(shown))
        given = agree(request(path + "/information", {}).json())
        self.assertEqual(request(path + "/application", {"customer": PERSON}).status, 400)
        result = request(path + "/application", {"customer": PERSON, "consents": given})
        self.assertEqual((result.status, result.json()["status"], result.json()["premium"]), (200, "received", offer["premium"]))
        self.assertNotIn("customer_id", result.json())
        self.assertEqual(request(path).json(), {"reference": offer["reference"], "status": "accepted", "status_label": "Angenommen"})
        self.assertEqual(request(path + "/application", {"customer": PERSON}).status, 400)

    def test_unknown_offers_and_areas(self):
        for path in ("/api/public/offers/unbekannt", "/api/public/offers"):
            self.assertEqual(request(path).status, 404)
        self.assertEqual(request("/api/public/offers/unbekannt/application", {"customer": PERSON}).status, 404)
        self.assertEqual(request("/api/internal/offers", user=USERS["customer"]).status, 403)
        self.assertEqual(request("/api/public/offers", []).status, 400)

    def test_internal_offer_names_the_author(self):
        anna = dict(USERS["internal"], username="anna")
        offer = request("/api/internal/offers", {"inputs": INPUTS, "effective_at": START}, anna).json()
        self.assertEqual((offer["recorded_by"], offer["channel"]), ("anna", "internal"))
        path = f"/api/internal/offers/{offer['id']}/application"
        self.assertEqual(request(path, {"customer": PERSON, "premium": "1"}, anna).status, 400)
        app = request(path, {"customer": PERSON}, anna).json()
        listed = request("/api/internal/offers", user=anna).json()
        self.assertEqual((listed["total"], listed["offers"][0]["application_id"]), (1, app["id"]))


if __name__ == "__main__":
    unittest.main()
