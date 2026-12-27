"""Experimente: Schutzliste, Freigabe, Zuteilung, Ereignisse, Abschaltung, Widerspruch, Löschung und Auswertung."""
import random
import sqlite3
import unittest
from collections import Counter
from contextlib import closing
from datetime import date, timedelta
from unittest.mock import patch

from api_client import USERS, request
from holder_case import HolderCase
from backend.database import applications as store
from backend.database import clock, experiment_store
from backend.database.paths import experiments_path
from backend.jobs import daily, erasure
from backend.modules.experiments import assignment, elements, register, statistics

MAIL, BUTTON = "portal.mailbox.new_form", "portal.dispute.file_button"
WANTED = {"title": "Reihenfolge im Postfach", "hypothesis": "Oben wird das Formular öfter benutzt.", "element": MAIL, "primary_metric": "interaction",
          "secondary_metrics": ["customer_message"], "usual_share": 10, "relevant_share": 60, "days": 30, "stop_rule": "Abschalten bei Beschwerden."}
LEGAL = {"reason": "Geprüft.", "assessment": "Testdaten, keine echte Prüfung."}


class ExperimentCase(HolderCase):
    def add(self, **changes):
        if experiment_store.overview()["catalogue"]["released"] is None:
            experiment_store.release_elements("berta")
        return experiment_store.add({**WANTED, **changes}, "anna")

    def run_experiment(self, **changes):
        number = self.add(**changes)
        experiment_store.approve(number, {"reason": "Sinnvoll."}, "anna", False)
        experiment_store.approve(number, LEGAL, "berta", True)
        experiment_store.start(number, "Los.", "anna")
        return number

    def state(self, number):
        return next(item for item in experiment_store.overview()["experiments"] if item["id"] == number)

    def see(self, customer, *kinds, element=MAIL, visit="a" * 32, variant=None):
        variant = variant or experiment_store.variants_for(customer).get(element, "standard")
        return experiment_store.observe(customer, {"visit": visit, "events": [{"element": element, "variant": variant, "kind": kind} for kind in kinds]})

    def count(self, table):
        with closing(sqlite3.connect(experiments_path())) as db:
            return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


class RegisterTests(ExperimentCase):
    def test_nothing_is_allowed_before_the_release(self):
        with self.assertRaisesRegex(ValueError, "nicht freigegeben"):
            experiment_store.add(WANTED, "anna")
        self.add()
        current = elements.catalogue()
        with patch.object(elements, "catalogue", lambda: {**current, "checksum": "neu"}):  # Geänderte Schutzliste
            with self.assertRaisesRegex(ValueError, "nicht freigegeben"):
                experiment_store.add(WANTED, "anna")

    def test_fixed_elements_and_harder_ways_are_refused(self):
        for element in ("public.application.premium", "portal.policy.document", "portal.mailbox.close", "gibt.es.nicht", None, []):
            with self.subTest(element), self.assertRaises(ValueError):
                self.add(element=element)
        self.add(element=BUTTON)
        harder = {**elements.VARIANTS, BUTTON: (*elements.VARIANTS[BUTTON], elements.Variant("hidden", "Ohne Link", keeps_standard=False))}
        with patch.object(elements, "VARIANTS", harder), self.assertRaisesRegex(ValueError, "heutigen Weg"):
            self.add(element=BUTTON)

    def test_inputs_are_checked(self):
        for changes in ({"title": ""}, {"usual_share": 0}, {"usual_share": True}, {"relevant_share": 10}, {"days": 6}, {"days": 366}, {"days": 30.0}, {"primary_metric": "x"}, {"primary_metric": []},
                        {"secondary_metrics": ["interaction"]}, {"secondary_metrics": ["customer_message"] * 2}, {"secondary_metrics": "x"}, {"secondary_metrics": [[]]}, {"mehr": 1}):
            with self.subTest(changes), self.assertRaises(ValueError):
                self.add(**changes)

    def test_two_people_one_of_them_legal(self):
        number = self.add()
        with self.assertRaises(ValueError):
            experiment_store.start(number, "Los.", "anna")
        with self.assertRaises(ValueError):
            experiment_store.approve(number, {"reason": "ok"}, "berta", True)  # ohne Abwägung
        experiment_store.approve(number, {"reason": "ok"}, "anna", False)
        for actor, legal, body in (("anna", True, LEGAL), ("carl", False, {"reason": "ok"})):
            with self.subTest(actor), self.assertRaises(ValueError):
                experiment_store.approve(number, body, actor, legal)
        with experiment_store.writing() as db, self.assertRaises(sqlite3.IntegrityError):
            db.execute("INSERT INTO experiment_log (experiment_id, kind, reason, until, recorded_by, recorded_at) VALUES (?, 'start', 'x', 'x', 'x', 'x')", (number,))
        experiment_store.approve(number, LEGAL, "berta", True)
        self.assertEqual(self.state(number)["state"], "approved")
        experiment_store.start(number, "Los.", "anna")
        with self.assertRaisesRegex(ValueError, "läuft bereits"):
            self.run_experiment()

    def test_register_is_never_changed(self):
        self.run_experiment()
        with experiment_store.writing() as db:
            for statement in ("UPDATE experiments SET min_group = 1", "DELETE FROM experiment_log", "DELETE FROM element_releases"):
                with self.subTest(statement), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(statement)


