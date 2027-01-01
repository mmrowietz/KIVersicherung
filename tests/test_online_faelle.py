"""Todesfall online melden und Vertrag im Portal übertragen, siehe docs/kunden/todesfall.md und versicherungsnehmerwechsel.md."""
import json
import unittest
from contextlib import closing
from datetime import timedelta
from unittest.mock import patch

from api_client import USERS, Handler, request
from business_time import today
from file_samples import pdf
from holder_case import BERTA, HolderCase
from backend.api import routes
from backend.database import applications as store
from backend.database import attachment_store, transfer_store
from backend.database.store import open_store
from backend.modules.customers import death_intake, identity, repository
from backend.modules.customers.privacy import inventory
from backend.modules.policies import transfers

TODAY = today()
CONTACT = {"first_name": "Carla", "last_name": "Kontakt", "street": "Briefweg", "house_number": "9",
           "postal_code": "50667", "city": "Briefstadt"}
NEW = {**BERTA, "birth_date": "1980-05-05"}


class Case(HolderCase):
    begins_in = -100

    def setUp(self):
        super().setUp()
        with closing(open_store()) as db, db:
            identity.adopt_birth_date(db, self.ada, "1990-01-01")

    def letters(self, kind, customer=None):
        return self.rows("SELECT * FROM customer_letters WHERE kind = ? AND customer_id = ?", kind, customer or self.ada)

    def later(self, days):
        return str(TODAY + timedelta(days=days))


class DeathReportTests(Case):
    def send(self, **changes):
        values = {"contract_number": self.pid, "last_name": "Beispiel", "birth_date": "1990-01-01", "date_of_death": self.later(-3),
                  "relation": "Tochter", "contact": CONTACT, **changes}
        return store.report_death_online(values)

    def open(self):
        return store.online_death_reports()["open"]

    def paused(self):
        return self.account(self.ada)["dunning"]["hold"]

    def test_passende_und_unpassende_angaben_erhalten_dieselbe_antwort(self):
        matched, unknown = self.send(), self.send(last_name="Anders")
        self.assertEqual(matched["message"], unknown["message"])
        self.assertEqual(set(matched), set(unknown))
        self.assertEqual({item["customer"] and item["customer"]["customer_id"] for item in self.open()}, {self.ada, None})

    def test_passende_meldung_haelt_mahnungen_an_ohne_den_vertrag_zu_aendern(self):
        premium = store.policy_at(self.pid, str(TODAY))["quote"]["premium"]
        self.send()
        self.assertEqual(self.paused()["kind"], "death_report")
        self.assertEqual(store.policy_at(self.pid, str(TODAY))["status"], "active")
        self.assertEqual(store.policy_at(self.pid, str(TODAY))["quote"]["premium"], premium)
        self.assertFalse(store.portal_locked(self.ada))
        self.assertEqual(len(self.letters("death_report")), 1)

    def test_unpassende_meldung_haelt_nichts_an(self):
        for changes in ({"last_name": "Anders"}, {"birth_date": "1991-01-01"}, {"contract_number": "unbekannt"}):
            self.send(**changes)
        self.assertIsNone(self.paused())
        self.assertEqual(self.letters("death_report"), [])
        self.assertEqual(len(self.open()), 3)

    def test_zurueckgewiesene_meldung_hinterlaesst_keine_folgen(self):
        before = self.account(self.ada)["dunning"]
        reference = self.send()["reference"]
        store.dismiss_death_report(reference, "Verwechslung", "tester")
        self.assertEqual(self.account(self.ada)["dunning"], before)
        self.assertEqual(store.online_death_reports()["done"][0]["result"]["outcome"], "dismissed")
        self.assertEqual(len(self.letters("death_report")), 2)
        with self.assertRaises(store.UnknownReport):
            store.dismiss_death_report(reference, "Noch einmal", "tester")

    def test_erfasster_todesfall_erledigt_die_meldung(self):
        self.send()
        store.report_death(self.ada, self.later(-3), "Urkunde geprüft", CONTACT, "tester")
        self.assertEqual(self.open(), [])
        self.assertEqual(store.online_death_reports()["done"][0]["result"]["outcome"], "confirmed")

    def test_urkunde_wird_einmal_gespeichert_und_bleibt_beim_aufraeumen(self):
        reference, data = self.send()["reference"], pdf()
        answer = store.attach_death_certificate(reference, "urkunde.pdf", data)
        self.assertEqual(store.attach_death_certificate(reference, "zweite.pdf", data + b" "), answer)
        self.assertEqual(store.attach_death_certificate("unbekannt", "urkunde.pdf", data), answer)
        with patch.object(attachment_store, "ORPHAN_SECONDS", -60):
            attachment_store.recheck()
        item, content = store.death_certificate(reference)
        self.assertEqual((item["file_name"], content), ("urkunde.pdf", data))

    def test_beanstandete_datei_wird_nicht_gespeichert(self):
        reference = self.send()["reference"]
        with self.assertRaises(ValueError):
            store.attach_death_certificate(reference, "leer.txt", b"kein Dokument")
        with self.assertRaises(store.UnknownReport):
            store.death_certificate(reference)

    def test_je_tag_nur_eine_feste_zahl_an_meldungen(self):
        with patch.object(death_intake, "RULES", death_intake.IntakeRules("test", daily_limit=1)), \
                patch("backend.database.online_death_store.RULES", death_intake.IntakeRules("test", daily_limit=1)):
            self.send()
            with self.assertRaisesRegex(ValueError, "keine weiteren Meldungen"):
                self.send()

    def test_oeffentlich_melden_intern_pruefen(self):
        body = {"contract_number": self.pid, "last_name": "Beispiel", "birth_date": "1990-01-01", "date_of_death": self.later(-3),
                "relation": "Tochter", "contact": CONTACT}
        answer = request("/api/public/death-reports", body)
        self.assertEqual(answer.status, 200, answer.json())
        reference, data = answer.json()["reference"], pdf()
        upload = Handler(f"/api/public/death-reports/{reference}/certificate", None, {
            "Content-Type": "application/octet-stream", "Content-Length": str(len(data)), "X-File-Name": "urkunde.pdf"})
        upload.rfile.write(data)
        upload.rfile.seek(0)
        routes.handle_api_post(upload)
        self.assertEqual(upload.status, 200, upload.json())
        self.assertEqual(request("/api/internal/death-reports", user=USERS["customer"]).status, 403)
        listed = request("/api/internal/death-reports", user=USERS["internal"]).json()["open"][0]
        self.assertEqual((listed["id"], listed["file"]["file_name"], listed["protected"]), (reference, "urkunde.pdf", True))
        file = request(f"/api/internal/death-reports/{reference}/certificate", user=USERS["internal"])
        self.assertEqual((file.status, file.wfile.getvalue()), (200, data))
        done = request(f"/api/internal/death-reports/{reference}/dismiss", {"reason": "Irrtum"}, user=USERS["internal"])
        self.assertEqual((done.status, done.json()["open"]), (200, []))


