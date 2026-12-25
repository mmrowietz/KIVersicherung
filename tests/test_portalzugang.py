"""Portalzugang: Einladung zum Vertrag, Code auf Wunsch, Einlösung, vergessenes Passwort und Zuordnung weiterer Verträge."""
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from unittest.mock import patch

from api_client import USERS, request
from business_time import today
from holder_case import HolderCase
from test_todesfall import CONTACT
from backend.auth import access_codes, service as auth
from backend.database import access_store
from backend.database import applications as store
from backend.database.paths import auth_path, data_dir
from backend.jobs import daily, erasure
from backend.modules.customers.privacy import inventory
from backend.modules.products.demo_tariff import calculate_demo
from backend.processes.portal_access import service as portal_access

PASSWORD, OTHER = "nur-ein-test-kennwort", "noch-ein-test-kennwort"


class AccessCase(HolderCase):
    """Adas Vertrag mit offener Einladung."""
    BORN = "1990-05-01"

    def setUp(self):
        super().setUp()
        self.order = self.rows("SELECT id FROM portal_invitation_orders")[0]["id"]

    def mail(self):
        folder = data_dir() / "postausgang"
        return {path.stem: path.read_text() for path in folder.glob("*.txt")} if folder.is_dir() else {}

    def code_of(self, order_id):
        return next(line for line in self.mail()[order_id].splitlines() if line.startswith("Code: "))[6:]

    def invited(self):
        portal_access.send_due()
        return self.code_of(self.order)

    def account(self, name="ada"):
        store.activate(self.pid, self.invited(), name, PASSWORD)

    def codes(self):
        with closing(auth._open()) as db:
            return {row["order_id"]: row["outcome"] or "open" for row in db.execute("SELECT * FROM portal_codes ORDER BY created_at")}

    def outcomes(self):
        return [row["outcome"] for row in self.rows("SELECT outcome FROM portal_invitation_results ORDER BY recorded_at")]

    def ask(self, number=None, name="Beispiel", day=None):
        """Anfrage. Liefert die Kennung des dadurch versendeten Codes."""
        before = set(self.codes())
        with self.at(self.on(day)):
            answer = store.request_code(number or self.pid, name)
        self.assertEqual(answer, {"status": "received", "message": access_store.REQUESTED})
        return next(iter(set(self.codes()) - before), None)

    def execute(self, sql):
        with closing(store.open_store()) as db, db:
            db.execute(sql)

    def report_death(self):
        store.report_death(self.ada, str(today()), "Sterbeurkunde vorgelegt", CONTACT, "tester")

    def on(self, days):
        return str(today() + timedelta(days=days or 0))

    def rejected(self, *args, **more):
        with self.assertRaisesRegex(ValueError, access_store.UNPROVEN[:30]):
            store.activate(*args, **more)


class InvitationTests(AccessCase):
    def test_contract_brings_one_letter_and_code_stays_out_of_the_databases(self):
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _: portal_access.send_due(), range(4)))
        code = self.code_of(self.order)
        self.assertEqual((self.outcomes(), len(self.mail()), self.codes()), (["sent"], 1, {self.order: "open"}))
        letter, = self.rows("SELECT * FROM portal_letters")
        self.assertIn("nur im versendeten Schreiben", letter["content"])
        for path in data_dir().glob("*.db*"):
            for shown in (code, code.replace("-", "")):
                self.assertNotIn(shown.encode(), path.read_bytes(), path.name)
        self.assertIn(self.on(30), letter["content"])

    def test_failed_delivery_is_repeated_with_a_new_code(self):
        with patch("backend.modules.documents.outbox.post", side_effect=OSError("voll")), patch("builtins.print"):
            self.assertEqual(portal_access.after({"policy_id": self.pid}), {"policy_id": self.pid})
        self.assertEqual((self.outcomes(), self.mail()), ([], {}))
        self.assertEqual(daily.run_invitations()["created"], 1)
        store.activate(self.pid, self.code_of(self.order), "ada", PASSWORD)

    def test_no_letter_with_account_or_lock(self):
        auth.create_user("ada", PASSWORD, ["customer"], self.ada)
        portal_access.send_due()
        self.assertEqual((self.outcomes(), self.mail()), (["has_account"], {}))

    def test_no_letter_after_a_death_report(self):
        self.report_death()
        portal_access.send_due()
        self.assertEqual((self.outcomes(), self.mail()), (["blocked"], {}))

    def test_only_one_contract_invitation_and_records_are_final(self):
        self.invited()
        for sql in ("INSERT INTO portal_invitation_orders (id, policy_id, customer_id, occasion, ruleset, recorded_at, effective_at) "
                    f"SELECT 'x', policy_id, customer_id, occasion, ruleset, recorded_at, effective_at FROM portal_invitation_orders",
                    "UPDATE portal_invitation_results SET outcome = 'blocked'", "UPDATE portal_letters SET kind = 'address_notice'"):
            with self.subTest(sql[:40]), self.assertRaises(sqlite3.IntegrityError):
                self.execute(sql)