class AssignmentTests(ExperimentCase):
    def test_groups_are_even_and_stable(self):
        names = [f"pseudonym-{number}" for number in range(20000)]
        first = [assignment.variant_of(1, name, ["standard", "first"]) for name in names]
        self.assertEqual(first, [assignment.variant_of(1, name, ["standard", "first"]) for name in names])
        self.assertLess(abs(Counter(first)["first"] - 10000), 300)
        both = sum(a == b for a, b in zip(first, (assignment.variant_of(2, name, ["standard", "first"]) for name in names)))
        self.assertLess(abs(both - 10000), 300)  # Ein anderes Experiment teilt unabhängig zu

    def test_same_variant_over_days_and_logged_once(self):
        self.assertEqual(experiment_store.variants_for(self.ada), {})
        self.assertFalse(experiments_path().exists())
        self.run_experiment()
        first = experiment_store.variants_for(self.ada)
        for day in (1, 10, 29):
            with self.at(self.day(day - self.begins_in)):
                self.assertEqual(experiment_store.variants_for(self.ada), first)
        self.assertEqual(self.count("experiment_assignments"), 1)
        with self.at(self.day(30 - self.begins_in)):
            self.assertEqual(experiment_store.variants_for(self.ada), {})

    def test_restricted_processing_takes_no_part(self):
        store.cancel(self.pid, self.day(40), reason="customer_request")
        with self.at(self.day(50)):  # Nur ohne laufenden Vertrag möglich
            self.run_experiment()
            self.assertEqual(self.see(self.ada, "view"), 1)
            store.place_measure(self.ada, "restriction", "Bestritten", "chefin")
            self.assertEqual((experiment_store.variants_for(self.ada), self.see(self.ada, "start")), ({}, 0))


