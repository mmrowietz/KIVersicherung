"""Tarifwechsel laufender Verträge."""
import sqlite3
import threading
import unittest
from contextlib import closing
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal as D
from unittest.mock import patch

from business_time import today
from api_client import USERS, request
from holder_case import BERTA, RISK, HolderCase
from backend.database import applications as store
from backend.jobs import daily
from backend.modules.documents import service as documents
from backend.modules.policies.change_reviews import HOLDER, RENEWAL, TARIFF, TERMINATION
from backend.modules.policies.periods import one_year_later
from backend.modules.products import catalog
from backend.modules.products.demo_tariff import DEMO_VERSION, DETAILED_DEMO_VERSION, EXTENDED_DEMO_VERSION, LEGACY_DEMO_VERSION, calculate_demo
from backend.modules.products.tariff_change import TariffChangeRules, check_targets, differences

CONTACT = {"first_name": "Carla", "last_name": "Kontakt", "street": "Briefweg", "house_number": "9",
           "postal_code": "50667", "city": "Köln"}
VERSIONS = {v.version: v for v in (LEGACY_DEMO_VERSION, DEMO_VERSION, EXTENDED_DEMO_VERSION, DETAILED_DEMO_VERSION)}


def premium(version, **risk):
    return D(calculate_demo(dict(RISK, **risk), VERSIONS[version])["premium"])


class TariffCase(HolderCase):
    """Unbefristeter Vertrag von Ada mit ``demo-2``, der seit 100 Tagen läuft. Tag 100 ist heute."""
    begins_in = -100

    def switch_to(self, version="demo-3", day=100, expected=None, **options):
        if expected is None:
            offer = store.tariff_options(self.pid, self.day(day), customer_id=options.get("customer_id"))["options"]
            expected = next((o["premium"] for o in offer if o["version"] == version), None)
        return store.change_tariff(self.pid, version, self.day(day), expected, "tester", **options)

    def stand(self, day):
        """Tarif und Beitrag an einem Tag."""
        quote = store.policy_at(self.pid, self.day(day))["quote"]
        return quote["version"], D(quote["premium"])

    def requests(self):
        return self.rows(f"SELECT * FROM {TARIFF.rows} ORDER BY id")

    def total(self, customer=None):
        return sum(D(i["amount"]) for i in self.rows("SELECT * FROM invoices") if customer in (None, i["customer_id"]))

    def owed(self, *parts):
        """Beitrag des ersten Jahres aus Abschnitten (Tage, Jahresbeitrag)."""
        return sum((annual * days / self.days).quantize(D("0.01")) for days, annual in parts)

    def letters(self, kind="endorsement"):
        return self.rows("SELECT * FROM documents WHERE kind = ? ORDER BY recorded_at, rowid", kind)

    @property
    def days(self):
        return (one_year_later(self.start) - self.start).days


class ComparisonTests(TariffCase):
    def test_shows_both_premiums_and_differences_without_saving(self):
        before = self.rows("SELECT COUNT(*) AS n FROM policy_changes") + self.requests()
        result = store.tariff_options(self.pid)
        self.assertEqual((result["version"], result["premium"], result["effective_at"]), ("demo-2", str(self.premium), self.day(100)))
        option, detailed = result["options"]
        self.assertEqual((detailed["version"], detailed["outcome"]), ("demo-4", "accepted"))
        self.assertEqual((option["version"], option["outcome"], option["premium"]), ("demo-3", "accepted", str(premium("demo-3"))))
        self.assertEqual(option["differences"], ["Neu: Schlüsselverlust, bis 50000 EUR",
                                                 "Private Haftpflicht: bis 20000000 EUR statt bis 10000000 EUR"])
        self.assertNotEqual(premium("demo-3"), self.premium)
        self.assertEqual(self.rows("SELECT COUNT(*) AS n FROM policy_changes") + self.requests(), before)

    def test_tariff_outside_its_validity_is_unavailable(self):
        with patch.dict(catalog.VERSIONS, {("phv-demo", "demo-3"): replace(EXTENDED_DEMO_VERSION, valid_until=today())}):
            self.assertEqual(store.tariff_options(self.pid)["options"][0]["outcome"], "accepted")
            self.assertEqual(store.tariff_options(self.pid, self.day(101))["options"][0]["outcome"], "unavailable")
            with self.assertRaisesRegex(ValueError, "nicht verfügbar"):
                self.switch_to(day=101)
        self.assertEqual(self.requests(), [])