class TransferCase(Case):
    def invite(self):
        return store.invite_transfer(self.pid, self.ada, "ada")

    def payload(self, **changes):
        return {"person": dict(NEW), "family": "Couple", "children": 1, **changes}

    def agree(self, invitation, payload=None, **kwargs):
        payload = payload or self.payload()
        shown = store.preview_transfer(self.pid, invitation["code"], payload, **kwargs)
        return store.consent_transfer(self.pid, invitation["code"], {**payload, "information": shown["information"]["reference"], "accepted": True},
                                      **kwargs), shown

    def case(self, reference):
        return next(item for item in store.transfer_cases()["cases"] if item["reference"] == reference)

    def run_on(self, days):
        with self.at(self.later(days)):
            return transfer_store.run(self.later(days))

    def holder_then(self, days):
        """Liest mit dem Kenntnisstand nach der Ausführung."""
        with self.at(self.later(days)):
            return self.holder(self.later(days))


class TransferTests(TransferCase):
    def test_uebertragung_erst_nach_der_widerrufsfrist(self):
        invitation = self.invite()
        answer, shown = self.agree(invitation)
        self.assertEqual(answer["status"], "consented")
        self.assertEqual(shown["takes_effect"], self.later(15))
        self.assertIn(shown["premium"], shown["information"]["content"])
        self.assertEqual(self.holder(self.later(20)), self.ada)
        self.assertEqual(self.run_on(14), (0, 0, 0))
        self.assertEqual(self.run_on(15), (1, 1, 0))
        self.assertNotEqual(self.holder_then(20), self.ada)
        with self.at(self.later(20)):
            self.assertEqual(self.holder(self.later(14)), self.ada)
            self.assertEqual(store.policy_at(self.pid, self.later(20))["quote"]["premium"], shown["premium"])
        self.assertEqual(self.case(invitation["reference"])["state"], "executed")
        self.assertEqual(self.run_on(16), (0, 0, 0))
        self.assert_consistent()

    def test_probelauf_aendert_nichts(self):
        invitation = self.invite()
        tables = ("customers", "policy_versions", "policy_changes", "invoices", "documents", "change_reviews")
        count = lambda: [self.rows(f"SELECT COUNT(*) AS n FROM {table}")[0]["n"] for table in tables]
        before = count()
        store.preview_transfer(self.pid, invitation["code"], self.payload())
        self.assertEqual(count(), before)

    def test_ohne_zustimmung_beider_kein_wechsel(self):
        invitation = self.invite()
        self.assertEqual(self.run_on(15), (1, 1, 0))  # Nur abgelaufen
        self.assertEqual(self.case(invitation["reference"])["state"], "expired")
        self.assertEqual(self.holder(self.later(60)), self.ada)
        with self.assertRaisesRegex(ValueError, "passen nicht"):
            store.look_transfer(self.pid, invitation["code"])

    def test_beide_seiten_koennen_zurueckziehen(self):
        first = self.invite()
        self.agree(first)
        store.revoke_transfer(self.pid, first["code"])
        second = self.invite()
        self.agree(second)
        store.withdraw_transfer(self.pid, self.ada, "ada")
        self.assertEqual(self.run_on(15), (0, 0, 0))
        self.assertEqual(self.holder(self.later(60)), self.ada)
        self.assertEqual([self.case(item["reference"])["state"] for item in (first, second)], ["withdrawn", "withdrawn"])

    def test_falscher_code_sperrt_nach_fuenf_versuchen(self):
        invitation = self.invite()
        wrong = "X" * len(invitation["code"])
        for _ in range(transfers.RULES.attempts):
            with self.assertRaises(ValueError):
                store.look_transfer(self.pid, wrong)
        with self.assertRaises(ValueError):
            store.look_transfer(self.pid, invitation["code"])

    def test_oeffentliche_sicht_nennt_den_bisherigen_kunden_nicht(self):
        invitation = self.invite()
        shown = store.look_transfer(self.pid, invitation["code"])
        self.assertNotIn(self.ada, str(shown))
        self.assertNotIn("Ada", str(shown))

    def test_bestehender_kunde_ohne_anmeldung_geht_an_eine_person(self):
        with closing(open_store()) as db, db:
            other = repository.create_customer(db, {**NEW, "birth_date": "1980-05-05"}, str(TODAY))
        invitation = self.invite()
        answer, _ = self.agree(invitation)
        self.assertEqual(answer["status"], "referred")
        case = self.case(invitation["reference"])
        self.assertEqual([item["id"] for item in case["candidates"]], [other])
        store.resolve_transfer(invitation["reference"], "accept", "Ausweis geprüft", "staff", customer_id=other)
        self.assertEqual(self.run_on(15), (1, 1, 0))
        self.assertEqual(self.holder_then(20), other)

    def test_ablehnung_nennt_grund_und_eine_person_kann_sie_aufheben(self):
        invitation = self.invite()
        old = self.payload(person={**NEW, "birth_date": str(TODAY.replace(year=TODAY.year - 92, day=1))})
        answer = store.preview_transfer(self.pid, invitation["code"], old)
        self.assertEqual(answer["status"], "rejected")
        self.assertIn("Person", answer["message"])
        self.assertEqual(self.case(invitation["reference"])["state"], "rejected")
        self.assertEqual(self.holder(self.later(60)), self.ada)
        store.review_transfer(self.pid, invitation["code"])
        self.assertEqual(self.case(invitation["reference"])["state"], "referred")
        store.resolve_transfer(invitation["reference"], "accept", "Ausnahme geprüft", "staff", create_new=True)
        self.assertEqual(self.case(invitation["reference"])["state"], "consented")

    def test_ungeklaerte_sterbemeldung_haelt_die_ausfuehrung_zurueck(self):
        invitation = self.invite()
        self.agree(invitation)
        reference = store.report_death_online({"contract_number": self.pid, "last_name": "Beispiel", "birth_date": "1990-01-01",
                                               "date_of_death": self.later(-1), "relation": "Tochter", "contact": CONTACT})["reference"]
        self.assertEqual(self.run_on(15), (1, 0, 0))
        self.assertEqual(self.holder(self.later(20)), self.ada)
        store.dismiss_death_report(reference, "Irrtum", "tester")
        self.assertEqual(self.run_on(16), (1, 1, 0))

    def test_je_vertrag_nur_eine_laufende_uebertragung(self):
        self.invite()
        with self.assertRaisesRegex(ValueError, "läuft bereits"):
            self.invite()
        with self.assertRaises(store.UnknownTransfer):
            store.invite_transfer(self.pid, "fremd", "fremd")