class ObservationTests(ExperimentCase):
    def test_events_name_experiment_variant_and_time(self):
        self.run_experiment()
        self.assertEqual(self.see(self.ada, "view", "start", "view"), 2)
        self.assertEqual(self.see(self.ada, "view", visit="b" * 32), 1)
        found = experiment_store.disclose([self.ada])
        self.assertEqual([item["kind"] for item in found["observations"]], ["view", "start", "view"])
        self.assertEqual((found["assignments"][0]["rule"], found["assignments"][0]["title"]), (assignment.VERSION, WANTED["title"]))
        with experiment_store.reading() as db:
            columns = {row["name"] for row in db.execute("PRAGMA table_info(experiment_observations)")}
        self.assertEqual(columns, {"id", "assignment_id", "element", "kind", "visit", "recorded_at"})

    def test_wrong_variant_or_unknown_event_is_not_stored(self):
        self.run_experiment()
        own = experiment_store.variants_for(self.ada)[MAIL]
        self.assertEqual(self.see(self.ada, "view", variant="first" if own == "standard" else "standard"), 0)
        self.assertEqual(self.see(self.ada, "view", element=BUTTON), 0)
        event = {"element": MAIL, "variant": own, "kind": "view"}
        for body in (None, {}, {"visit": "x", "events": [event]}, {"visit": "a" * 32, "events": []}, {"visit": "a" * 32, "events": [event] * 21}, {"visit": "a" * 32, "events": [{**event, "kind": "gelesen"}]},
                     {"visit": "a" * 32, "events": [{**event, "text": "Inhalt"}]}, {"visit": "a" * 32, "events": [{**event, "element": []}]}):
            with self.subTest(body), self.assertRaises(ValueError):
                experiment_store.observe(self.ada, body)

    def test_daily_limit(self):
        self.run_experiment()
        with patch.object(experiment_store, "RULES", register.Rules("test", 7, 365, 365, events_per_day=2, batch=20)):
            self.assertEqual([self.see(self.ada, "view", visit=letter * 32) for letter in "abc"], [1, 1, 0])

    def test_switch_shows_the_standard_and_is_logged(self):
        number = self.run_experiment()
        self.see(self.ada, "view")
        experiment_store.shut_down(number, "Beschwerde", "carl")
        self.assertEqual((experiment_store.variants_for(self.ada), self.see(self.ada, "start")), ({}, 0))
        last = self.state(number)["log"][-1]
        self.assertEqual((last["kind"], last["actor"], last["reason"]), ("shutdown", "carl", "Beschwerde"))
        with self.assertRaises(ValueError):
            experiment_store.shut_down(number, "Nochmal", "carl")


class PrivacyTests(ExperimentCase):
    def test_objection_deletes_and_ends_the_recording(self):
        self.run_experiment()
        self.see(self.ada, "view")
        self.assertTrue(experiment_store.object_to(self.ada, True, "ada")["objected"])
        self.assertEqual([self.count(table) for table in ("experiment_pseudonyms", "experiment_assignments", "experiment_observations", "experiment_objections")], [0, 0, 0, 1])
        self.assertEqual((experiment_store.variants_for(self.ada), self.see(self.ada, "view")), ({}, 0))
        experiment_store.object_to(self.ada, True, "ada")
        experiment_store.object_to(self.ada, False, "ada")
        self.assertEqual(self.count("experiment_objections"), 2)
        self.assertEqual(experiment_store.variants_for(self.ada), {})  # Das laufende Experiment bleibt ohne diesen Kunden
        self.run_experiment(element=BUTTON)
        self.assertEqual(list(experiment_store.variants_for(self.ada)), [BUTTON])

    def test_erasure_removes_the_person(self):
        self.run_experiment()
        self.see(self.ada, "view")
        store.cancel(self.pid, self.day(40), reason="customer_request")
        with self.at(self.day(41)):  # Ohne ausgeglichenes Konto bleibt der Vertrag gespeichert
            open_amount = store.policy_account(self.pid, self.day(41), customer_id=self.ada)["balance"]
            if float(open_amount) > 0:
                store.record_payment(self.pid, open_amount, self.day(41), "tester", customer_id=self.ada)
        with self.at(self.day(40 + 366 * 12)):
            self.assertGreater(erasure.approve(erasure.preview("chefin")["run_id"], "chefin")["erased"], 0)
        self.assertEqual((self.count("experiment_pseudonyms"), self.count("experiment_observations")), (0, 0))

    def test_disclosure_contains_the_measurement(self):
        self.run_experiment()
        self.see(self.ada, "view")
        answer = request(f"/api/internal/customers/{self.ada}/privacy/disclosure", {"reason": "Antrag"}, {"username": "chefin", "roles": ["internal", "admin"], "customer_id": None})
        self.assertEqual(answer.status, 200, answer.json())
        self.assertEqual(len(answer.json()["disclosure"]["experiments"]["observations"]), 1)

    def test_daily_run_ends_evaluates_and_deletes_after_the_period(self):
        number = self.run_experiment()
        self.see(self.ada, "view")
        start = date.fromisoformat(clock.today())
        steps = []
        for days in (29, 30, 31, 30 + 365, 30 + 366, 30 + 367):
            day = str(start + timedelta(days=days))
            with self.at(day):
                steps.append(daily.run_experiments(day)["created"])
        self.assertEqual(steps, [0, 1, 0, 0, 1, 0])
        self.assertEqual((self.count("experiment_pseudonyms"), self.count("experiment_observations")), (0, 0))
        with self.at(str(start + timedelta(days=400))):
            self.assertEqual([entry["kind"] for entry in self.state(number)["log"]][-2:], ["end", "deletion"])
            self.assertEqual(self.state(number)["evaluation"]["finding"], "too_small")
            with self.assertRaisesRegex(ValueError, "gelöscht"):
                experiment_store.evaluate(number, "anna")


