"""Verlängerung befristeter Verträge und Vorschläge, sie nicht zu verlängern."""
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
from demo_customers import DEMO_CUSTOMER
from holder_case import BERTA, RISK, HolderCase, formerly_rejected
import reasons
from backend.database import applications as store
from backend.jobs import daily
from backend.modules.documents import service as documents
from backend.modules.policies.change_reviews import RENEWAL
from backend.modules.policies.periods import one_year_later, year_end_from
from backend.modules.products import catalog
from backend.modules.products.demo_tariff import DEMO_VERSION, calculate_demo
from backend.modules.products.renewal import RenewalRules

CONTACT = {"first_name": "Carla", "last_name": "Kontakt", "street": "Briefweg", "house_number": "9",
           "postal_code": "50667", "city": "Köln"}


def birthday(age):
    """Geburtsdatum, mit dem diese Altersgrenze während der ersten Laufzeit erreicht wird."""
    day = today() - timedelta(days=135)
    return str(date(day.year - age, day.month, min(day.day, 28)))


def premium(**risk):
    return D(calculate_demo(dict(RISK, **risk))["premium"])


class RenewalCase(HolderCase):
    """Einjähriger Vertrag von Ada. Sein Ende liegt 35 Tage zurück, der Lauf davor wird mit gestellter Uhr nachgespielt."""
    begins_in, term_days = -400, 365

    def setUp(self):
        super().setUp()
        self.until = str(one_year_later(date.fromisoformat(self.term_end)))

    def near(self, days):
        """Tag relativ zum ersten vereinbarten Ende."""
        return str(date.fromisoformat(self.term_end) + timedelta(days=days))

    def renew(self, days=-30, job=daily.run_renewals):
        with self.at(self.near(days)):
            result = job(self.near(days))
        self.assertEqual(0, sum(r["failed"] for r in result) if isinstance(result, list) else result["failed"], self.rows(
            "SELECT detail FROM job_run_items WHERE outcome = 'failed'"))
        return result

    def renewals(self, results):
        return next(result for result in results if result["job"] == daily.RENEWAL_JOB)

    def decisions(self):
        return self.rows(f"SELECT * FROM {RENEWAL.rows} ORDER BY id")

    def letters(self, kind):
        return self.rows("SELECT * FROM documents WHERE policy_id = ? AND kind = ? ORDER BY recorded_at", self.pid, kind)

    def premiums(self):
        return self.rows("SELECT * FROM invoices WHERE policy_id = ? AND kind = 'premium' ORDER BY period_from", self.pid)

    def policy(self, day=None):
        return next(p for p in store.list_policies(effective=day) if p["id"] == self.pid)

    def total(self, customer=None):
        return sum(D(i["amount"]) for i in self.rows("SELECT * FROM invoices WHERE policy_id = ?", self.pid)
                   if customer in (None, i["customer_id"]))

    def other_contract(self, start, customer=DEMO_CUSTOMER, end=None):
        risk = dict(RISK, postal_code=customer["postal_code"])
        with self.at(self.near(-70)):
            app = store.submit(risk, calculate_demo(risk), start, customer=customer, end=end)
            return store.issue(app["id"])["policy_id"]