class ActivationTests(AccessCase):
    def test_code_opens_one_account_once(self):
        code = self.invited()
        self.assertEqual(store.activate(self.pid, code.lower().replace("-", " ")), {"status": "choose", "account": "new", "usernames": []})
        for name, password in (("ada", "kurz"), ("a", PASSWORD), (None, PASSWORD)):
            with self.subTest(name), self.assertRaises(ValueError):
                store.activate(self.pid, code, name, password)
        self.assertEqual(store.activate(self.pid, code, "ada", PASSWORD), {"status": "active", "account": "new", "username": "ada"})
        self.assertEqual((self.codes(), self.mail()), ({self.order: "redeemed"}, {}))
        self.rejected(self.pid, code, "zwei", PASSWORD)
        user = auth.session_user(auth.login("ada", PASSWORD))
        self.assertEqual((user["roles"], user["customer_id"], user["must_change_password"]), (["customer"], self.ada, False))

    def test_simultaneous_use_creates_one_account(self):
        code = self.invited()

        def use(name):
            try:
                return store.activate(self.pid, code, name, PASSWORD)["status"]
            except ValueError:
                return "rejected"
        with ThreadPoolExecutor(3) as pool:
            self.assertEqual(sorted(pool.map(use, ("ada1", "ada2", "ada3"))), ["active", "rejected", "rejected"])
        self.assertEqual(len(auth.list_users()), 1)

    def test_five_failures_lock_the_code(self):
        code = self.invited()
        for _ in range(5):
            self.rejected(self.pid, "AAAA-BBBB-CCCC")
        self.assertEqual((self.codes(), self.mail()), ({self.order: "locked"}, {}))
        self.rejected(self.pid, code, "ada", PASSWORD)

    def test_code_is_bound_to_its_contract_and_period(self):
        code = self.invited()
        berta = store.submit(self.risk, calculate_demo(self.risk), str(self.start), customer=dict(self.person("Berta")))
        other = store.issue(berta["id"])["policy_id"]
        self.rejected(other, code, "ada", PASSWORD)
        self.rejected("unbekannt", code, "ada", PASSWORD)
        with self.at(self.on(31)):
            self.rejected(self.pid, code, "ada", PASSWORD)
        with self.at(self.on(30)):
            self.assertEqual(store.activate(self.pid, code)["status"], "choose")

    def person(self, name):
        return {"first_name": name, "last_name": name, "street": name, "house_number": "1", "postal_code": "10115", "city": "Ort",
                "email": name.lower() + "@example.invalid"}

    def test_daily_run_ends_expired_codes(self):
        self.invited()
        with self.at(self.on(31)):
            daily.run_invitations()
        self.assertEqual((self.codes(), self.mail()), ({self.order: "expired"}, {}))

    def test_lock_after_sending_stops_the_code(self):
        code = self.invited()
        self.report_death()
        self.rejected(self.pid, code, "ada", PASSWORD)
        store.retract_death(self.ada, "Verwechslung", "tester")
        self.assertEqual(store.activate(self.pid, code)["status"], "choose")