class EvaluationTests(ExperimentCase):
    def test_no_look_at_interim_results(self):
        number = self.run_experiment()
        with self.assertRaises(ValueError):
            experiment_store.evaluate(number, "anna")

    def simulate(self, shares, customers=300):
        """Erzeugte Kunden ohne Vertrag, deren Verhalten nur von der Gruppe abhängt."""
        dice, names = random.Random(7), random.Random(8)
        number = self.run_experiment(relevant_share=30, secondary_metrics=[])
        # Feste Pseudonyme: Sonst teilt jeder Lauf anders ein und findet gelegentlich einen Scheineffekt.
        with patch.object(experiment_store, "_person", lambda customer: customer), \
                patch.object(experiment_store.secrets, "token_hex", lambda size: names.randbytes(size).hex()):
            for index in range(customers):
                customer = f"erzeugt-{index}"
                used = dice.random() < shares[experiment_store.variants_for(customer)[MAIL]]
                self.see(customer, "view", *(["start"] if used else []))
        experiment_store.shut_down(number, "Genug Kunden", "anna")
        return experiment_store.evaluate(number, "anna")

    def test_built_in_effect_is_found(self):
        result = self.simulate({"standard": 0.1, "first": 0.4})
        self.assertEqual(result["finding"], "effect")
        self.assertGreater(result["comparisons"][0]["low"], 0)
        self.assertEqual(sum(group["assigned"] for group in result["groups"].values()), 300)
        self.assertEqual(sum(group["viewed"] for group in result["groups"].values()), 300)

    def test_without_effect_none_is_reported(self):
        self.assertEqual(self.simulate({"standard": 0.2, "first": 0.2})["finding"], "no_effect")

    def test_messages_count_from_the_assignment_on(self):
        store.start_conversation(self.ada, "general", "Vorher", "Text", "ada", by_customer=True)
        number = self.run_experiment()
        variant = experiment_store.variants_for(self.ada)[MAIL]
        experiment_store.shut_down(number, "Ende", "anna")
        self.assertEqual(experiment_store.evaluate(number, "anna")["groups"][variant]["hits"]["customer_message"], 0)
        number = self.run_experiment()
        variant = experiment_store.variants_for(self.ada)[MAIL]
        store.start_conversation(self.ada, "general", "Danach", "Text", "ada", by_customer=True)
        experiment_store.shut_down(number, "Ende", "anna")
        self.assertEqual(experiment_store.evaluate(number, "anna")["groups"][variant]["hits"]["customer_message"], 1)