class RenewalTests(RenewalCase):
    def test_renews_once_thirty_days_before_the_end(self):
        self.assertEqual((self.policy()["effective_until"], self.policy()["renews"]), (self.term_end, True))
        self.assertEqual(self.renew(-31)["checked"], 0)
        self.assertEqual(self.renew()["created"], 1)
        self.assertEqual(self.renewals(self.renew(-29, daily.run_all))["created"], 0)
        self.assertEqual([(d["outcome"], d["effective_at"], d["renewed_until"]) for d in self.decisions()],
                         [("renewed", self.term_end, self.until)])
        first, second = self.premiums()
        self.assertEqual((first["period_to"], second["period_from"], second["period_to"], second["amount"], second["due_date"]),
                         (self.term_end, self.term_end, self.until, str(self.premium), self.term_end))
        letter, = self.letters("renewal")
        for text in (self.term_end, self.until, str(self.premium), "Frist von 14 Tagen", "Testweg"):
            self.assertIn(text, letter["content"])
        self.assertEqual((self.policy()["effective_until"], self.policy()["renews"]), (self.until, True))
        self.assertIsNone(store.policy_at(self.pid, self.until))
        self.assertEqual(store.policy_at(self.pid, self.near(-1))["effective_until"], self.term_end)
        self.assertEqual(len(self.rows("SELECT * FROM domain_events WHERE kind = 'PolicyRenewed'")), 1)
        item, = self.rows("SELECT * FROM job_run_items WHERE detail LIKE 'Verlängert%'")
        self.assertEqual(item["invoice_id"], second["id"])
        self.assertTrue(any("verlängert sich danach" in d["content"] for d in self.letters("policy")))

    def test_missed_runs_are_caught_up_without_gaps(self):
        with self.at(self.near(400)):
            results = daily.run_all(self.near(400))
        self.assertEqual([(r["created"], r["failed"]) for r in results if r["job"] in (daily.RENEWAL_JOB, daily.ADJUSTMENT_JOB, daily.TRANSFER_JOB)], [(2, 0), (0, 0), (0, 0)])
        spans = [(p["period_from"], p["period_to"]) for p in self.premiums()]
        self.assertEqual([a[1] for a in spans[:-1]], [b[0] for b in spans[1:]])
        self.assertEqual((len(spans), len(self.letters("renewal"))), (3, 2))

    def test_parallel_runs_decide_once(self):
        with self.at(self.near(-30)):
            threads = [threading.Thread(target=daily.run_renewals, args=(self.near(-30),)) for _ in range(3)]
            [t.start() for t in threads]
            [t.join() for t in threads]
        self.assertEqual((len(self.decisions()), len(self.premiums()), len(self.letters("renewal"))), (1, 2, 1))

    def test_a_failure_leaves_nothing_behind(self):
        with patch.object(documents, "create_renewal_document", side_effect=RuntimeError("Abbruch")), self.at(self.near(-30)):
            self.assertEqual(daily.run_renewals(self.near(-30))["failed"], 1)
        self.assertEqual((self.decisions(), len(self.premiums()), self.policy()["effective_until"]), ([], 1, self.term_end))
        self.renew(-29)
        self.assertEqual((len(self.decisions()), len(self.premiums())), (1, 2))

    def test_contract_without_agreed_renewal_ends(self):
        rules = replace(DEMO_VERSION, renewal_rules=None)
        with patch.dict(catalog.VERSIONS, {("phv-demo", "demo-2"): rules}):
            old = self.other_contract(str(self.start), BERTA, self.term_end)
        self.assertEqual(self.renew()["checked"], 1)
        policy = next(p for p in store.list_policies() if p["id"] == old)
        self.assertEqual((policy["effective_until"], policy["renews"]), (self.term_end, False))
        with self.assertRaisesRegex(ValueError, "vereinbarten Vertragsende"):
            store.cancel(old, self.term_end, reason="customer_request")

    def test_a_rule_alone_never_ends_the_contract(self):
        self.other_contract(self.near(100))
        self.renew()
        decision, = self.decisions()
        self.assertEqual((decision["outcome"], decision["renewed_until"]), ("renewed", self.until))
        for text in ("nicht gekündigt", "zulässige Anzahl"):
            self.assertIn(text, decision["decision_reason"])
        self.assertEqual((len(self.premiums()), self.policy()["effective_until"], self.policy()["renews"]), (2, self.until, True))
        self.assertEqual(self.policy(self.near(1))["status"], "active")

    def test_formerly_rejected_renewals_stay_rejected(self):
        with self.at(self.near(-30)):
            formerly_rejected(self.pid)
        self.assertEqual(self.renew(-20)["checked"], 0)
        self.assertEqual((self.policy()["renews"], self.policy(self.near(1))["status"]), (False, "ended"))

    def test_disclosure_contains_the_decision(self):
        self.renew()
        tables = {t["name"]: t["records"] for t in store.disclose(self.ada, "Anfrage", "tester")["tables"]}
        self.assertEqual(tables["policy_renewals"][0]["outcome"], "renewed")

    def test_database_rejects_invalid_or_duplicate_renewals(self):
        self.renew()
        row = self.rows("SELECT * FROM policy_changes WHERE kind = 'renewal'")[0]
        with closing(store.open_store()) as db:
            for values in ({"id": "x"}, {"id": "x", "effective_at": self.until}, {"id": "x", "effective_at": self.until, "renewed_until": None}):
                copy = {**row, **values}
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(f"INSERT INTO policy_changes ({', '.join(copy)}) VALUES ({', '.join('?' for _ in copy)})", tuple(copy.values()))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE policy_changes SET renewed_until = '2099-01-01' WHERE id = ?", (row["id"],))

    def test_portal_shows_the_new_term(self):
        self.renew()
        shown = request("/api/customer/policies", None, dict(USERS["customer"], customer_id=self.ada)).json()["policies"][0]
        self.assertEqual((shown["effective_until"], shown["renews"]), (self.until, True))