class RequestTests(AccessCase):
    def test_known_and_unknown_people_get_the_same_answer(self):
        self.invited()
        answers = {str(request("/api/public/access/code", {"contract_number": number, "last_name": name}).json())
                   for number, name in ((self.pid, "Beispiel"), (self.pid, "Falsch"), ("unbekannt", "Beispiel"))}
        self.assertEqual(len(answers), 1)

    def test_answer_hides_a_technical_failure(self):
        with patch.object(access_store, "send", side_effect=OSError), patch("builtins.print"):
            self.assertEqual(store.request_code(self.pid, "Beispiel")["status"], "received")

    def test_new_code_replaces_the_old_one_at_most_three_times(self):
        old = self.invited()
        self.assertIsNone(self.ask())  # Das Schreiben von heute ist noch unterwegs.
        first, second, third = (self.ask(day=day) for day in (1, 2, 3))
        self.rejected(self.pid, old, "ada", PASSWORD)
        self.assertEqual(list(self.codes().values()), ["replaced", "replaced", "replaced", "open"])
        self.assertEqual(set(self.mail()), {third})
        self.assertIsNone(self.ask(day=4))
        self.assertIsNotNone(self.ask(day=32))

    def test_forgotten_password_ends_all_sessions(self):
        self.account()
        token = auth.login("ada", PASSWORD)
        code = self.code_of(self.ask(day=1))
        with self.at(self.on(1)):
            self.assertEqual(store.activate(self.pid, code), {"status": "choose", "account": "existing", "usernames": ["ada"]})
            with self.assertRaises(ValueError):
                store.activate(self.pid, code, "fremd", OTHER)
            store.activate(self.pid, code, "ada", OTHER)
        self.assertIsNone(auth.session_user(token))
        self.assertTrue(auth.login("ada", OTHER))
        self.assertEqual(auth.account_history()[0]["actor"], access_codes.ACTOR)

    def test_letter_never_opens_staff_or_disabled_accounts(self):
        auth.create_user("mitarbeit", PASSWORD, ["customer", "internal"], self.ada)
        self.assertIsNone(self.ask())
        auth.set_roles("mitarbeit", ["internal"])
        auth.create_user("gesperrt", PASSWORD, ["customer"], self.ada)
        auth.disable_user("gesperrt")
        self.assertIsNone(self.ask())

    def test_account_disabled_after_sending_stays_closed(self):
        self.account()
        code = self.code_of(self.ask(day=1))
        auth.disable_user("ada")
        with self.at(self.on(1)):
            self.rejected(self.pid, code, "ada", OTHER)

    def test_former_address_is_told_after_a_recent_change(self):
        store.change_customer(self.ada, {"street": "Neuweg"}, str(today()), "Umzug")
        store.change_customer(self.ada, {"street": "Drittweg"}, str(today()), "Umzug")
        order = self.ask(day=1)
        self.assertIn("Drittweg", self.mail()[order])
        notice, = self.rows("SELECT content FROM portal_letters WHERE kind = 'address_notice'")
        self.assertIn("Testweg", notice["content"])
        self.assertNotIn("Drittweg", notice["content"])
        self.ask(day=40)
        self.assertEqual(len(self.rows("SELECT 1 FROM portal_letters WHERE kind = 'address_notice'")), 1)


class LinkCase(AccessCase):
    """Dieselbe Person ist nach einem Umzug unter einem zweiten Datensatz geführt."""
    begins_in = 1

    def duplicate(self, start=400, birth_date=AccessCase.BORN, **more):
        risk = dict(self.risk, birth_date=birth_date)
        person = {"first_name": "Ada", "last_name": "Beispiel", "street": "Neuort", "house_number": "9", "postal_code": "10115",
                  "city": "Neustadt", "email": "neu@example.invalid", "birth_date": birth_date, **more}
        app = store.submit(risk, calculate_demo(risk), str(today() + timedelta(days=start)), customer=person, channel="public")
        if app["status"] == "identity_review":
            store.resolve_identity(app["id"], None, True)
        policy = store.issue(app["id"])["policy_id"]
        portal_access.send_due()
        order = self.rows("SELECT id FROM portal_invitation_orders WHERE policy_id = ?", policy)[0]["id"]
        return policy, self.code_of(order), order

    def setUp(self):
        super().setUp()
        store.correct_birth_date(self.ada, self.BORN, "Nachgereicht")
        store.cancel(self.pid, str(today() + timedelta(days=300)), reason="customer_request")


