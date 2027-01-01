"""Rolle admin: Kontenverwaltung, Schutz des letzten Admins, Protokoll und Passwortwechsel."""
import os
import tempfile
import unittest
from unittest.mock import patch

from api_client import request
from holder_case import use_empty_store
from second_factor import confirm_cookie
from backend.auth import service as auth

PASSWORD = "nur-ein-test-kennwort"
NEW_PASSWORD = "anderes-test-kennwort"


class AccountTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        use_empty_store()
        auth.create_user("chefin", PASSWORD, ["admin"])
        self.admin = self.login("chefin")

    def login(self, username, password=PASSWORD):
        handler = request("/api/auth/login", {"username": username, "password": password})
        self.assertEqual(handler.status, 200, handler.wfile.getvalue())
        return confirm_cookie({"Cookie": dict(handler.sent)["Set-Cookie"].split(";")[0]})

    def post(self, path, body, cookie=None):
        return request("/api/admin/" + path, body, headers=cookie or self.admin)

    def create(self, username="neu", roles=("internal",)):
        handler = self.post("accounts", {"username": username, "password": PASSWORD, "roles": list(roles)})
        self.assertEqual(handler.status, 200, handler.wfile.getvalue())

    def test_only_admin_reaches_account_management(self):
        auth.create_user("intern", PASSWORD, ["internal", "technical"])
        other = self.login("intern")
        self.assertEqual(request("/api/admin/accounts").status, 401)
        self.assertEqual(request("/api/admin/accounts", headers=other).status, 403)
        self.assertEqual(self.post("accounts", {"username": "boese", "password": PASSWORD, "roles": ["admin"]},
                                   other).status, 403)
        self.assertEqual(request("/api/internal/applications", headers=self.admin).status, 403)

    def test_start_password_must_be_changed_first(self):
        self.create()
        cookie = self.login("neu")
        self.assertEqual(request("/api/internal/applications", headers=cookie).status, 403)
        changed = request("/api/auth/password", {"current": PASSWORD, "new": NEW_PASSWORD}, headers=cookie)
        self.assertEqual(changed.status, 200, changed.wfile.getvalue())
        fresh = {"Cookie": dict(changed.sent)["Set-Cookie"].split(";")[0]}
        self.assertEqual(request("/api/internal/applications", headers=fresh).status, 200)
        self.assertEqual(request("/api/internal/applications", headers=cookie).status, 401)

    def test_password_change_needs_the_current_password_and_a_new_one(self):
        for body in ({"current": "falsches-kennwort", "new": NEW_PASSWORD},
                     {"current": PASSWORD, "new": PASSWORD}, {"current": PASSWORD, "new": "kurz"}):
            self.assertEqual(request("/api/auth/password", body, headers=self.admin).status, 400, body)
        self.assertEqual(request("/api/auth/password", {"current": PASSWORD, "new": NEW_PASSWORD}).status, 401)

    def test_last_active_admin_stays(self):
        for path, body in (("accounts/disable", {"username": "chefin"}),
                           ("accounts/roles", {"username": "chefin", "roles": ["internal"]})):
            self.assertEqual(self.post(path, body).status, 400, path)
        with self.assertRaises(ValueError):
            auth.disable_user("chefin")
        self.create("zweite", ["admin"])
        self.assertEqual(self.post("accounts/disable", {"username": "chefin"}).status, 200)
        with self.assertRaises(ValueError):
            auth.disable_user("zweite")

    def test_disable_enable_roles_and_reset_take_effect(self):
        self.create()
        cookie = self.login("neu")
        self.assertEqual(self.post("accounts/disable", {"username": "neu"}).status, 200)
        self.assertIsNone(request("/api/auth/session", headers=cookie).json()["user"])
        self.assertEqual(self.post("accounts/enable", {"username": "neu"}).status, 200)
        self.assertEqual(self.post("accounts/roles", {"username": "neu", "roles": ["technical"]}).status, 200)
        for _ in range(auth.MAX_FAILURES):
            request("/api/auth/login", {"username": "neu", "password": "falsch"})
        self.assertEqual(self.post("accounts/password", {"username": "neu", "password": NEW_PASSWORD}).status, 200)
        self.login("neu", NEW_PASSWORD)
        self.assertEqual(self.post("accounts/password",
                                   {"username": "chefin", "password": NEW_PASSWORD}).status, 400)

    def test_invalid_roles_and_unknown_customer_are_rejected(self):
        for extra in ({"roles": []}, {"roles": "admin"}, {"roles": [1]}, {"roles": ["root"]}, {"roles": ["legal"]},
                      {"roles": ["customer"]}, {"roles": ["customer"], "customer_id": "unbekannt"}):
            body = {"username": "neu", "password": PASSWORD, **extra}
            self.assertEqual(self.post("accounts", body).status, 400, extra)

    def test_changes_are_recorded_without_secrets(self):
        self.create()
        self.post("accounts/disable", {"username": "neu"})
        events = request("/api/admin/accounts/history", headers=self.admin).json()["events"]
        self.assertEqual([(e["username"], e["action"], e["actor"]) for e in events],
                         [("neu", "disabled", "chefin"), ("neu", "created", "chefin"), ("chefin", "factor_activated", "chefin"), ("chefin", "created", "cli")])
        listed = request("/api/admin/accounts", headers=self.admin).json()["accounts"]
        self.assertNotIn(PASSWORD, str(events) + str(listed))
        self.assertFalse({"salt", "password_hash"} & set(listed[0]))