class PrivacyTests(TransferCase):
    """Auskunft und Löschung erfassen Meldungen und Übertragungen, ohne Angaben Dritter preiszugeben."""

    def test_auskunft_und_loeschung(self):
        invitation = self.invite()
        self.agree(invitation)
        reference = store.report_death_online({"contract_number": self.pid, "last_name": "Beispiel", "birth_date": "1990-01-01",
                                               "date_of_death": self.later(-1), "relation": "Tochter", "contact": CONTACT})["reference"]
        store.attach_death_certificate(reference, "urkunde.pdf", pdf())
        shown = json.dumps(store.disclose(self.ada, "Anfrage", "tester"), ensure_ascii=False)
        self.assertIn("Online-Meldungen eines Todesfalls", shown)
        for foreign in ("Briefweg", "Tochter", "Berta", "urkunde.pdf"):
            self.assertNotIn(foreign, shown)
        with closing(open_store()) as db, db:
            inventory.erase(db, inventory.subject(db, [self.ada], self.pid), ("customer",))
        attachment_store.discard_erased()
        left = self.rows("SELECT contact_street, relation FROM online_death_reports")
        self.assertEqual(left, [{"contact_street": inventory.ERASED, "relation": inventory.ERASED}])
        self.assertEqual({row["file_name"] for row in self.rows("SELECT file_name FROM online_death_report_files")}, {inventory.ERASED})
        with self.assertRaises(Exception):
            store.death_certificate(reference)


if __name__ == "__main__":
    unittest.main()
