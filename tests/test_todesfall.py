"""Todesfallmeldung: Folgen je Vertrag, Fortführung, Rücknahme und Portalsperre."""
import unittest
from datetime import date, timedelta
from decimal import Decimal as D
from unittest.mock import patch

from business_time import today
from api_client import USERS, request
from second_factor import confirm_cookie
from demo_customers import DEMO_CUSTOMER
from holder_case import BERTA, RISK, HolderCase
import reasons
from backend.auth import service as auth
from backend.database import applications as store
from backend.database import consequences
from backend.jobs import daily
from backend.modules.policies.periods import one_year_later
from backend.modules.products.demo_tariff import calculate_demo

IBAN = "DE89370400440532013000"  # Beispiel-IBAN
CONTACT = {"first_name": "Carla", "last_name": "Kontakt", "street": "Briefweg", "house_number": "9",
           "postal_code": "50667", "city": "Briefstadt"}
CENT, TODAY = D("0.01"), today()
PASSWORD = "nur-ein-test-kennwort"


def ago(days):
    return str(TODAY - timedelta(days=days))


class DeathCase(HolderCase):
    begins_in = -100

    def report(self, died=None, customer=None, **options):
        return store.report_death(customer or self.ada, died or ago(10), "Sterbeurkunde vorgelegt", CONTACT, "tester", **options)

    def continue_with(self, person=BERTA, **options):
        values = dict(policy_id=self.pid, family="Couple", children=1, birth_date="1980-05-05")
        self.report(continuation={**values, **({"customer": person} if "customer_id" not in options else {}), **options})
        return store.policy_holders(self.pid)["holders"][-1]["customer_id"]

    def retract(self):
        return store.retract_death(self.ada, "Verwechslung", "tester")

    def status(self, day):
        return store.policy_at(self.pid, day)["status"]

    def state(self):
        """Alles, was eine Rücknahme wiederherstellen muss. Erneut berechnete Beiträge erhalten eine neue Zahlungsfrist."""
        account = self.account(self.ada)
        days = [self.day(n) for n in (0, 50, 89, 90, 91, 95, 100, 101, 130, 200, 400, 800)]
        stands = [store.policy_at(self.pid, day) for day in days]
        keys = ("status", "customer_id", "inputs", "quote", "address_street", "cancelled_by", "cancellation_reason")
        return {"stands": [{key: stand.get(key) for key in keys} for stand in stands],
                "holders": store.policy_holders(self.pid)["holders"], "terms": account["payment_terms"],
                "money": [account[key] for key in ("billed", "paid", "balance", "credit")],
                "dunning": account["dunning"], "mandate": account["mandate"]}

    def letters(self, kind):
        return self.rows("SELECT customer_id, title, content FROM documents WHERE kind = ? ORDER BY rowid", kind)


