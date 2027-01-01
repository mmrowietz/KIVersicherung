"""Zweiter Faktor der Mitarbeitenden: Einrichtung, Prüfung, Sperre, Wechsel der App und Zurücksetzen."""
import base64
import os
import stat
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from api_client import request
from holder_case import use_empty_store
from second_factor import confirm_cookie, confirmed, current_code, stored_secret
from backend.auth import service as auth
from backend.auth import totp

PASSWORD, OTHER = "nur-ein-test-kennwort", "anderes-test-kennwort"


def later(**delta):
    return patch.object(auth, "_now", return_value=datetime.now(timezone.utc) + timedelta(**delta))


class CodeTests(unittest.TestCase):
    SECRET = base64.b32encode(b"12345678901234567890").decode()

    def test_codes_match_the_standard(self):
        # RFC 6238, Anhang B, auf sechs Ziffern gekürzt
        for moment, code in ((59, "287082"), (1111111109, "081804"), (1111111111, "050471"), (1234567890, "005924"), (2000000000, "279037"), (20000000000, "353130")):
            self.assertEqual(totp.code(self.SECRET, moment // 30), code)

    def test_one_step_of_drift_is_accepted_and_no_step_twice(self):
        now = datetime.fromtimestamp(1234567890, timezone.utc)
        step = 1234567890 // 30
        for drift, expected in ((-2, None), (-1, step - 1), (0, step), (1, step + 1), (2, None)):
            self.assertEqual(totp.matching_step(self.SECRET, totp.code(self.SECRET, step + drift), now), expected, drift)
        self.assertIsNone(totp.matching_step(self.SECRET, totp.code(self.SECRET, step), now, after=step))
        self.assertEqual(totp.matching_step(self.SECRET, "005 924", now), step)
        for wrong in (None, 5924, "", "5924", "٠٠٥٩٢٤", "0059245"):
            self.assertIsNone(totp.matching_step(self.SECRET, wrong, now), wrong)


class SecondFactorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        environment = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        environment.start()
        self.addCleanup(environment.stop)
        auth.create_user("ida", PASSWORD, ["internal"])

    def needed(self, token):
        user = auth.session_user(token)
        return user and user["second_factor"]

    def enter(self, name="ida", steps=0):
        """Anmeldung mit Passwort und Code aus der eingerichteten App."""
        return auth.confirm_second_factor(auth.login(name, PASSWORD), current_code(stored_secret(name), name, steps))

    def test_setup_then_code_at_every_login(self):
        token = auth.login("ida", PASSWORD)
        self.assertEqual(self.needed(token), "setup")
        with self.assertRaisesRegex(ValueError, "zuerst die Authenticator-App"):
            auth.confirm_second_factor(token, "123456")
        full = confirmed(token)
        self.assertIsNone(self.needed(full))
        self.assertIsNone(auth.session_user(token))  # Die halbe Sitzung endet
        again = auth.login("ida", PASSWORD)
        self.assertEqual(self.needed(again), "code")
        self.assertIsNone(self.needed(auth.confirm_second_factor(again, current_code(stored_secret("ida"), "ida"))))

    def test_a_code_works_only_once(self):
        confirmed(auth.login("ida", PASSWORD))
        code = current_code(stored_secret("ida"), "ida")
        auth.confirm_second_factor(auth.login("ida", PASSWORD), code)
        with self.assertRaisesRegex(PermissionError, "falsch oder abgelaufen"):
            auth.confirm_second_factor(auth.login("ida", PASSWORD), code)

    def test_wrong_codes_lock_the_account_like_wrong_passwords(self):
        confirmed(auth.login("ida", PASSWORD))
        token = auth.login("ida", PASSWORD)
        for _ in range(auth.MAX_FAILURES):
            with self.assertRaisesRegex(PermissionError, "falsch"):
                auth.confirm_second_factor(token, "abcdef")
        with self.assertRaisesRegex(PermissionError, "Zu viele"):
            auth.confirm_second_factor(token, current_code(stored_secret("ida"), "ida"))
        with self.assertRaisesRegex(PermissionError, "Zu viele"):
            auth.login("ida", PASSWORD)
        self.assertEqual(auth.failed_logins("")[0], auth.MAX_FAILURES)

    def test_the_password_alone_changes_neither_factor_nor_password(self):
        confirmed(auth.login("ida", PASSWORD))
        thief = auth.login("ida", PASSWORD)
        for code in (None, current_code(stored_secret("ida"), "ida")):
            with self.subTest(code), self.assertRaises(PermissionError):
                auth.begin_second_factor(thief, code)
        with self.assertRaisesRegex(PermissionError, "Authenticator-App"):
            auth.change_password("ida", PASSWORD, OTHER, thief)
        self.assertEqual(self.needed(thief), "code")

    def test_a_password_only_session_ends_after_15_minutes(self):
        waiting, full = auth.login("ida", PASSWORD), None
        with later(minutes=16):
            self.assertIsNone(auth.session_user(waiting))
        full = confirmed(waiting)
        with later(hours=7):
            self.assertIsNotNone(auth.session_user(full))

    def test_changing_the_app_needs_the_old_code_and_ends_other_sessions(self):
        first = confirmed(auth.login("ida", PASSWORD))
        old = stored_secret("ida")
        with self.assertRaisesRegex(PermissionError, "bisherigen"):
            auth.begin_second_factor(first, "000000")
        setup = auth.begin_second_factor(first, current_code(old, "ida"))
        self.assertEqual(stored_secret("ida"), old)  # Bis zur Bestätigung gilt die alte App
        fresh = auth.confirm_second_factor(first, current_code(setup["secret"]))
        self.assertEqual(stored_secret("ida"), setup["secret"])
        self.assertIsNone(auth.session_user(first))
        self.assertIsNone(self.needed(fresh))

    def test_password_change_keeps_the_confirmation(self):
        token = confirmed(auth.login("ida", PASSWORD))
        fresh = auth.change_password("ida", PASSWORD, OTHER, token)
        self.assertIsNone(self.needed(fresh))
        self.assertIsNone(auth.session_user(token))

    def test_customers_need_no_app_until_they_become_staff(self):
        auth.create_user("kundin", PASSWORD, ["customer"], "K-1")
        token = auth.login("kundin", PASSWORD)
        self.assertIsNone(self.needed(token))
        with self.assertRaisesRegex(ValueError, "Mitarbeitenden"):
            auth.begin_second_factor(token)
        auth.set_roles("kundin", ["customer", "internal"], "K-1")
        self.assertEqual(self.needed(token), "setup")

    def test_reset_by_another_admin(self):
        for name in ("anna", "bert"):
            auth.create_user(name, PASSWORD, ["admin"])
        token = confirmed(auth.login("ida", PASSWORD))
        with self.assertRaisesRegex(ValueError, "kein zweiter Faktor"):
            auth.reset_second_factor("anna", "bert")
        self.assertEqual(auth.reset_second_factor("ida", "anna"), "reset")
        self.assertIsNone(auth.session_user(token))
        self.assertEqual(self.needed(auth.login("ida", PASSWORD)), "setup")

    def test_accounts_with_special_rights_need_two_admins_for_a_reset(self):
        for name in ("anna", "bert"):
            auth.create_user(name, PASSWORD, ["admin"])
        auth.create_user("chef", PASSWORD, ["internal", "management"])
        for name in ("anna", "chef"):
            confirmed(auth.login(name, PASSWORD))
        with self.assertRaisesRegex(ValueError, "anderer Admin"):
            auth.reset_second_factor("anna", "anna")
        self.assertEqual(auth.reset_second_factor("chef", "anna"), "requested")
        with self.assertRaisesRegex(ValueError, "andere Person"):
            auth.reset_second_factor("chef", "anna")
        self.assertEqual(self.needed(auth.login("chef", PASSWORD)), "code")
        self.assertEqual(auth.reset_second_factor("chef", "bert"), "reset")
        # Außer der betroffenen Person bleibt nur ein Admin: Er setzt allein zurück, sonst käme niemand mehr hinein.
        self.assertEqual(auth.reset_second_factor("anna", "bert"), "reset")
        self.assertEqual([event["action"] for event in auth.account_history()][:3], ["factor_reset", "factor_reset", "factor_reset_requested"])

    def test_the_secret_stays_in_a_private_file(self):
        secret = None
        token = auth.login("ida", PASSWORD)
        secret = auth.begin_second_factor(token)["secret"]
        full = auth.confirm_second_factor(token, current_code(secret))
        self.assertEqual(stat.S_IMODE(auth.auth_path().stat().st_mode), 0o600)
        self.assertNotIn(secret, str(auth.list_users()) + str(auth.account_history()) + str(auth.session_user(full)))

    def test_an_existing_file_becomes_private(self):
        auth.auth_path().chmod(0o644)
        auth.list_users()
        self.assertEqual(stat.S_IMODE(auth.auth_path().stat().st_mode), 0o600)


class RouteTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        environment = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        environment.start()
        self.addCleanup(environment.stop)
        use_empty_store()
        for name in ("anna", "bert"):
            auth.create_user(name, PASSWORD, ["admin", "internal"])

    def login(self, name):
        handler = request("/api/auth/login", {"username": name, "password": PASSWORD})
        return handler, {"Cookie": dict(handler.sent)["Set-Cookie"].split(";")[0]}

    def test_no_area_opens_before_the_code(self):
        handler, cookie = self.login("anna")
        self.assertEqual(handler.json()["user"]["second_factor"], "setup")
        for path in ("/api/internal/applications", "/api/admin/accounts"):
            self.assertEqual(request(path, headers=cookie).status, 403, path)
        full = confirm_cookie(cookie)
        self.assertEqual(request("/api/internal/applications", headers=full).status, 200)
        self.assertEqual(request("/api/internal/applications", headers=cookie).status, 401)
        _, second = self.login("anna")
        blocked = request("/api/internal/applications", headers=second)
        self.assertEqual((blocked.status, "Authenticator-App" in blocked.json()["error"]), (403, True))
        self.assertEqual(request("/api/auth/second-factor", {"code": "000"}, headers=second).status, 401)
        self.assertEqual(request("/api/auth/second-factor", {"code": "000000"}).status, 401)

    def test_reset_over_the_account_page(self):
        cookies = {name: confirm_cookie(self.login(name)[1]) for name in ("anna", "bert")}
        answer = request("/api/admin/accounts/second-factor", {"username": "bert"}, headers=cookies["anna"])
        self.assertEqual((answer.status, answer.json()["state"]), (200, "reset"))
        self.assertEqual(request("/api/admin/accounts/second-factor", {"username": "anna"}, headers=cookies["anna"]).status, 400)
        listed = {user["username"]: user["second_factor"] for user in request("/api/admin/accounts", headers=cookies["anna"]).json()["accounts"]}
        self.assertEqual((bool(listed["anna"]["activated_at"]), listed["bert"]["activated_at"]), (True, None))


if __name__ == "__main__":
    unittest.main()
