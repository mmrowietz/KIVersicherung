"""Produkt- und Tariffreigabe, Verkaufsstopp und Kennzahlen, siehe docs/vertrag/produktfreigabe.md. Alle Angaben sind erfunden."""
import unittest
from contextlib import closing
from datetime import timedelta
from unittest.mock import patch

from api_client import USERS, request
from business_time import today
from holder_case import RISK, HolderCase
from backend.database import applications, governance_store, oversight_store, privacy_record_store, tariff_store, worklist_store
from backend.database import product_approval_store as store
from backend.database.paths import contracts_path
from backend.database.store import open_store
from backend.jobs import daily, rulesets
from backend.modules.governance.register import MISSING
from backend.modules.oversight.register import PRODUCT_MONITORING
from backend.modules.product_approval import dossier, journal, metrics, rules
from backend.modules.products.catalog import NEW_BUSINESS_VERSIONS
from backend.processes.policy_issuance import service as issuance

BASE = "/api/internal/product-approval"
KEY = ("phv-demo", "demo-3")
TEXTS = {"target_market": "Haushalte in Deutschland", "excluded": "Personen unter 18 Jahren", "basis": "Keine, der Tarif ist erfunden.",
         "risks": "Leistungsgrenze", "tests": "Alle Regeln geprüft"}
DATA = {"product": KEY[0], "version": KEY[1], "channels": ["public", "internal"], **TEXTS}
# Ändert sich ein Wert, endet die Freigabe dieser Version in jedem Bestand. Neue Inhalte gehören in eine neue Produktversion.
FINGERPRINTS = {"demo-2": "0e52c5fef542cce8fff3175454d5095849c8ec6f515be11c88dff6e06c2e04fa", "demo-3": "5d28de38b720d1fcb7581c51bce398f2ab7e72e496af4af9e9f9040343b0992d",
                "demo-4": "84399648cf7d156d417cb96a21b7b4dfe407b6f139b281f85f76154bb38c28c9"}


def ratios(**changes):
    return {limit.code: changes.get(limit.code, (0, 0, 0)) for limit in rules.LIMITS}


class RuleTests(unittest.TestCase):
    def test_released_contents_stay_unchanged(self):
        self.assertEqual({version: dossier.fingerprint("phv-demo", version) for _, version in NEW_BUSINESS_VERSIONS}, FINGERPRINTS)

    def test_every_sold_version_passes_the_tariff_check(self):
        for product, version in NEW_BUSINESS_VERSIONS:
            with self.subTest(version):
                self.assertTrue(all(check["met"] for check in dossier.tariff_checks(product, version)))

    def test_review_dates(self):
        self.assertEqual([rules.review_due(day, False) for day in ("2027-01-01", "2028-02-29")], ["2028-01-01", "2029-02-28"])
        self.assertEqual(rules.review_due("2027-01-01", True), "2027-04-01")

    def test_limits_count_only_with_enough_cases(self):
        found = lambda **changes: [item["code"] for item in metrics.evaluate(ratios(**changes)) if item["deviating"]]
        self.assertEqual(found(claims_refused=(5, 10, 10)), ["claims_refused"])
        self.assertEqual(found(claims_refused=(4, 10, 10)), [])  # Genau auf der Grenze
        self.assertEqual(found(claims_refused=(9, 9, 9)), [])
        self.assertEqual(found(loss_low=(10, 100, 200), loss_high=(10, 100, 200)), ["loss_low"])

    def test_accepted_deviation_returns_only_when_it_gets_worse(self):
        entry = lambda code, value: {"code": code, "value": value, "deviating": True}
        opened = lambda code, now, then: bool(journal._open_findings([entry(code, now)], {"metrics": [entry(code, then)]}))
        self.assertEqual([opened("claims_refused", value, 0.5) for value in (0.5, 0.62, 0.63)], [False, False, True])
        self.assertEqual([opened("loss_low", value, 0.1) for value in (0.1, 0.07)], [False, True])
        self.assertTrue(journal._open_findings([entry("disputes", 0.1)], {"metrics": []}))


class ApprovalCase(HolderCase):
    begins_in = -60

    def actuary(self, name="vera"):
        return patch.object(store.governance, "holder", return_value=name)

    def prepared(self, **changes):
        item = store.save(DATA | changes, "anna")
        with self.actuary():
            return store.give_opinion(item["id"], "suitable", "Passt.", "vera")

    def decide(self, resolution, *outcomes):
        for person, outcome in zip(("max", "mia"), outcomes):
            governance_store.vote(resolution["id"], outcome, "Grund", person)

    def release(self, **changes):
        self.decide(store.submit(self.prepared(**changes)["id"], "anna"), "approved", "approved")

    def standing(self, version=KEY[1]):
        with closing(open_store()) as db:
            return next(item for item in journal.standings(db) if item["version"] == version)

    def cases(self):
        return {item["key"]: item for item in worklist_store.overview()["cases"] if item["kind"] == "product-approval"}

    def wanted(self, version=KEY[1]):
        return {"product": KEY[0], "version": version, "inputs": {**{key: RISK[key] for key in ("postal_code", "family", "children")}, "birth_date": "1990-01-01"},
                "effective_at": str(today() + timedelta(days=30))}