class LinkTests(LinkCase):
    def test_code_joins_both_records(self):
        policy, code, order = self.duplicate()
        self.assertFalse(store.owns_policy(self.ada, policy))
        self.assertEqual(store.link_contract(self.ada, policy, code), {"status": "linked", "contract_number": policy})
        self.assertTrue(store.owns_policy(self.ada, policy))
        self.assertEqual((self.codes()[order], len(store.merge_history())), ("redeemed", 1))
        with self.assertRaisesRegex(ValueError, "gehört bereits"):
            store.link_contract(self.ada, policy, code)

    def test_overlapping_contracts_stay_apart_and_keep_the_code(self):
        policy, code, order = self.duplicate(start=10)
        with self.assertRaisesRegex(ValueError, "bleibt getrennt"):
            store.link_contract(self.ada, policy, code)
        self.assertEqual((self.codes()[order], store.merge_history()), ("open", []))
        self.assertEqual(store.activate(policy, code, "zweites", PASSWORD)["status"], "active")

    def test_another_person_is_not_joined(self):
        for more in ({"first_name": "Bea"}, {"birth_date": "1991-01-01"}):
            with self.subTest(more):
                policy, code, _ = self.duplicate(**more, street="Eigen" + str(more), email=f"x{len(str(more))}@example.invalid")
                with self.assertRaisesRegex(ValueError, "weichen"):
                    store.link_contract(self.ada, policy, code)

    def test_wrong_code_counts_and_reveals_nothing(self):
        policy, _, order = self.duplicate()
        for number in (policy,) * 5 + ("unbekannt",):
            with self.assertRaisesRegex(ValueError, access_store.UNPROVEN[:30]):
                store.link_contract(self.ada, number, "AAAA-BBBB-CCCC")
        self.assertEqual(self.codes()[order], "locked")


class RouteTests(AccessCase):
    def test_public_routes_check_their_fields(self):
        code = self.invited()
        path = "/api/public/access/activation"
        for body in ({}, {"contract_number": self.pid}, {"contract_number": self.pid, "code": code, "customer_id": "x"}, {"contract_number": 1, "code": 2},
                     {"contract_number": self.pid, "code": code, "username": "ada"}):
            self.assertEqual(request(path, body).status, 400, body)
        self.assertEqual(request("/api/public/access/code", {"contract_number": self.pid}).status, 400)
        self.assertEqual(request(path, {"contract_number": self.pid, "code": code}).json()["account"], "new")
        answer = request(path, {"contract_number": self.pid, "code": code, "username": "ada", "password": PASSWORD})
        self.assertEqual((answer.status, answer.json()["status"]), (200, "active"))
        self.assertNotIn("Set-Cookie", dict(answer.sent))

    def test_linking_needs_a_customer_and_staff_sees_no_code(self):
        code = self.invited()
        body = {"contract_number": self.pid, "code": code}
        self.assertEqual(request("/api/public/access/contracts", body).status, 404)
        self.assertEqual(request("/api/customer/access/contracts", body, dict(USERS["customer"], customer_id=self.ada)).status, 400)
        path = f"/api/internal/customers/{self.ada}/portal-access"
        self.assertEqual(request(path, user=USERS["customer"]).status, 403)
        shown = request(path, user=USERS["internal"])
        self.assertEqual((shown.status, shown.json()["orders"][0]["code"]["state"]), (200, "open"))
        self.assertNotIn(code, shown.wfile.getvalue().decode())
        self.assertNotIn("hash", shown.wfile.getvalue().decode())


class PrivacyTests(AccessCase):
    def test_disclosure_and_erasure_cover_letters_and_codes(self):
        self.invited()
        with closing(store.open_store()) as db, db:
            _, tables = inventory.disclose(db, self.ada)
            self.assertLessEqual({"portal_invitation_orders", "portal_letters"}, {table["name"] for table in tables})
            inventory.erase(db, inventory.subject(db, [self.ada]), ("customer",))
        self.assertEqual(self.rows("SELECT content FROM portal_letters"), [{"content": inventory.ERASED}])
        with patch("backend.modules.customers.privacy.erasure_journal.erased_customers", return_value={self.ada}):
            erasure.approve(erasure.preview("chefin")["run_id"], "chefin")
        self.assertEqual((self.codes(), self.mail()), ({}, {}))

    def test_old_codes_are_security_data(self):
        self.invited()
        self.rejected(self.pid, "AAAA-BBBB-CCCC")
        later = store.clock.day_start(self.on(31))
        self.assertEqual(auth.expired_security_data(later), 2)
        self.assertEqual(auth.delete_security_data(later), 2)


if __name__ == "__main__":
    unittest.main()
