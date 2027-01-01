"""Befristete besondere Rechte (Regel besondere-rechte-v1). Alle Konten sind erfunden."""
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, timedelta
from unittest.mock import patch

from api_client import request
from backend.auth import service as auth
from backend.database import clock

PASSWORD = "nur-ein-test-kennwort"
TODAY = date.fromisoformat(clock.today())


def later(days):
    return patch.object(clock, "today", return_value=str(TODAY + timedelta(days=days)))


class RightTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        environment = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        environment.start()
        self.addCleanup(environment.stop)

    def add(self, name, *roles, **more):
        auth.create_user(name, PASSWORD, list(roles), **more)

    def user(self, name):
        return next(user for user in auth.list_users() if user["username"] == name)

    def test_a_right_ends_after_365_days_also_in_running_sessions(self):
        self.add("lea", "internal", "legal")
        token = auth.login("lea", PASSWORD)
        with later(365):
            self.assertEqual(auth.session_user(token)["roles"], ["internal", "legal"])
        with later(366):
            self.assertEqual(auth.session_user(token)["roles"], ["internal"])
            self.assertEqual(self.user("lea")["rights"]["legal"]["state"], "expired")
            self.assertEqual(auth.staff_names("legal"), [])

    def test_a_second_admin_approves_and_nobody_approves_their_own_right(self):
        for name in ("anna", "bert", "carl"):
            self.add(name, "admin")
        self.add("neu", "internal", "legal", actor="anna", second_person=True)
        self.assertEqual(self.user("neu")["effective"], "internal")
        for actor in ("anna", "neu"):
            with self.subTest(actor), self.assertRaisesRegex(ValueError, "andere Person"):
                auth.confirm_right("neu", "legal", actor)
        self.assertEqual(auth.confirm_right("neu", "legal", "bert"), "granted")
        self.assertEqual(self.user("neu")["effective"], "internal,legal")
        # Verlängerung: die laufende Freigabe gilt, bis die neue erteilt ist.
        self.assertEqual(auth.confirm_right("neu", "legal", "anna"), "requested")
        self.assertEqual(self.user("neu")["effective"], "internal,legal")

    def test_one_admin_is_enough_when_there_is_no_other(self):
        self.add("anna", "admin")
        self.add("neu", "technical", actor="anna", second_person=True)
        self.assertEqual(self.user("neu")["effective"], "technical")
        with later(400):
            self.assertEqual(auth.confirm_right("neu", "technical", "anna"), "granted")
            self.assertEqual(self.user("neu")["effective"], "technical")

    def test_saving_the_roles_again_renews_nothing_and_removal_counts_at_once(self):
        self.add("anna", "admin")
        self.add("tom", "internal", "legal")
        with later(400):
            auth.set_roles("tom", ["internal", "legal"])
            self.assertEqual(self.user("tom")["effective"], "internal")
            auth.set_roles("tom", ["internal"], actor="anna", second_person=True)
        auth.set_roles("tom", ["internal", "legal"])
        self.assertEqual(self.user("tom")["effective"], "internal,legal")

    def test_the_last_admin_keeps_working_but_a_mere_request_does_not_count(self):
        self.add("anna", "admin")
        with later(400):
            self.assertEqual(self.user("anna")["rights"]["admin"]["state"], "overdue")
            self.assertEqual(self.user("anna")["effective"], "admin")
        self.add("bert", "admin", "internal", actor="x", second_person=True)
        self.assertEqual(self.user("bert")["effective"], "internal")
        with self.assertRaisesRegex(ValueError, "letzte aktive Admin"):
            auth.disable_user("anna")
        auth.confirm_right("bert", "admin", "anna")
        auth.disable_user("anna")

    def test_an_expired_admin_loses_the_right_when_another_holds_it(self):
        self.add("anna", "admin")
        with later(200):
            self.add("bert", "admin")
        with later(400):
            self.assertEqual((self.user("anna")["effective"], self.user("bert")["effective"]), ("", "admin"))

    def test_existing_rights_get_the_full_period_once(self):
        self.add("anna", "admin")
        with closing(sqlite3.connect(auth.auth_path())) as db, db:
            db.execute("DROP TABLE role_grants")
        right = self.user("anna")["rights"]["admin"]
        self.assertEqual((right["state"], right["expires_on"]), ("valid", str(TODAY + timedelta(days=365))))

    def test_route_for_admins_only(self):
        self.add("anna", "admin")
        self.add("neu", "technical")
        admin = {"username": "anna", "roles": ["admin"], "customer_id": None}
        answer = request("/api/admin/accounts/rights", {"username": "neu", "role": "technical"}, admin)
        self.assertEqual((answer.status, answer.json()["state"]), (200, "granted"))
        self.assertEqual(request("/api/admin/accounts/rights", {"username": "neu", "role": "internal"}, admin).status, 400)
        self.assertIn(request("/api/admin/accounts/rights", {"username": "neu", "role": "technical"}, {**admin, "roles": ["internal"]}).status, (401, 403))