class ContractEndTests(DeathCase):
    def test_contract_ends_after_the_day_of_death_and_is_settled_by_day(self):
        result = self.report()
        end = ago(9)
        self.assertEqual(result["contracts"], [{"policy_id": self.pid, "outcome": "ended", "effective_at": end}])
        self.assertEqual([self.status(ago(10)), self.status(end)], ["active", "cancelled"])
        year = (one_year_later(self.start) - self.start).days
        self.assertEqual(D(self.account()["billed"]), (self.premium * 91 / year).quantize(CENT))
        stand = store.policy_at(self.pid, end)
        self.assertEqual((stand["customer_id"], stand["cancelled_by"], stand["cancellation_reason"]),
                         (self.ada, "death", "Tod des Versicherungsnehmers"))
        self.assertEqual(self.rows("SELECT COUNT(*) AS n FROM customers")[0]["n"], 1)
        self.assertEqual(daily.run(str(one_year_later(self.start)))["created"], 0)
        self.assert_consistent()

    def test_contact_gets_a_letter_with_the_account_balance(self):
        store.record_payment(self.pid, str(self.premium), ago(50), "tester")
        self.report()
        letter, = self.letters("death")
        credit = self.account()["credit"]
        self.assertGreater(D(credit), 0)
        for text in ("Carla Kontakt\nBriefweg 9\n50667 Briefstadt", "Ada Beispiel", f"endet zum {ago(9)}", f"Guthaben: {credit} EUR"):
            self.assertIn(text, letter["content"])
        report, = store.death_reports(self.ada)["reports"]
        self.assertEqual((report["contact"], report["evidence"], report["recorded_by"]), (CONTACT, "Sterbeurkunde vorgelegt", "tester"))

    def test_death_today_before_the_start_and_on_the_first_day(self):
        for died, end in ((str(TODAY), str(TODAY + timedelta(days=1))), (self.day(-30), self.day(0)), (self.day(0), self.day(1))):
            with self.subTest(died):
                before = self.state()
                self.assertEqual(self.report(died)["contracts"][0]["effective_at"], end)
                self.assertEqual(self.status(end), "cancelled")
                days = (date.fromisoformat(end) - self.start).days
                year = (one_year_later(self.start) - self.start).days
                self.assertEqual(D(self.account()["billed"]), (self.premium * days / year).quantize(CENT))
                self.retract()
                self.assertEqual(self.state(), before)

    def test_earlier_end_stays_and_later_end_is_replaced_and_restored(self):
        later = str(TODAY + timedelta(days=60))
        store.cancel(self.pid, later, reason="customer_request")
        before = self.state()
        self.assertEqual(self.report()["contracts"][0]["outcome"], "ended")
        self.assertEqual(self.status(ago(9)), "cancelled")
        self.assertEqual(self.retract()["restored"], [self.pid])
        self.assertEqual(self.state(), before)
        self.assertIn(f"Vertragsende zum {later} gilt weiter", self.letters("reinstatement")[-1]["content"])
        with self.at(later):
            billed = self.account()["billed"]
            self.assertEqual(self.report(later)["contracts"][0]["outcome"], "closed")
            self.assertEqual(self.account()["billed"], billed)
            self.assertEqual(self.retract()["restored"], [])
            self.assertEqual(self.status(later), "cancelled")

    def test_planned_changes_are_taken_back_and_return_with_the_retraction(self):
        store.change_policy(self.pid, {"children": 2}, self.day(130), "Geburt")
        self.change(self.day(200))
        before = self.state()
        self.report()
        self.assertEqual([self.status(self.day(n)) for n in (130, 200)], ["cancelled"] * 2)
        self.assertEqual(len(store.policy_holders(self.pid)["holders"]), 1)
        self.retract()
        self.assertEqual(self.state(), before)

    def test_late_report_credits_all_later_years(self):
        for years in (1, 2):
            daily.run(str(date(self.start.year + years, self.start.month, min(self.start.day, 28))))
        self.assertEqual(D(self.account()["billed"]), self.premium * 3)
        before = self.state()
        self.report()
        year = (one_year_later(self.start) - self.start).days
        self.assertEqual(D(self.account()["billed"]), (self.premium * 91 / year).quantize(CENT))
        self.retract()
        self.assertEqual(self.state(), before)

    def test_revocation_after_the_report_survives_the_retraction(self):
        with self.at(self.day(1)):
            self.report(self.day(0))
            self.assertEqual(store.revoke_application(self.app, "customer_request")["outcome"], "accepted")
            self.assertEqual(self.retract()["restored"], [])
        self.assertEqual(self.status(self.day(5)), "revoked")
        self.assertEqual(D(self.account()["billed"]), 0)

    def test_failing_consequence_leaves_nothing_behind(self):
        before, documents = self.state(), len(self.rows("SELECT id FROM documents"))
        with patch.dict(consequences.HANDLERS, {"death_letter": lambda *_: 1 / 0}), self.assertRaises(ZeroDivisionError):
            self.report()
        self.assertEqual(self.state(), before)
        self.assertEqual((store.death_reports(self.ada)["reports"], len(self.rows("SELECT id FROM documents"))), ([], documents))
        self.report()
        with patch.dict(consequences.HANDLERS, {"death_retraction_letters": lambda *_: 1 / 0}), self.assertRaises(ZeroDivisionError):
            self.retract()
        self.assertEqual(self.status(TODAY.isoformat()), "cancelled")
        self.assertTrue(store.portal_locked(self.ada))