class AgeTests(RenewalCase):
    risk = dict(RISK, age=29, birth_date=birthday(30))

    def test_age_on_the_renewal_day_sets_the_premium(self):
        self.renew()
        self.assertEqual(self.premiums()[1]["amount"], str(premium(age=30)))
        self.assertNotEqual(premium(age=30), self.premium)
        self.assertIn(str(premium(age=30)), self.letters("renewal")[0]["content"])

    def test_corrected_birth_date_reprices_the_new_term(self):
        self.renew()
        store.correct_birth_date(self.ada, "1950-01-01", "Ausweis geprüft")
        old = premium(age=70)
        self.assertEqual(self.total(), old * 2)
        self.assertEqual(self.policy()["effective_until"], self.until)
        self.assertIn("Aktualisierte", self.letters("renewal")[-1]["title"])


class MaximumAgeTests(RenewalCase):
    risk = dict(RISK, age=89, birth_date=birthday(90))

    def test_acceptance_rules_only_give_a_hint(self):
        self.renew()
        decision, = self.decisions()
        self.assertEqual((decision["outcome"], decision["acceptance_ruleset"]), ("renewed", "phv-acceptance-demo-v2"))
        self.assertIn("Höchstalter", decision["decision_reason"])

    def test_beyond_the_tariff_the_former_age_stays(self):
        with patch("backend.modules.policies.tariffs.has_price", return_value=False):
            self.renew()
        self.assertEqual((self.premiums()[1]["amount"], self.policy()["effective_until"]), (str(self.premium), self.until))

    def test_tariff_without_a_premium_only_gives_a_hint(self):
        with patch("backend.database.renewal_store.calculate_version", side_effect=ValueError("Ohne Tarif.")), patch(
                "backend.database.renewal_store._assess", return_value=({"ruleset": "r"}, "accepted", "", {})):
            self.renew()
        self.assertEqual(self.decisions()[0]["outcome"], "renewed")
        self.assertIn("Ohne Tarif.", self.decisions()[0]["decision_reason"])


