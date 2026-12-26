"""As-if-Auswertung an erzeugten Schäden und Preis je Leistung an künstlichen Tarifen."""
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch

from api_client import USERS, request
from backend.database import analysis_store as store
from backend.database.paths import analysis_path, contracts_path
from backend.modules.analytics import as_if, benefit_prices, claim_samples, linear, tariff_samples
from backend.modules.products.demo_tariff import DETAILED_DEMO_VERSION as PRODUCT

WEAR = {"title": "Verschleiß an geliehenen Sachen", "requires": {"damage_type": ["property"], "object": ["borrowed"], "wear": ["yes"]}, "lifts": [], "limit": "1000", "deductible": "100"}
KNOWN = {"damage_type": "property", "object": "borrowed", "activity": "private", "causer": "insured", "claimant": "third_party", "intent": "no", "vehicle": "no", "wear": "yes",
         "place": "germany", "enforceable_title": "no"}
BENEFITS = list(tariff_samples.BENEFITS)
PLACE = tariff_samples.PROFILES.index(tariff_samples.REFERENCE)


def case(amount="500.00", drop=(), **changes):
    return {"facts": {key: value for key, value in {**KNOWN, **changes}.items() if key not in drop}, "amount": amount}


def simulated(*cases, years=100, **changes):
    return as_if.simulate(as_if.idea({**WEAR, **changes}, PRODUCT), PRODUCT, cases, years)


class AsIfTests(unittest.TestCase):
    def counts(self, result):
        return {key: group["cases"] for key, group in result["groups"].items()}

    def test_limit_and_deductible_apply_to_new_cases(self):
        result = simulated(case("500.00"), case("50.00"), case("9000.00"))
        self.assertEqual(self.counts(result), {"new": 3, "already": 0, "open": 0, "unaffected": 0})
        self.assertEqual((result["extra"]["total"], result["extra"]["per_year"]), ("1400.00", "14.00"))

    def test_cases_covered_today_only_count_the_difference(self):
        wide = {"requires": {"object": ["borrowed"]}, "limit": None, "deductible": None}
        result = simulated(case("60000.00", wear="no"), case("500.00", wear="no"), **wide)
        self.assertEqual(self.counts(result)["already"], 2)
        self.assertEqual(result["extra"]["total"], "10150.00")  # Über der Grenze von 50.000 und zweimal weniger Selbstbehalt
        self.assertEqual(simulated(case("500.00", wear="no"), requires={"object": ["borrowed"]}, limit="100", deductible=None)["extra"]["total"], "0.00")

    def test_missing_facts_are_open_and_never_unaffected(self):
        result = simulated(case(drop=("wear",)), case(drop=("intent",)), case(drop=("wear",), object="own"))
        self.assertEqual(self.counts(result), {"new": 0, "already": 0, "open": 2, "unaffected": 1})
        self.assertEqual(result["missing"], {"Abnutzung oder Verschleiß": 1, "Vorsatz": 1})
        self.assertEqual((result["extra"]["total"], result["with_open"]["total"]), ("0.00", "800.00"))

    def test_open_coverage_of_today_leaves_the_extra_costs_open(self):
        broad = {"requires": {"object": ["borrowed"]}, "limit": None, "deductible": None}
        self.assertEqual(self.counts(simulated(case(drop=("wear",)), **broad))["open"], 1)

    def test_general_exclusions_apply_unless_the_idea_lifts_them(self):
        drive = {"requires": {"object": ["third_party"]}, "limit": None, "deductible": None}
        car = case(object="third_party", vehicle="yes", wear="no")
        self.assertEqual(self.counts(simulated(car, **drive))["unaffected"], 1)
        self.assertEqual(self.counts(simulated(car, **drive, lifts=["vehicle"]))["new"], 1)

    def test_result_names_the_limits_of_the_statement(self):
        self.assertIn("Nicht gemeldete Schäden fehlen.", " ".join(simulated(case())["limits"]))

    def test_costs_per_coverage_separate_unclear_and_uncovered_claims(self):
        found = as_if.coverage_costs(PRODUCT, [case(wear="no"), case(drop=("wear",)), case()], 10)
        borrowed = next(item for item in found["coverages"] if item["id"] == "borrowed-items")
        self.assertEqual((borrowed["cases"], borrowed["total"], found["unclear"], found["uncovered"]), (1, "350.00", 1, 1))
        self.assertTrue(borrowed["few"])

    def test_ideas_are_checked(self):
        for changes in ({"title": ""}, {"requires": {}}, {"requires": {"farbe": ["rot"]}}, {"requires": {"wear": ["vielleicht"]}}, {"requires": {"wear": "yes"}},
                        {"requires": {"wear": ["yes", "no"]}}, {"lifts": ["unbekannt"]}, {"limit": "-1"}, {"limit": "NaN"}, {"limit": 5}, {"deductible": "1.234"}, {"extra": 1}):
            with self.subTest(changes), self.assertRaises(ValueError):
                as_if.idea({**WEAR, **changes}, PRODUCT)

    def test_same_seed_gives_the_same_claims(self):
        one = claim_samples.generate(2000, 2, 5)
        self.assertEqual(one, claim_samples.generate(2000, 2, 5))
        self.assertNotEqual(one, claim_samples.generate(2000, 2, 6))
        self.assertTrue(any(len(item["facts"]) < len(KNOWN) for item in one))
        self.assertTrue(all(D(item["amount"]) > 0 for item in one))
        for wrong in ({"contracts": 50_000, "years": 10, "seed": 1}, {"contracts": True, "years": 1, "seed": 1}, {"contracts": 200, "years": 1}):
            with self.assertRaises(ValueError):
                claim_samples.settings(wrong)