class RestrictionTests(DeathCase):
    def test_dunning_and_mandate_rest_until_the_retraction(self):
        store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "tester")
        daily.run_dunning(str(TODAY))
        self.assertEqual(len(self.rows("SELECT id FROM dunning_notices")), 1)
        before = self.state()
        self.report()
        late = str(TODAY + timedelta(days=60))
        daily.run_dunning(late)
        self.assertEqual(len(self.rows("SELECT id FROM dunning_notices")), 1)
        account = self.account()
        self.assertEqual((account["dunning"]["hold"]["kind"], account["mandate"]["active"]), ("death", None))
        self.assertEqual(account["mandate"]["ended"][0]["ended_kind"], "death")
        self.retract()
        self.assertEqual(self.state(), before)
        daily.run_dunning(late)
        self.assertEqual([r["stage"] for r in self.rows("SELECT stage FROM dunning_notices WHERE case_id = 1 ORDER BY id")], [1, 2])

    def test_contract_and_customer_are_locked_but_payments_stay_possible(self):
        other = store.submit(dict(RISK, postal_code="80331"), calculate_demo(dict(RISK, postal_code="80331")),
                             str(TODAY), customer=BERTA)["customer_id"]
        self.report(str(TODAY))
        soon = str(TODAY + timedelta(days=20))
        blocked = (
            lambda: store.cancel(self.pid, soon, reason="customer_request"),
            lambda: store.withdraw_cancellation(self.pid),
            lambda: reasons.insurer_cancel(self.pid, "insurer_ordinary", self.day(365), "tester"),
            lambda: store.change_policy(self.pid, {"children": 1}, str(TODAY), "Geburt"),
            lambda: self.change(soon),
            lambda: store.grant_mandate(self.pid, "Ada", IBAN, "tester"),
            lambda: store.change_payment_frequency(self.pid, "monthly", "tester"),
            lambda: store.change_customer(self.ada, {"city": "Neustadt"}, str(TODAY), "Umzug"),
            lambda: store.correct_birth_date(self.ada, "1980-01-01", "Tippfehler"),
            lambda: store.merge_customers(self.ada, other, "Dublette"),
            lambda: store.merge_customers(other, self.ada, "Dublette"),
            self.report,
        )
        for number, action in enumerate(blocked):
            with self.subTest(number), self.assertRaisesRegex(ValueError, "Todesfallmeldung"):
                action()
        store.record_payment(self.pid, "1.00", str(TODAY), "tester")
        self.retract()
        with self.assertRaisesRegex(ValueError, "keine Todesfallmeldung"):
            self.retract()
        store.change_policy(self.pid, {"children": 1}, str(TODAY), "Geburt")

    def test_pending_application_and_transfer_to_the_deceased_are_refused(self):
        store.cancel(self.pid, str(TODAY + timedelta(days=30)), reason="customer_request")
        app = store.submit(RISK, calculate_demo(RISK), str(TODAY + timedelta(days=40)), customer=DEMO_CUSTOMER)
        self.assertEqual(app["customer_id"], self.ada)
        berta = store.submit(dict(RISK, postal_code="80331"), calculate_demo(dict(RISK, postal_code="80331")), ago(0), customer=BERTA)
        policy = store.issue(berta["id"])["policy_id"]
        self.report()
        with self.assertRaisesRegex(ValueError, "Todesfallmeldung"):
            store.issue(app["id"])
        with self.at(str(TODAY + timedelta(days=30))), self.assertRaisesRegex(ValueError, "Todesfallmeldung"):
            store.change_holder(policy, str(TODAY + timedelta(days=30)), "Single", 0, "Wechsel", "tester",
                                customer_id=self.ada, birth_date="1980-01-01")
        self.retract()
        store.issue(app["id"])

    def test_reversing_a_merge_is_locked_too(self):
        other = store.submit(dict(RISK, postal_code="80331"), calculate_demo(dict(RISK, postal_code="80331")),
                             str(TODAY), customer=BERTA)["customer_id"]
        merge = store.merge_customers(self.ada, other, "Dublette")
        with self.assertRaisesRegex(ValueError, "Zielkunden"):
            self.report()
        self.assertEqual(self.report(customer=other)["contracts"][0]["outcome"], "ended")
        self.assertTrue(store.portal_locked(self.ada))
        with self.assertRaisesRegex(ValueError, "Todesfallmeldung"):
            store.reverse_merge(merge, "Irrtum")

    def test_invalid_reports_change_nothing(self):
        store.correct_birth_date(self.ada, "1980-01-01", "Ausweis")
        ok = dict(customer_id=self.ada, date_of_death=ago(10), evidence="Anruf", contact=CONTACT, actor="tester")
        for values in ({"date_of_death": str(TODAY + timedelta(days=1))}, {"date_of_death": "1979-12-31"}, {"date_of_death": None},
                       {"evidence": " "}, {"contact": None}, {"contact": dict(CONTACT, city="")}, {"contact": dict(CONTACT, postal_code="1")},
                       {"customer_id": "fehlt"}, {"continuation": {"policy_id": self.pid}}, {"continuation": "x"},
                       {"continuation": {"policy_id": "fehlt", "family": "Single", "children": 0, "customer": BERTA}},
                       {"continuation": {"policy_id": self.pid, "family": "Single", "children": 0, "customer_id": self.ada}},
                       {"continuation": {"policy_id": [], "family": "Single", "children": 0, "customer_id": self.ada}}):
            with self.subTest(values), self.assertRaises(ValueError):
                store.report_death(**{**ok, **values})
        self.assertEqual(store.death_reports(self.ada), {"reports": [], "running": [self.pid]})
        self.assertEqual(self.status(str(TODAY)), "active")