class SaleTests(ApprovalCase):
    def test_existing_databases_keep_selling_and_ask_for_a_review(self):
        self.assertEqual({item["state"] for item in store.overview("anna")["versions"]}, {"on_sale"})
        self.assertEqual(self.cases(), {})
        with self.at(today() + timedelta(days=60)):
            self.assertEqual({item["due_on"] for item in self.cases().values()}, {self.standing()["review_on"]})

    def test_stop_blocks_every_way_to_sell_but_not_contracts_and_offers(self):
        stored = issuance.offer(self.wanted(), "internal", "anna")
        store.stop(*KEY, "Zu viele Beschwerden", "max")
        for name, sell in (("Angebot", lambda: issuance.offer(self.wanted(), "public")), ("Beitrag", lambda: issuance.quote(self.wanted(), "public")),
                           ("Unterlagen", lambda: issuance.information(self.wanted(), "public")),
                           ("Beitrag ohne Beginn", lambda: issuance.quote({key: self.wanted()[key] for key in ("product", "version", "inputs")}, "public")),
                           ("Antrag", lambda: issuance.submit(self.wanted() | {"customer": {}}, "public"))):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "nicht angeboten"):
                sell()
        option = next(item for item in tariff_store.tariff_options(self.pid, str(today()))["options"] if item["version"] == KEY[1])
        self.assertEqual((option["outcome"], "nicht angeboten" in option["decision_reason"]), ("unavailable", True))
        issuance.offer(self.wanted("demo-4"), "public")  # Andere Versionen bleiben im Verkauf
        applications.require_open(applications.get_offer(stored["id"]))
        issuance.offer_information(stored["id"])
        sold = [version["version"] for line in request("/api/public/product-catalog").json()["lines"] for product in line["products"] for version in product["versions"]]
        self.assertEqual(sorted(sold), ["demo-2", "demo-4"])

    def test_only_new_documents_end_a_stop(self):
        waiting = store.submit(self.prepared()["id"], "anna")
        late = self.prepared()
        store.stop(*KEY, "Prüfen", "max")
        self.decide(waiting, "approved", "approved")
        self.assertEqual(self.standing()["state"], "stopped")
        with self.assertRaisesRegex(ValueError, "überholt"):
            store.submit(late["id"], "anna")
        with self.assertRaisesRegex(ValueError, "schon angehalten"):
            store.stop(*KEY, "Noch einmal", "max")
        self.release()
        self.assertEqual(self.standing()["state"], "on_sale")

    def test_release_needs_opinion_and_two_leaders(self):
        contracts_path().unlink()
        privacy_record_store.mark_new_installation()
        self.assertEqual(self.standing()["state"], "missing")
        self.assertEqual(len(self.cases()), len(NEW_BUSINESS_VERSIONS))
        item = store.save(DATA, "anna")
        with self.assertRaisesRegex(ValueError, "Stellungnahme"):
            store.submit(item["id"], "anna")
        with self.actuary(), self.assertRaisesRegex(ValueError, "bestellte Person"):
            store.give_opinion(item["id"], "suitable", "Passt.", "max")
        with self.actuary("anna"), self.assertRaisesRegex(ValueError, "nicht selbst"):
            store.give_opinion(item["id"], "suitable", "Passt.", "anna")
        with self.actuary():
            store.give_opinion(item["id"], "concerns", "Grundlage fehlt.", "vera")
        resolution = store.submit(item["id"], "anna")
        self.assertIn("Bedenken. Grundlage fehlt.", resolution["content"])
        with self.assertRaisesRegex(ValueError, "schon vorgelegt"):
            store.submit(item["id"], "anna")
        governance_store.vote(resolution["id"], "approved", None, "max")
        self.assertEqual(self.standing()["state"], "missing")
        governance_store.vote(resolution["id"], "approved", None, "mia")
        self.assertEqual((self.standing()["state"], self.standing("demo-4")["state"]), ("on_sale", "missing"))
        issuance.offer(self.wanted(), "public")

    def test_a_rejected_proposal_releases_nothing(self):
        contracts_path().unlink()
        privacy_record_store.mark_new_installation()
        self.decide(store.submit(self.prepared()["id"], "anna"), "rejected")
        self.assertEqual(self.standing()["state"], "missing")

    def test_release_covers_only_its_channels(self):
        self.release(channels=["internal"])
        issuance.offer(self.wanted(), "internal", "anna")
        with self.assertRaisesRegex(ValueError, "nicht angeboten"):
            issuance.offer(self.wanted(), "public")

    def test_changed_contents_end_the_release(self):
        self.release()
        with patch.object(dossier, "fingerprint", return_value="0" * 64):
            self.assertEqual(self.standing()["state"], "changed")
            self.assertIn("phv-demo-demo-3", self.cases())
            with self.assertRaises(ValueError):
                issuance.offer(self.wanted(), "public")

    def test_yearly_review(self):
        self.release()
        for days, due in ((330, False), (340, True)):
            with self.subTest(days), self.at(today() + timedelta(days=days)):
                self.assertEqual("jährliche" in self.cases().get("phv-demo-demo-3", {"reason": ""})["reason"], due)

    def test_invalid_documents_are_refused(self):
        for changes in ({"channels": []}, {"channels": ["makler"]}, {"channels": "public"}, {"version": "demo-1"}, {"risks": " "}, {"risks": MISSING}, {"risks": "x" * 801}, {"mehr": 1}):
            with self.subTest(changes), self.assertRaises(ValueError):
                store.save(DATA | changes, "anna")

    def test_longest_texts_fit_into_the_resolution(self):
        item = store.save(DATA | {key: "x" * rules.MAX_TEXT for key in TEXTS}, "anna")
        with self.actuary():
            store.give_opinion(item["id"], "suitable", "x" * rules.MAX_TEXT, "vera")
        store.submit(item["id"], "anna")

    def test_records_are_final(self):
        self.release()
        store.stop(*KEY, "Prüfen", "max")
        with closing(open_store()) as db:
            for table in ("product_dossiers", "product_opinions", "product_stops", "product_adoptions"):
                for statement in (f"UPDATE {table} SET recorded_at = 'x'", f"DELETE FROM {table}"):
                    with self.subTest(statement), self.assertRaisesRegex(Exception, "final"):
                        db.execute(statement)