class StatisticsTests(unittest.TestCase):
    @staticmethod
    def groups(hits, size, other_hits, other_size):
        group = lambda count, total: {"assigned": total, "viewed": total, "hits": {"m": count}}
        return {"standard": group(other_hits, other_size), "b": group(hits, size)}

    def test_known_values(self):
        self.assertAlmostEqual(statistics.exact_test(3, 4, 1, 4), 0.485714, 5)
        self.assertAlmostEqual(statistics.exact_test(1, 10, 11, 14), 0.002759, 5)
        self.assertAlmostEqual(statistics.exact_test(5, 100, 5, 100), 1.0, 6)
        gap, low, high = statistics.difference(56, 70, 48, 80, 0.05)
        self.assertEqual([round(value, 4) for value in (gap, low, high)], [0.2, 0.0524, 0.3339])  # Newcombe 1998
        self.assertTrue(195 <= statistics.needed_group(0.1, 0.2) <= 202)

    def test_false_alarms_stay_rare_and_real_effects_are_found(self):
        dice = random.Random(11)
        size = statistics.needed_group(0.1, 0.25)

        def share_of_effects(shares, runs=400):
            draw = lambda share: sum(dice.random() < share for _ in range(size))
            return sum(statistics.evaluate(self.groups(draw(shares[1]), size, draw(shares[0]), size), "standard", "m", (), size)["finding"] == "effect" for _ in range(runs)) / runs
        self.assertLess(share_of_effects((0.1, 0.1)), 0.07)
        self.assertGreater(share_of_effects((0.1, 0.25)), 0.7)

    def test_small_or_uneven_groups_give_no_answer(self):
        check = lambda *numbers: statistics.evaluate(self.groups(*numbers), "standard", "m", (), 100)["finding"]
        self.assertEqual(check(50, 90, 5, 90), "too_small")
        self.assertEqual(check(200, 400, 20, 250), "uneven")
        self.assertEqual(check(0, 0, 0, 0), "too_small")

    def test_more_comparisons_need_stronger_evidence(self):
        group = lambda count: {"assigned": 100, "viewed": 100, "hits": {"m": count, "n": count, "o": count}}
        result = statistics.evaluate({"standard": group(10), "b": group(12), "c": group(11)}, "standard", "m", ("n", "o"), 30)
        self.assertEqual({(item["metric"], item["level"]) for item in result["comparisons"]}, {("m", 0.025), ("n", 0.0125), ("o", 0.0125)})


class RouteTests(ExperimentCase):
    def test_roles_and_flow(self):
        base, staff = "/api/internal/experiments", USERS["internal"]
        legal = {"username": "berta", "roles": ["internal", "legal"], "customer_id": None}
        ada = {"username": "ada", "roles": ["customer"], "customer_id": self.ada}
        self.assertEqual(request(f"{base}/elements/release", {}, staff).status, 403)
        self.assertEqual(request(f"{base}/elements/release", {}, legal).status, 200)
        number = request(base, WANTED, staff).json()["id"]
        self.assertEqual(request(f"{base}/{number}/approvals", {"reason": "ok"}, staff).status, 200)
        self.assertEqual(request(f"{base}/{number}/approvals", LEGAL, legal).status, 200)
        self.assertEqual(request(f"{base}/99/start", {"reason": "x"}, staff).status, 404)
        self.assertEqual(request(f"{base}/{number}/start", {"reason": "Los."}, staff).json()["experiments"][0]["state"], "running")
        variants = request("/api/customer/experiments", user=ada).json()
        self.assertEqual(list(variants), ["variants"])
        body = {"visit": "a" * 32, "events": [{"element": MAIL, "variant": variants["variants"][MAIL], "kind": "view"}]}
        self.assertEqual(request("/api/customer/experience-events", body, ada).json(), {"stored": 1})
        self.assertEqual(request("/api/customer/experience-events", [], ada).status, 400)
        shown = request(base, user=staff)
        self.assertNotIn(self.ada, str(shown.json()))
        self.assertEqual(sum(group["size"] for group in shown.json()["experiments"][0]["groups"]), 1)
        self.assertEqual(request("/api/customer/experiments/objection", {"objected": "ja"}, ada).status, 400)
        self.assertTrue(request("/api/customer/experiments/objection", {"objected": True}, ada).json()["participation"]["objected"])
        self.assertEqual(request(f"{base}/{number}/shutdown", {"reason": "Ende"}, staff).status, 200)
        self.assertEqual(request(f"{base}/{number}/evaluations", {}, staff).json()["experiments"][0]["evaluation"]["finding"], "too_small")
        self.assertEqual(request(base, user=ada).status, 403)


if __name__ == "__main__":
    unittest.main()