class ContinuationTests(DeathCase):
    def test_other_person_takes_over_from_the_day_of_the_report(self):
        store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "tester")
        berta = self.continue_with()
        self.assertEqual([self.holder(d) for d in (ago(5), ago(1), str(TODAY), self.day(900))], [self.ada, self.ada, berta, berta])
        year = (one_year_later(self.start) - self.start).days
        self.assertEqual(D(self.account(self.ada)["billed"]), (self.premium * 100 / year).quantize(CENT))
        self.assertGreater(D(self.account(berta)["billed"]), 0)
        self.assertIsNone(self.account(berta)["mandate"]["active"])
        letter, = self.letters("death")
        self.assertIn("von einer anderen Person fortgeführt", letter["content"])
        self.assertNotIn("Berta", letter["content"])
        self.assertEqual(self.letters("holder_change"), [])  # Kein Schreiben an den Verstorbenen
        self.assertEqual(self.letters("policy")[-1]["customer_id"], berta)
        self.assertEqual((store.portal_locked(self.ada), store.portal_locked(berta)), (True, False))
        late = str(TODAY + timedelta(days=60))
        daily.run_dunning(late)
        self.assertEqual({r["customer_id"] for r in self.rows("SELECT customer_id FROM dunning_cases")}, {berta})
        store.change_policy(self.pid, {"children": 3}, str(TODAY), "Geburt")
        self.assert_consistent()

    def test_retraction_undoes_everything_the_new_holder_did(self):
        store.grant_mandate(self.pid, "Ada Beispiel", IBAN, "tester")
        before = self.state()
        berta = self.continue_with()
        store.record_payment(self.pid, "20.00", str(TODAY), "tester", customer_id=berta)
        store.change_policy(self.pid, {"children": 3}, self.day(130), "Geburt")
        store.change_customer(berta, {"street": "Neuer Weg"}, self.day(140), "Umzug")
        store.change_payment_frequency(self.pid, "monthly", "tester")
        store.grant_mandate(self.pid, "Berta Muster", IBAN, "tester")
        daily.run(str(one_year_later(self.start)))
        store.cancel(self.pid, self.day(800), reason="customer_request")
        self.retract()
        after = self.state()
        # Das bereits an Berta berechnete Folgejahr schuldet wieder Ada.
        self.assertEqual(D(after["money"][0]), self.premium * 2)
        for state in (before, after):
            del state["money"], state["terms"]["next"]["effective_at"]
        self.assertEqual(after, before)
        self.assertEqual(self.account(berta)["credit"], "20.00")
        self.assertIn("aufgehoben", self.letters("holder_change")[-1]["content"])
        self.assertEqual(store.policy_changes(self.pid, customer_id=self.ada)["changes"], [])
        self.assertFalse(store.owns_policy(berta, self.pid))
        store.change_policy(self.pid, {"children": 1}, self.day(150), "Geburt", customer_id=self.ada)
        self.assertEqual(len(store.policy_changes(self.pid, customer_id=self.ada)["changes"]), 1)
        self.assert_consistent()

    def test_corrected_report_with_the_same_person_on_the_same_day(self):
        berta = self.continue_with()
        first = [self.account(c)["billed"] for c in (self.ada, berta)]
        self.retract()
        self.assertEqual(self.continue_with(customer_id=berta), berta)
        self.assertEqual([self.account(c)["billed"] for c in (self.ada, berta)], first)
        self.retract()
        self.assertEqual(self.report()["contracts"][0]["outcome"], "ended")
        self.assertEqual(D(self.account(berta)["billed"]), 0)
        self.assertEqual([bool(r["retraction"]) for r in store.death_reports(self.ada)["reports"]], [True, True, False])

    def test_refused_continuation_is_stored_without_the_report(self):
        with self.assertRaisesRegex(ValueError, "Höchstalter"):
            self.continue_with(birth_date=f"{TODAY.year - 95}-01-01")
        self.assertEqual(store.death_reports(self.ada)["reports"], [])
        self.assertEqual(store.policy_holders(self.pid)["requests"][0]["outcome"], "rejected")
        self.assertEqual((self.status(str(TODAY)), store.portal_locked(self.ada)), ("active", False))

    def test_transferred_contract_continues_when_the_previous_holder_dies(self):
        berta = self.change(str(TODAY))
        self.assertEqual(self.report()["contracts"][0]["outcome"], "closed")
        self.assertEqual((self.status(str(TODAY)), self.holder(str(TODAY)), self.letters("death")), ("active", berta, []))
        late = str(TODAY + timedelta(days=60))
        daily.run_dunning(late)
        self.assertEqual({r["customer_id"] for r in self.rows("SELECT customer_id FROM dunning_cases")}, {berta})
        store.change_policy(self.pid, {"children": 3}, str(TODAY), "Geburt")

    def test_death_of_a_new_holder(self):
        berta = self.change(self.day(150))
        with self.assertRaisesRegex(ValueError, "künftiger Wechsel"):
            self.report(customer=berta)
        with self.at(self.day(160)):  # Tod vor der Übernahme, aber erst danach gemeldet
            self.assertEqual(self.report(self.day(140), berta)["contracts"][0]["effective_at"], self.day(150))
            self.assertEqual((D(self.account(berta)["billed"]), self.status(self.day(150))), (0, "cancelled"))
            with self.assertRaisesRegex(ValueError, "Todesfallmeldung"):
                store.withdraw_cancellation(self.pid)
            store.retract_death(berta, "Verwechslung", "tester")
            self.assertEqual((self.holder(self.day(150)), self.status(self.day(150))), (berta, "active"))
            self.assertGreater(D(self.account(berta)["billed"]), 0)