class MetricTests(ApprovalCase):
    def test_monthly_measurement_counts_contracts_and_runs_once(self):
        self.assertEqual(daily.run_product_monitoring()["created"], 1)
        self.assertEqual(daily.run_product_monitoring()["created"], 0)
        [measured] = store.overview("anna")["metrics"]
        self.assertEqual((measured["product_id"], measured["deviating"], measured["period_end"]), ("phv-demo", 0, f"{str(today())[:7]}-01"))
        base = {entry["code"]: entry["base"] for entry in measured["content"]}
        self.assertEqual((base["cancelled"], base["withdrawn"]), (1, 1))

    def test_pause_stops_the_measurement(self):
        oversight_store.switch(PRODUCT_MONITORING, "paused", "Test", "max", True, rulesets.current())
        daily.run_product_monitoring()
        self.assertEqual(store.overview("anna")["metrics"], [])

    def test_deviation_asks_for_a_review_until_it_is_accepted(self):
        with patch.object(metrics, "_ratios", return_value=ratios(claims_refused=(5, 10, 10))):
            daily.run_product_monitoring()
        self.assertEqual(len(self.cases()), len(NEW_BUSINESS_VERSIONS))
        self.assertEqual(self.standing()["state"], "on_sale")  # Die Abweichung allein hält den Verkauf nicht an
        self.release()
        self.assertNotIn("phv-demo-demo-3", self.cases())
        self.assertIn("phv-demo-demo-4", self.cases())


class InterfaceTests(ApprovalCase):
    def test_roles(self):
        path, body = f"{BASE}/stops", {"product": KEY[0], "version": KEY[1], "reason": "Prüfen"}
        self.assertEqual(request(BASE, None, USERS["customer"]).status, 403)
        self.assertEqual(request(path, body, USERS["internal"]).status, 403)
        self.assertEqual(request(path, body, {"username": "max", "roles": ["internal", "management"], "customer_id": None}).status, 200)
        self.assertEqual(request(f"{BASE}/dossiers/99/submit", {}, USERS["internal"]).status, 404)

    def test_own_flows_cannot_be_bypassed(self):
        for kind in ("product", "privacy"):
            with self.subTest(kind):
                answer = request("/api/internal/governance/resolutions", {"kind": kind, "title": "Freigabe", "content": "Kurz"}, USERS["internal"])
                self.assertEqual(answer.status, 400)


if __name__ == "__main__":
    unittest.main()