class PriceTests(unittest.TestCase):
    def estimate(self, tariffs, benefits=BENEFITS):
        found = benefit_prices.estimate(tariffs, [tariff["premiums"][PLACE] for tariff in tariffs], benefits)
        return {tuple(item["benefits"]): item for item in found["prices"]}

    def test_given_prices_lie_within_the_band(self):
        """Die Bandbreiten gelten gemeinsam zu 95 %. Von 40 festen Datensätzen dürfen deshalb einzelne daneben liegen."""
        missed = 0
        for seed in range(1, 41):
            found = self.estimate(tariff_samples.generate(12, seed))
            self.assertEqual(found["key-loss", "work-key-loss"]["state"], "package")
            self.assertEqual({found[key,]["state"] for key in ("property-damage", "personal-injury")}, {"constant"})
            missed += any(not D(item["low"]) <= D(str(sum(tariff_samples.BENEFITS[key][1] for key in keys))) <= D(item["high"]) for keys, item in found.items() if "price" in item)
        self.assertLessEqual(missed, 5)

    def test_costs_of_the_provider_do_not_change_the_estimate(self):
        tariffs = tariff_samples.generate(8, 3)
        dearer = [{**t, "premiums": [p + 100 * (t["provider"] == "Anbieter 1") for p in t["premiums"]]} for t in tariffs]
        self.assertEqual(self.estimate(tariffs), self.estimate(dearer))

    def test_dependent_benefits_are_not_separated(self):
        """c kommt nur vor, wenn entweder a oder b fehlt. Die drei Preise sind nicht einzeln bestimmbar, d schon."""
        def tariff(provider, *benefits):
            return {"provider": provider, "benefits": list(benefits), "premiums": [20.0 + 5 * ("d" in benefits)]}
        sets = [(("a",), ("b",)), (("a", "d"), ("b", "d")), (("c",), ("b",), ("c", "d")), (("a", "d"), ("c",))]
        found = benefit_prices.estimate([tariff(str(i), *b) for i in range(8) for b in sets[i % 4]], [t["premiums"][0] for t in (tariff(str(i), *b) for i in range(8) for b in sets[i % 4])], list("abcd"))
        states = {item["benefits"][0]: item for item in found["prices"]}
        self.assertEqual({key: item["state"] for key, item in states.items()}, {"a": "inseparable", "b": "inseparable", "c": "inseparable", "d": "estimated"})
        self.assertEqual(states["d"]["price"], "5.00")
        self.assertNotIn("price", states["a"])

    def test_too_few_tariffs_are_refused(self):
        with self.assertRaises(ValueError):
            self.estimate(tariff_samples.generate(4, 1)[:7])

    def test_replica_is_measured_on_unseen_profiles(self):
        found = benefit_prices.replicate(tariff_samples.PROFILES, tariff_samples.generate(4, 1)[0]["premiums"])
        self.assertEqual(found["seen"] + found["unseen"], len(tariff_samples.PROFILES))
        self.assertTrue(0 < found["mean"] <= found["largest"] < 0.05)

    def test_quantile_matches_the_tables(self):
        for share, freedom, value in ((0.975, 10, 2.228), (0.975, 30, 2.042), (0.995, 10, 3.169)):
            self.assertAlmostEqual(linear.t_quantile(share, freedom), value, delta=0.01)


class StoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        environment = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        environment.start()
        self.addCleanup(environment.stop)

    def post(self, path, body, user="internal"):
        answer = request("/api/internal/product-development" + path, body, USERS[user])
        return answer.status, answer.json()

    def test_whole_way_over_the_interface(self):
        self.assertEqual(self.post("/claims", {"contracts": 500, "years": 2, "seed": 3}), (200, {"id": 1}))
        self.assertEqual(self.post("/claims", {"contracts": 500, "years": 2, "seed": 3})[0], 400)
        self.assertEqual(self.post("/ideas", WEAR), (200, {"id": 1}))
        self.assertEqual(self.post("/ideas/1/simulations", {"sample_id": 1})[0], 200)
        self.assertEqual(self.post("/tariffs", {"providers": 10, "seed": 2}), (200, {"id": 1}))
        self.assertEqual(self.post("/tariffs/1/estimates", {})[0], 200)
        shown = request("/api/internal/product-development", user=USERS["internal"]).json()
        simulation, estimate = shown["simulations"][0], shown["estimates"][0]
        self.assertEqual((simulation["ruleset"], simulation["assignment_ruleset"], simulation["product_version"], simulation["sample_id"]), ("as-if-v1", "schadenzuordnung-v1", PRODUCT.version, 1))
        self.assertEqual(sum(group["cases"] for group in simulation["result"]["groups"].values()), shown["claims"][0]["cases"])
        self.assertEqual(simulation["result"]["contract_years"], 1000)
        self.assertEqual(len(estimate["result"]["replicas"]["tariffs"]), 40)
        self.assertFalse(contracts_path().exists())  # Der Bestand wird nicht einmal geöffnet.

    def test_unknown_entries_and_other_roles(self):
        self.assertEqual(self.post("/ideas/9/simulations", {"sample_id": 1})[0], 404)
        self.assertEqual(self.post("/tariffs/9/estimates", {})[0], 404)
        self.post("/ideas", WEAR)
        for wrong in (9, "1", True, None):
            self.assertEqual(self.post("/ideas/1/simulations", {"sample_id": wrong})[0], 400)
        for user in ("customer", "technical"):
            self.assertIn(self.post("/claims", {"contracts": 500, "years": 2, "seed": 3}, user)[0], (401, 403))

    def test_entries_are_final(self):
        store.add_claims({"contracts": 100, "years": 1, "seed": 1}, "anna")
        with closing(sqlite3.connect(analysis_path())) as db:
            for sql in ("UPDATE claim_samples SET cases = 0", "DELETE FROM claim_samples"):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)

    def test_the_store_never_loads_the_contract_database(self):
        """Eine getrennte Python-Sitzung zeigt, welche Module die Produktentwicklung wirklich braucht."""
        code = "import sys, backend.database.analysis_store; print([m for m in sys.modules if m in ('backend.database.store', 'backend.database.applications') or m.startswith('backend.database.claim')])"
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, check=True).stdout.strip(), "[]")


if __name__ == "__main__":
    unittest.main()