class PortalTests(DeathCase):
    def login(self, name):
        handler = request("/api/auth/login", {"username": name, "password": PASSWORD})
        cookie = next((v for k, v in handler.sent if k == "Set-Cookie"), "").split(";")[0]
        return handler, {"Cookie": cookie}

    def test_access_is_locked_immediately_and_returns_after_the_retraction(self):
        auth.create_user("kundin", PASSWORD, ["customer"], self.ada)
        auth.create_user("beides", PASSWORD, ["customer", "internal"], self.ada)
        _, cookie = self.login("kundin")
        _, both = self.login("beides")
        both = confirm_cookie(both)
        self.assertEqual(request("/api/customer/policies", headers=cookie).status, 200)
        self.report()
        auth.create_user("spaeter", PASSWORD, ["customer"], self.ada)
        self.assertEqual(request("/api/customer/policies", headers=cookie).status, 401)
        self.assertIsNone(request("/api/auth/session", headers=cookie).json()["user"])
        for name in ("kundin", "spaeter"):
            handler, headers = self.login(name)
            self.assertEqual((handler.status, headers["Cookie"]), (401, ""))
            self.assertNotIn("Tod", handler.json()["error"])
        self.assertEqual(request("/api/customer/policies", headers=both).status, 403)
        self.assertEqual(request("/api/internal/policies", headers=both).status, 200)
        admin = dict(USERS["internal"], roles=["admin"])
        self.assertTrue(all(a["portal_locked"] for a in request("/api/admin/accounts", user=admin).json()["accounts"]))
        self.retract()
        self.assertEqual(request("/api/customer/policies", headers=cookie).status, 200)
        documents = request(f"/api/customer/policies/{self.pid}/documents", headers=cookie).json()["documents"]
        self.assertNotIn("Carla", str(documents))
        self.assertIn("death", [d["kind"] for d in request(
            f"/api/internal/policies/{self.pid}/documents", user=USERS["internal"]).json()["documents"]])

    def test_routes_are_internal_and_validate_their_input(self):
        base = f"/customers/{self.ada}/death"
        body = {"date_of_death": ago(10), "evidence": "Anruf", "contact": CONTACT}
        own = dict(USERS["customer"], customer_id=self.ada)
        self.assertEqual(request("/api/customer" + base, body, own).status, 404)
        self.assertEqual(request("/api/internal" + base, body, own).status, 403)
        for wrong in ({}, {"evidence": "x"}, dict(body, fremd=1)):
            self.assertEqual(request("/api/internal" + base, wrong, USERS["internal"]).status, 400)
        self.assertEqual(request("/api/internal" + base, body, USERS["internal"]).status, 200)
        customer, = request("/api/internal/customers", user=USERS["internal"]).json()["customers"]
        self.assertEqual(customer["date_of_death"], ago(10))
        self.assertEqual(request("/api/internal" + base, user=USERS["internal"]).json()["running"], [])
        self.assertEqual(request("/api/internal" + base + "/retract", {"reason": ""}, USERS["internal"]).status, 400)
        self.assertEqual(request("/api/internal" + base + "/retract", {"reason": "Irrtum"}, USERS["internal"]).status, 200)

    def test_customer_without_contract_is_locked_too(self):
        lonely = store.submit(dict(RISK, postal_code="80331"), calculate_demo(dict(RISK, postal_code="80331")),
                              str(TODAY), customer=BERTA)["customer_id"]
        self.assertEqual(self.report(customer=lonely)["contracts"], [])
        self.assertTrue(store.portal_locked(lonely))


if __name__ == "__main__":
    unittest.main()