class ProposalTests(RenewalCase):
    """Ada hat ab dem 100. Tag nach dem Ende einen weiteren Vertrag. Eine Person entscheidet, ob dieser hier endet."""
    def setUp(self):
        super().setUp()
        self.other_contract(self.near(100))

    def propose(self, days):
        return self.renew(days, daily.run_proposals)["created"]

    def listed(self, days):
        with self.at(self.near(days)):
            return store.list_proposals()

    def test_person_decides_in_time(self):
        self.assertEqual((self.propose(-131), self.propose(-130), self.propose(-129)), (0, 1, 0))
        proposal, = self.listed(-129)
        self.assertEqual((proposal["policy_id"], proposal["cause"], proposal["code"], proposal["earliest"]),
                         (self.pid, "renewal", "insurer_ordinary", self.term_end))
        self.assertIn("zulässige Anzahl", proposal["finding"])
        self.assertIn("ordinary-no-renewal", [item["code"] for item in proposal["preparation"]["reasons"]])
        self.assertEqual(proposal["preparation"]["deadlines"][0]["day"], proposal["decide_until"])
        self.assertLessEqual(proposal["decide_until"], self.near(-90))
        with self.at(proposal["decide_until"]):
            preparation = reasons.of_contract(self.pid)
            result = store.insurer_cancel(self.pid, "insurer_ordinary", self.term_end, reasons.pick(preparation, "ordinary-no-renewal"),
                                          preparation["fingerprint"], "tester")
        self.assertTrue(result)
        self.assertEqual([row["outcome"] for row in self.rows("SELECT outcome FROM termination_proposal_decisions")], ["approved"])
        self.assertIn("zulässige Anzahl", self.letters("cancellation")[-1]["content"])
        self.assertEqual((self.renew()["checked"], self.policy(self.near(1))["status"], self.listed(-80)), (0, "ended", []))

    def test_without_a_decision_the_contract_renews(self):
        self.propose(-130)
        until = date.fromisoformat(self.listed(-130)[0]["decide_until"])
        late = (until - date.fromisoformat(self.term_end)).days + 1
        self.assertEqual(self.listed(late), [])
        self.renew()
        self.assertEqual((self.policy()["effective_until"], self.policy(self.near(1))["status"]), (self.until, "active"))
        self.assertEqual(self.propose(-20), 0)

    def test_kept_contract_renews_and_is_not_proposed_again(self):
        self.propose(-130)
        with self.at(self.near(-120)):
            preparation = reasons.of_contract(self.pid)
            self.assertIn("keep-renewal", [item["code"] for item in preparation["reasons"]])
            reasons.reject_proposal(self.pid, "Der andere Vertrag wird beendet", "tester")
        self.assertEqual((self.propose(-119), self.listed(-119)), (0, []))
        self.renew()
        self.assertEqual(self.policy()["effective_until"], self.until)

    def test_too_late_for_a_notice_there_is_no_proposal(self):
        self.assertEqual(self.propose(-80), 0)

    def test_cancelled_contract_gets_no_proposal(self):
        with self.at(self.near(-131)):
            store.cancel(self.pid, self.term_end, reason="customer_request")
        self.assertEqual(self.propose(-130), 0)

    def test_database_keeps_one_proposal_per_end(self):
        self.propose(-130)
        row, = self.rows("SELECT * FROM termination_proposals")
        with closing(store.open_store()) as db:
            for values in ({"id": 99}, {"id": 99, "term_end": None}, {"id": 99, "term_end": "2099-01-01", "reason": None}):
                copy = {**row, **values}
                with self.assertRaises(sqlite3.IntegrityError, msg=values):
                    db.execute(f"INSERT INTO termination_proposals ({', '.join(copy)}) VALUES ({', '.join('?' for _ in copy)})", tuple(copy.values()))