class ChangeTests(TariffCase):
    def test_switch_today_creates_state_letter_and_settlement_together(self):
        result = self.switch_to(reason="Mehr Deckung")
        new = premium("demo-3")
        self.assertEqual((result["version"], result["premium"]), ("demo-3", str(new)))
        self.assertEqual((self.stand(99), self.stand(100)), (("demo-2", self.premium), ("demo-3", new)))
        self.assertEqual(self.total(), self.owed((100, self.premium), (self.days - 100, new)))
        letter, = self.letters()
        for text in ("Tarif: demo-3", str(new), "Schlüsselverlust", "20000000", self.day(100)):
            self.assertIn(text, letter["content"])
        entry, = self.requests()
        self.assertEqual((entry["outcome"], entry["previous_version"], entry["tariff_version"], entry["previous_premium"],
                          entry["premium"], entry["reason"], entry["ruleset"]),
                         ("accepted", "demo-2", "demo-3", str(self.premium), str(new), "Mehr Deckung", "phv-tariff-change-demo-v2"))
        self.assertEqual(store.list_policies()[0]["quote"]["version"], "demo-3")
        self.assertEqual(len(self.rows("SELECT * FROM domain_events WHERE kind = 'PolicyChanged'")), 1)

    def test_application_and_past_knowledge_keep_the_former_version(self):
        self.switch_to()
        application = next(a for a in store.list_applications() if a["id"] == self.app)
        self.assertEqual(application["quote"]["version"], "demo-2")
        issued = self.rows("SELECT recorded_at FROM policy_versions WHERE change_key = 'issue'")[0]["recorded_at"]
        self.assertEqual(store.policy_at(self.pid, self.day(100), issued)["quote"]["version"], "demo-2")

    def test_planned_switch_and_return_on_the_same_day(self):
        self.switch_to(day=150)
        self.assertEqual((self.stand(149)[0], self.stand(150)[0]), ("demo-2", "demo-3"))
        with self.assertRaisesRegex(ValueError, f"Zum {self.day(150)} ist bereits ein Tarifwechsel erfasst"):
            self.switch_to(day=120, expected="1")
        self.switch_to("demo-2", day=150)
        self.assertEqual((self.stand(150), self.total()), (("demo-2", self.premium), self.premium))
        self.assertEqual(len(self.requests()), 2)

    def test_age_on_the_day_of_the_switch_counts(self):
        born = today() + timedelta(days=20)
        store.correct_birth_date(self.ada, str(date(born.year - 30, born.month, min(born.day, 28))), "Ausweis geprüft")
        young, old = store.tariff_options(self.pid, self.day(100)), store.tariff_options(self.pid, self.day(130))
        self.assertEqual([o["options"][0]["premium"] for o in (young, old)],
                         [str(premium("demo-3", age=29)), str(premium("demo-3", age=30))])
        self.switch_to(day=130)
        self.assertEqual(self.stand(130)[1], premium("demo-3", age=30))

    def test_changed_premium_since_the_comparison_prevents_the_switch(self):
        seen = store.tariff_options(self.pid)["options"][0]["premium"]
        store.change_policy(self.pid, {"children": 2}, self.day(100), "Geburt")
        for value in (seen, None, float(premium("demo-3", children=2))):
            with self.assertRaisesRegex(ValueError, "erneut vergleichen"):
                store.change_tariff(self.pid, "demo-3", self.day(100), value, "tester")
        self.assertEqual((self.requests(), self.stand(100)[0]), ([], "demo-2"))

    def test_invalid_dates_and_targets_are_rejected(self):
        for version in ("demo-1", "demo-2", "unbekannt", None, 3, ["demo-3"]):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "nicht vorgesehen"):
                store.change_tariff(self.pid, version, self.day(100), "1", "tester")
        with self.assertRaisesRegex(ValueError, "ab heute"):
            self.switch_to(day=99)
        with self.assertRaisesRegex(ValueError, "Police nicht gefunden"):
            store.tariff_options("unbekannt")
        store.cancel(self.pid, self.day(130), reason="customer_request")
        with self.assertRaisesRegex(ValueError, "kein aktiver Vertrag"):
            self.switch_to(day=130)
        self.assertEqual(self.requests(), [])

    def test_a_failure_leaves_nothing_behind(self):
        with patch.object(documents, "create_endorsement", side_effect=RuntimeError("Abbruch")), self.assertRaises(RuntimeError):
            self.switch_to()
        self.assertEqual((self.requests(), self.rows("SELECT * FROM policy_changes"), self.stand(100)[0], self.total()),
                         ([], [], "demo-2", self.premium))

    def test_parallel_requests_switch_once(self):
        results, value = [], str(premium("demo-3"))

        def run():
            try:
                results.append(store.change_tariff(self.pid, "demo-3", self.day(100), value, "tester")["version"])
            except ValueError as error:
                results.append(str(error))
        threads = [threading.Thread(target=run) for _ in range(3)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual((results.count("demo-3"), len(results), len(self.requests()), len(self.letters())), (1, 3, 1, 1))

    def test_database_protects_the_version(self):
        self.switch_to()
        row = self.rows("SELECT * FROM policy_changes")[0]
        with closing(store.open_store()) as db:
            for values in ({"id": "x", "tariff_version": None}, {"id": "x", "kind": "family"}):
                copy = {**row, **values}
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(f"INSERT INTO policy_changes ({', '.join(copy)}) VALUES ({', '.join('?' for _ in copy)})", tuple(copy.values()))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE policy_changes SET tariff_version = 'demo-2'")

    def test_disclosure_contains_the_request(self):
        self.switch_to()
        tables = {t["name"]: t["records"] for t in store.disclose(self.ada, "Anfrage", "tester")["tables"]}
        self.assertEqual(tables["policy_tariff_requests"][0]["tariff_version"], "demo-3")


class LegacyTests(TariffCase):
    risk = dict(RISK, age=95)

    def setUp(self):
        with patch("holder_case.calculate_demo", lambda risk: calculate_demo(risk, LEGACY_DEMO_VERSION)):
            super().setUp()

    def test_acceptance_rules_of_the_new_tariff_reject_and_are_recorded(self):
        options = store.tariff_options(self.pid)["options"]
        self.assertEqual([(o["version"], o["outcome"], o["premium"]) for o in options],
                         [("demo-2", "rejected", None), ("demo-3", "rejected", None), ("demo-4", "rejected", None)])
        with self.assertRaisesRegex(ValueError, "Höchstalter"):
            self.switch_to()
        entry, = self.requests()
        self.assertEqual((entry["outcome"], entry["change_id"], entry["premium"], entry["acceptance_ruleset"]),
                         ("rejected", None, None, "phv-acceptance-demo-v2"))
        self.assertEqual((self.stand(100)[0], self.letters(), self.rows("SELECT * FROM policy_changes")), ("demo-1", [], []))
        self.assertEqual(store.tariff_options(self.pid)["requests"][0]["outcome"], "rejected")


class LaterProcessTests(TariffCase):
    def test_later_change_uses_the_new_tariff(self):
        self.switch_to()
        store.change_policy(self.pid, {"children": 2}, self.day(150), "Geburt")
        self.assertEqual(self.stand(150), ("demo-3", premium("demo-3", children=2)))

    def test_change_recorded_earlier_is_repriced(self):
        store.change_policy(self.pid, {"children": 2}, self.day(150), "Geburt")
        self.switch_to()
        self.assertEqual([self.stand(d) for d in (99, 100, 150)],
                         [("demo-2", self.premium), ("demo-3", premium("demo-3")), ("demo-3", premium("demo-3", children=2))])
        self.assertIn("Aktualisierter", self.letters()[-1]["title"])

    def test_retroactive_correction_keeps_the_former_tariff_before_the_switch(self):
        self.switch_to()
        store.correct_birth_date(self.ada, "1950-01-01", "Ausweis geprüft")
        old, new = premium("demo-2", age=70), premium("demo-3", age=70)
        self.assertEqual((self.stand(0), self.stand(99), self.stand(100)), (("demo-2", old), ("demo-2", old), ("demo-3", new)))
        self.assertEqual(self.total(), self.owed((100, old), (self.days - 100, new)))

    def test_cancellation_hides_a_planned_switch_until_it_is_withdrawn(self):
        self.switch_to(day=150)
        store.cancel(self.pid, self.day(130), reason="customer_request")
        self.assertEqual(self.total(), self.owed((130, self.premium)))
        with self.assertRaisesRegex(ValueError, "bereits ein Tarifwechsel"):
            self.switch_to(day=110, expected="1")
        store.withdraw_cancellation(self.pid)
        self.assertEqual((self.stand(149)[0], self.stand(150)[0]), ("demo-2", "demo-3"))
        self.assertEqual(self.total(), self.owed((150, self.premium), (self.days - 150, premium("demo-3"))))

    def test_cancellation_follows_the_terms_of_the_current_tariff(self):
        terms = replace(EXTENDED_DEMO_VERSION.termination_terms, version="lang-v1", cancellation_notice_days=60)
        with patch.dict(catalog.VERSIONS, {("phv-demo", "demo-3"): replace(EXTENDED_DEMO_VERSION, termination_terms=terms)}):
            self.switch_to()
            with self.assertRaisesRegex(ValueError, "Vor- oder Rückdatierungsfrist"):
                store.cancel(self.pid, self.day(130), reason="customer_request")
            store.cancel(self.pid, self.day(160), reason="customer_request")
        self.assertEqual({r["ruleset"] for r in self.rows(f"SELECT ruleset FROM {TERMINATION.rows}")}, {"lang-v1"})
        self.assertEqual(store.policy_at(self.pid, self.day(160))["tariff_version"], "demo-3")

    def test_follow_up_invoice_uses_the_new_premium(self):
        self.switch_to()
        renewal = one_year_later(self.start)
        with self.at(str(renewal)):
            daily.run(str(renewal))
        self.assertEqual(self.rows("SELECT amount FROM invoices WHERE period_from = ? AND kind = 'premium'", str(renewal))[0]["amount"],
                         str(premium("demo-3")))


class HolderTests(TariffCase):
    def test_new_holder_takes_over_the_tariff(self):
        self.switch_to()
        berta = self.change(self.day(130))
        age = store.policy_at(self.pid, self.day(130))["inputs"]["age"]
        new = premium("demo-3", age=age, family="Couple", children=1, postal_code="80331")
        self.assertEqual((self.holder(self.day(130)), self.stand(130)), (berta, ("demo-3", new)))
        policy = self.letters("policy")[-1]
        self.assertEqual(policy["customer_id"], berta)
        for text in ("Tarif demo-3", "Schlüsselverlust"):
            self.assertIn(text, policy["content"])
        details = self.rows(f"SELECT details FROM {HOLDER.rows}")[0]["details"]
        self.assertIn('"demo-3"', details)
        self.assert_consistent()

    def test_planned_transfer_allows_a_switch_only_from_its_date(self):
        berta = self.change(self.day(130))
        with self.assertRaisesRegex(ValueError, f"erst ab dem {self.day(130)}"):
            self.switch_to(expected="1")
        self.switch_to(day=130)
        self.assertEqual((self.requests()[0]["customer_id"], self.stand(130)[0], self.letters()[0]["customer_id"]), (berta, "demo-3", berta))
        self.assert_consistent()

    def test_transfer_recorded_later_drops_switches_after_its_date(self):
        self.switch_to(day=150)
        self.change(self.day(130))
        self.assertEqual([self.stand(d)[0] for d in (129, 130, 150)], ["demo-2"] * 3)

    def test_transfer_on_the_day_of_the_switch_keeps_the_tariff(self):
        self.switch_to(day=130)
        self.change(self.day(130))
        self.assertEqual((self.stand(129)[0], self.stand(130)[0]), ("demo-2", "demo-3"))
        self.assertIn('"demo-3"', self.rows(f"SELECT details FROM {HOLDER.rows}")[0]["details"])

    def test_retracted_death_removes_the_switch_of_the_new_holder(self):
        store.report_death(self.ada, self.day(99), "Anruf", CONTACT, "tester", continuation={
            "policy_id": self.pid, "customer": BERTA, "family": "Couple", "children": 1, "birth_date": "1980-05-05"})
        self.switch_to(day=110)
        self.assertEqual(self.stand(110)[0], "demo-3")
        store.retract_death(self.ada, "Verwechslung", "tester")
        self.assertEqual((self.stand(110), self.total(self.ada), self.total()), (("demo-2", self.premium), self.premium, self.premium))
        self.assertEqual(self.holder(self.day(110)), self.ada)

    def test_death_ends_the_contract_with_its_tariff(self):
        self.switch_to()
        store.report_death(self.ada, self.day(100), "Anruf", CONTACT, "tester")
        with self.assertRaisesRegex(ValueError, "Todesfallmeldung"):
            self.switch_to("demo-2", expected="1")
        store.retract_death(self.ada, "Verwechslung", "tester")
        self.assertEqual(self.stand(120), ("demo-3", premium("demo-3")))


class RenewalTests(TariffCase):
    begins_in, term_days = -340, 365

    def test_renewal_keeps_the_tariff_valid_at_the_end(self):
        self.switch_to(day=350)
        daily.run_renewals()
        until = date.fromisoformat(self.term_end)
        self.assertEqual([self.stand(d)[0] for d in (349, 350, 370)], ["demo-2", "demo-3", "demo-3"])
        details = self.rows(f"SELECT details FROM {RENEWAL.rows}")[0]["details"]
        self.assertIn('"demo-3"', details)
        self.assertEqual(self.rows("SELECT amount FROM invoices WHERE period_from = ?", str(until))[0]["amount"], str(premium("demo-3")))

    def test_switch_after_the_renewal_covers_the_new_term(self):
        daily.run_renewals()
        self.switch_to(day=350)
        self.assertEqual(self.stand(370), ("demo-3", premium("demo-3")))
        self.assertIn("Aktualisierte", self.letters("renewal")[-1]["title"])
        self.assertIn(str(premium("demo-3")), self.letters("renewal")[-1]["content"])

    def test_switch_beyond_the_agreed_end_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "kein aktiver Vertrag"):
            self.switch_to(day=365)


