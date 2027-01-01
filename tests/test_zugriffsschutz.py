"""Anmeldung, Rollen, Kundentrennung und Herkunftsprüfung."""
import os
import tempfile
import unittest
from unittest.mock import patch

from api_client import consents, request
from holder_case import use_empty_store
from portal_confirmation import confirm
from second_factor import confirm_cookie
from backend.auth import service as auth
from backend.database import applications as store
from demo_customers import DEMO_CUSTOMER
from business_time import today

YEAR = today().year + 1  # Neue Anträge beginnen frühestens heute.
PASSWORD = "nur-ein-test-kennwort"
INPUTS = {"postal_code": "10115", "birth_date": "1990-05-01", "family": "Single", "children": 0}


class AccessTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        use_empty_store()
        auth.create_user("intern", PASSWORD, ["internal"])

    def login(self, username):
        handler = request("/api/auth/login", {"username": username, "password": PASSWORD})
        self.assertEqual(handler.status, 200)
        cookie = dict(handler.sent)["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        return confirm_cookie({"Cookie": cookie.split(";")[0]})

    def apply(self, **customer):
        handler = request("/api/public/applications", {"inputs": INPUTS, "effective_at": f"{YEAR}-01-01",
                                                       "consents": consents(INPUTS, f"{YEAR}-01-01"),
                                                       "customer": dict(DEMO_CUSTOMER, **customer)})
        self.assertEqual(handler.status, 200, handler.wfile.getvalue())
        return handler.json()

    def test_protected_areas_need_a_session_with_the_role(self):
        self.assertEqual(request("/api/internal/applications").status, 401)
        cookie = self.login("intern")
        self.assertEqual(request("/api/internal/applications", headers=cookie).status, 200)
        self.assertEqual(request("/api/technical/database", headers=cookie).status, 403)
        self.assertEqual(request("/api/customer/policies", headers=cookie).status, 403)
        request("/api/auth/logout", {}, headers=cookie)
        self.assertEqual(request("/api/internal/applications", headers=cookie).status, 401)

    def test_public_answer_reveals_nothing_about_existing_customers(self):
        first, second, similar = self.apply(), self.apply(), self.apply(first_name="Anders")
        for answer in (first, second, similar):
            self.assertEqual(answer["status"], "received")
            self.assertFalse({"customer_id", "customer", "policy_id", "reason"} & set(answer))
        self.assertEqual(request(f"/api/public/applications/{first['reference']}/issue", {}).status, 404)

    def test_customer_sees_and_changes_only_own_data(self):
        own = self.apply()
        other = self.apply(first_name="Fremd", last_name="Person", street="Nebenweg",
                           email="fremd@example.test")
        ids = {}
        for name, answer in (("own", own), ("other", other)):
            ids[name] = store.application_status(answer["reference"])
            self.assertEqual(ids[name]["status"], "issued")
        auth.create_user("kunde", PASSWORD, ["customer"], ids["own"]["customer_id"])
        customer = self.login("kunde")
        listed = request("/api/customer/policies?customer_id=" + ids["other"]["customer_id"], headers=customer).json()
        self.assertEqual([p["id"] for p in listed["policies"]], [ids["own"]["policy_id"]])
        self.assertEqual([c["id"] for c in request("/api/customer/customers", headers=customer).json()["customers"]],
                         [ids["own"]["customer_id"]])
        foreign = "/api/customer/policies/" + ids["other"]["policy_id"]
        self.assertEqual(request(foreign + "/history", headers=customer).status, 404)
        self.assertEqual(request(foreign + "/cancel", {"effective_at": f"{YEAR}-03-01", "reason": "customer_request"},
                                 headers=customer).status, 404)
        confirm(headers=customer)
        change = {"changes": {"email": "neu@example.test"}, "effective_at": f"{YEAR}-01-01", "reason": "Test"}
        self.assertEqual(request(f"/api/customer/customers/{ids['other']['customer_id']}/changes", change,
                                 headers=customer).status, 404)

    def test_foreign_origin_host_and_content_type_are_rejected(self):
        body = {"inputs": INPUTS, "effective_at": f"{YEAR}-01-01", "customer": DEMO_CUSTOMER}
        for headers in ({"Origin": "https://evil.example"}, {"Host": "evil.example"},
                        {"Content-Type": "text/plain"}):
            self.assertEqual(request("/api/public/applications", body, headers=headers).status, 403, headers)

    def test_repeated_failures_lock_the_account(self):
        for _ in range(auth.MAX_FAILURES):
            self.assertEqual(request("/api/auth/login", {"username": "intern", "password": "falsch"}).status, 401)
        self.assertEqual(request("/api/auth/login", {"username": "intern", "password": PASSWORD}).status, 401)

    def test_passwords_are_not_stored_in_clear_text(self):
        self.assertNotIn(PASSWORD.encode(), auth.auth_path().read_bytes())
        with self.assertRaises(ValueError):
            auth.create_user("kurz", "zu-kurz", ["internal"])