class TerminationTests(RenewalCase):
    def cancel(self, day, on):
        with self.at(on):
            return store.cancel(self.pid, day, reason="customer_request", customer_id=self.ada)

    def test_cancellation_to_the_end_prevents_the_renewal(self):
        self.cancel(self.term_end, self.near(-60))
        self.assertFalse(self.policy()["renews"])
        self.assertEqual(self.renew()["checked"], 0)
        with self.at(self.near(-25)):
            store.withdraw_cancellation(self.pid)
        self.assertEqual(self.renew(-24)["created"], 1)

    def test_cancellation_after_the_renewal_reverses_it(self):
        self.renew()
        self.cancel(self.term_end, self.near(-20))
        self.assertEqual(self.total(), self.premium)
        self.assertEqual(store.policy_at(self.pid, self.near(1))["status"], "cancelled")
        self.assertEqual(self.policy()["cancelled_to"], self.term_end)
        self.assertEqual(self.renew(-19)["checked"], 0)
        with self.at(self.near(-18)):
            store.withdraw_cancellation(self.pid)
        self.assertEqual(self.total(), self.premium * 2)
        self.assertEqual(store.policy_at(self.pid, self.near(1))["effective_until"], self.until)
        self.assertEqual((len(self.decisions()), self.policy()["renews"], self.policy()["cancelled_to"]), (1, True, None))

    def test_cancellation_can_move_into_the_new_term(self):
        self.renew()
        self.cancel(self.term_end, self.near(-20))
        self.cancel(self.near(73), self.near(-19))
        self.assertEqual(store.policy_at(self.pid, self.near(72))["status"], "active")
        self.assertEqual(self.total(), self.premium + (self.premium * 73 / (date.fromisoformat(self.until) - date.fromisoformat(self.term_end)).days).quantize(D("0.01")))

    def test_insurer_can_cancel_to_the_end_of_the_term(self):
        with self.at(self.near(-100)):
            option = next(o for o in store.insurer_options(self.pid) if o["code"] == "insurer_ordinary")
            self.assertEqual((option["earliest"], option["allowed"]), (self.term_end, True), option)
            reasons.insurer_cancel(self.pid, "insurer_ordinary", self.term_end, "tester")
        self.assertEqual(self.renew()["checked"], 0)

    def test_revoked_contract_is_not_renewed(self):
        with self.at(self.day(1)):
            store.revoke_application(self.app, reason="customer_request")
        self.assertEqual(self.renew()["checked"], 0)
        self.assertFalse(self.policy()["renews"])


class ChangeTests(RenewalCase):
    def move(self, day, postal_code):
        store.change_customer(self.ada, {"postal_code": postal_code, "city": "Neustadt"}, day, "Umzug")

    def test_move_announced_before_the_renewal_applies_in_the_new_term(self):
        with self.at(self.near(-60)):
            self.move(self.near(0), "20115")
            self.move(self.near(100), "90115")
        self.assertEqual(self.policy()["effective_until"], self.term_end)
        self.renew()
        days = (date.fromisoformat(self.until) - date.fromisoformat(self.term_end)).days
        self.assertEqual([store.policy_at(self.pid, self.near(d))["inputs"]["postal_code"] for d in (-1, 0, 99, 100)],
                         ["10115", "20115", "20115", "90115"])
        cent = D("0.01")
        self.assertEqual(self.premiums()[1]["amount"], str(
            (premium(postal_code="20115") * 100 / days).quantize(cent) + (premium(postal_code="90115") * (days - 100) / days).quantize(cent)))
        self.assertEqual(len(self.letters("endorsement")), 2)

    def test_later_changes_cover_the_new_term(self):
        self.renew()
        with self.at(self.near(-20)):
            self.move(self.near(-10), "90115")
            store.change_policy(self.pid, {"children": 2}, self.near(50), "Geburt")
        self.assertEqual(store.policy_at(self.pid, self.near(10))["inputs"]["postal_code"], "90115")
        self.assertEqual(store.policy_at(self.pid, self.near(60))["inputs"]["children"], 2)
        self.assertEqual(self.policy()["effective_until"], self.until)
        self.assertEqual(len(self.letters("renewal")), 2)

    def test_new_holder_keeps_the_renewed_term(self):
        self.renew()
        with self.at(self.near(-20)):
            berta = self.change(self.near(-10))
        self.assertEqual((self.holder(self.near(5)), self.policy()["effective_until"]), (berta, self.until))
        self.assertEqual(self.letters("renewal")[-1]["customer_id"], berta)
        self.assertEqual(store.policy_at(self.pid, self.near(5))["inputs"]["family"], "Couple")
        with self.at(self.near(-19)):
            self.assertEqual(self.renewals(daily.run_all(self.near(-19)))["created"], 0)
        self.assert_consistent()

    def test_renewal_is_decided_for_the_holder_on_that_day(self):
        self.other_contract(self.near(20), BERTA)
        berta = next(r["id"] for r in self.rows("SELECT * FROM customers") if r["first_name"] == "Berta")
        with self.at(self.near(-60)):
            self.change(self.near(-5), customer_id=berta)
        self.renew()
        decision, = self.decisions()
        self.assertEqual((decision["customer_id"], decision["outcome"]), (berta, "renewed"))
        self.assertIn("zulässige Anzahl", decision["decision_reason"])

    def test_transfer_respects_contracts_in_the_renewed_term(self):
        self.renew()
        self.other_contract(self.near(20), BERTA)
        berta = next(r["id"] for r in self.rows("SELECT * FROM customers") if r["first_name"] == "Berta")
        with self.at(self.near(-20)), self.assertRaisesRegex(ValueError, "zulässige Anzahl"):
            self.change(self.near(-10), customer_id=berta)