class PortalTests(TariffCase):
    def user(self, customer):
        return dict(USERS["customer"], customer_id=customer)

    def url(self, day=100, area="customer"):
        return f"/api/{area}/policies/{self.pid}/tariff?effective_at={self.day(day)}"

    def body(self, day=100, **values):
        return {"version": "demo-3", "effective_at": self.day(day), "expected_premium": str(premium("demo-3")), **values}

    def test_customer_compares_and_switches(self):
        shown = request(self.url(), None, self.user(self.ada))
        self.assertEqual((shown.status, shown.json()["tariff"]["options"][0]["premium"]), (200, str(premium("demo-3"))))
        done = request(self.url().split("?")[0], self.body(), self.user(self.ada))
        self.assertLess(done.status, 300)
        self.assertEqual((done.json()["tariff"]["version"], self.requests()[0]["recorded_by"]), ("demo-3", "customer"))

    def test_internal_area_and_unknown_fields(self):
        self.assertEqual(request(self.url(area="internal"), None, USERS["internal"]).status, 200)
        self.assertEqual(request(self.url(area="internal").split("?")[0], self.body(actor="x"), USERS["internal"]).status, 400)
        self.assertEqual(self.requests(), [])

    def test_other_and_former_holders_have_no_access(self):
        berta = self.change(self.day(100))
        former = request(self.url(), None, self.user(self.ada))
        self.assertEqual(former.status, 400)
        self.assertNotIn("demo", str(former.json()))
        self.assertGreaterEqual(request(self.url().split("?")[0], self.body(), self.user(self.ada)).status, 400)
        self.assertEqual(request(self.url(), None, self.user("fremd")).status, 404)
        self.assertEqual(request(self.url(), None, self.user(berta)).status, 200)
        self.assertEqual(self.requests(), [])


class RuleTests(unittest.TestCase):
    def test_targets_must_be_compatible(self):
        key = lambda v: ("phv-demo", v.version)
        source = replace(DEMO_VERSION, tariff_change_rules=TariffChangeRules("v", ("demo-3",)))
        check_targets({key(source): source, key(EXTENDED_DEMO_VERSION): replace(EXTENDED_DEMO_VERSION, tariff_change_rules=None)})
        plan = replace(DEMO_VERSION.payment_plan_rules, version="anders")
        limit = replace(DEMO_VERSION.acceptance_rules, max_active_contracts=2)
        for values in ({"renewal_rules": None}, {"payment_plan_rules": plan}, {"acceptance_rules": limit}):
            target = replace(EXTENDED_DEMO_VERSION, tariff_change_rules=None, **values)
            with self.subTest(values=list(values)), self.assertRaisesRegex(ValueError, "nicht vereinbar"):
                check_targets({key(source): source, key(target): target})
        for targets in (("demo-2",), ("fehlt",)):
            broken = replace(DEMO_VERSION, tariff_change_rules=TariffChangeRules("v", targets))
            with self.assertRaisesRegex(ValueError, "vorhandene Version"):
                check_targets({key(broken): broken})

    def test_rules_need_version_targets_and_event(self):
        for values in (("", ("a",)), ("v", ()), ("v", ("a", "a"))):
            with self.assertRaises(ValueError):
                TariffChangeRules(*values)
        events = replace(DEMO_VERSION.business_events, codes=("customer_cancellation",))
        with self.assertRaisesRegex(ValueError, "Wechselregel"):
            replace(DEMO_VERSION, business_events=events, renewal_rules=None)

    def test_differences_cover_removed_and_reworded_benefits(self):
        self.assertIn("Entfällt: Schlüsselverlust, bis 50000 EUR", differences(EXTENDED_DEMO_VERSION, DEMO_VERSION))
        self.assertEqual(differences(LEGACY_DEMO_VERSION, DEMO_VERSION), [])
        item, = DEMO_VERSION.contents
        reworded = replace(DEMO_VERSION, contents=(replace(item, description="Neu gefasst.", limit=None),))
        self.assertEqual(len(differences(DEMO_VERSION, reworded)), 2)

    def test_new_tariff_is_offered_while_the_default_stays(self):
        self.assertEqual(calculate_demo(RISK)["version"], "demo-2")
        self.assertEqual(catalog.new_business_version("phv-demo", "demo-3").version, "demo-3")
        with self.assertRaises(ValueError):
            catalog.new_business_version("phv-demo", "demo-1")


if __name__ == "__main__":
    unittest.main()