class DeathTests(RenewalCase):
    def test_death_ends_the_renewed_contract_and_retraction_restores_it(self):
        self.renew()
        with self.at(self.near(-20)):
            store.report_death(self.ada, self.near(-21), "Anruf", CONTACT, "tester")
            self.assertEqual(store.policy_at(self.pid, self.near(1))["status"], "cancelled")
            self.assertEqual(daily.run_renewals(self.near(-20))["checked"], 0)
            store.retract_death(self.ada, "Verwechslung", "tester")
        self.assertEqual((store.policy_at(self.pid, self.near(1))["status"], self.policy()["effective_until"]), ("active", self.until))
        self.assertEqual(self.total(), self.premium * 2)

    def test_renewal_during_a_continuation_survives_its_retraction(self):
        with self.at(self.near(-60)):
            store.report_death(self.ada, self.near(-61), "Anruf", CONTACT, "tester", continuation={
                "policy_id": self.pid, "customer": BERTA, "family": "Couple", "children": 1, "birth_date": "1980-05-05"})
        self.renew()
        self.assertNotEqual(self.holder(self.near(1)), self.ada)
        with self.at(self.near(-20)):
            store.retract_death(self.ada, "Verwechslung", "tester")
        self.assertEqual((self.holder(self.near(1)), self.policy()["effective_until"]), (self.ada, self.until))
        self.assertEqual(self.total(self.ada), self.premium * 2)
        self.assertEqual(self.total(), self.premium * 2)
        self.assert_consistent()


class LongFirstTermTests(RenewalCase):
    begins_in, term_days = -535, 500

    def test_insurance_year_starts_again_with_the_renewal(self):
        self.renew(0, daily.run_all)
        year = str(one_year_later(self.start))
        self.assertEqual([(p["period_from"], p["period_to"]) for p in self.premiums()],
                         [(str(self.start), year), (year, self.term_end), (self.term_end, self.until)])

    def test_ordinary_insurer_cancellation_follows_the_new_year(self):
        self.renew()
        with self.at(self.near(10)):
            option = next(o for o in store.insurer_options(self.pid) if o["code"] == "insurer_ordinary")
        self.assertEqual((option["earliest"], option["allowed"]), (self.until, True))


class RuleTests(unittest.TestCase):
    def test_product_needs_events_for_its_renewal_rules(self):
        events = replace(DEMO_VERSION.business_events, codes=("customer_cancellation",))
        with self.assertRaisesRegex(ValueError, "Verlängerungsregel"):
            replace(DEMO_VERSION, business_events=events, tariff_change_rules=None, adjustment_rules=None)
        for values in (("", 1), ("v", 0), ("v", True), ("v", 2), ("v", 6), ("v", 1, 99), ("v", 1, 366), ("v", 1, True)):
            with self.assertRaises(ValueError):
                RenewalRules(*values)

    def test_insurance_years_restart_at_each_term(self):
        start, term = date(2024, 1, 1), date(2025, 6, 1)
        self.assertEqual([year_end_from(start, day, [term]) for day in (start, date(2025, 1, 2), date(2025, 6, 2))],
                         [date(2025, 1, 1), term, date(2026, 6, 1)])
        self.assertEqual(year_end_from(start, date(2025, 1, 2)), date(2026, 1, 1))

    def test_events_are_no_termination_options(self):
        codes = {e.code for e in DEMO_VERSION.business_events.events("insurer", "termination")}
        self.assertFalse(codes & {"contract_renewal"})


if __name__ == "__main__":
    unittest.main()
