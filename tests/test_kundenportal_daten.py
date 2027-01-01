"""Eigene Daten im Kundenportal: zweiter Faktor, Auskunft, Löschersuchen, Einschränkung, Geburtsdatum und Dubletten.

Die Nummern in den Klassen verweisen auf die Abnahmekriterien in docs/kunden/kundenportal-daten.md.
"""
import json
import unittest
from contextlib import closing
from datetime import date, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

import portal_confirmation
from api_client import USERS, Handler, request
from business_time import today
from demo_customers import DEMO_CUSTOMER
from file_samples import pdf
from holder_case import HolderCase
from mail_code import mails
from backend.api import routes
from backend.api.channels import CONFIRMED, ROUTES, UNCONFIRMED
from backend.auth import service as auth
from backend.database import access_store, clock, confirmation_store
from backend.database import applications as store
from backend.database.paths import auth_path, data_dir
from backend.jobs import daily, erasure, rulesets
from backend.modules.customers import confirmations, self_service
from backend.modules.customers.privacy import information, inventory
from backend.modules.documents import mail
from backend.modules.oversight import journal as oversight
from backend.modules.oversight import register, sampling
from backend.modules.products.demo_tariff import calculate_demo

TODAY = today()
PASSWORD = "nur-ein-test-kennwort"
IBAN = "DE89370400440532013000"  # Beispiel-IBAN
RULES = confirmations.RULES


def upload(url, name, data, headers):
    handler = Handler(url, None, {"Content-Type": "application/octet-stream", "Content-Length": str(len(data)), "X-File-Name": name, **headers})
    handler.rfile.write(data)
    handler.rfile.seek(0)
    routes.handle_api_post(handler)
    return handler


class PortalCase(HolderCase):
    """Adas laufender Vertrag und ihr angemeldetes Konto."""
    begins_in = -100

    def setUp(self):
        super().setUp()
        auth.create_user("ada", PASSWORD, ["customer"], self.ada)
        self.session = self.login()

    def login(self, name="ada"):
        return {"Cookie": f"{routes.COOKIE}={auth.login(name, PASSWORD)}"}

    def get(self, path, session=None):
        return request("/api/customer/" + path, headers=session or self.session)

    def post(self, path, body=None, session=None):
        return request("/api/customer/" + path, body or {}, headers=session or self.session)

    def confirm(self, session=None, channel="mail"):
        portal_confirmation.confirm(channel, headers=session or self.session)

    def code(self, session=None, channel="mail"):
        return portal_confirmation.requested_code(channel, headers=session or self.session)

    def enter(self, code, session=None):
        return portal_confirmation.enter(code, headers=session or self.session)

    def later(self, **span):
        """Uhr der Schreibwege, um eine Spanne vorgestellt."""
        moment = (datetime.fromisoformat(clock.utc_now()) + timedelta(**span))
        ticks = iter(range(1, 10 ** 6))
        return patch.object(clock, "utc_now", lambda: (moment + timedelta(microseconds=next(ticks))).isoformat(timespec="microseconds"))

    def conversations(self):
        return self.rows("SELECT * FROM conversations ORDER BY recorded_at")

    def decisions(self, process):
        return [dict(row, inputs=json.loads(row["inputs"])) for row in self.rows("SELECT * FROM rule_decisions WHERE process = ? ORDER BY id", process)]

    def hold(self, process):
        with closing(store.open_store()) as db, db:
            oversight.insert(db, "automation_switches", {"process": process, "state": "paused", "reason": "Test", **oversight.entry("tester", clock.utc_now())})

    def end_contract(self):
        """Vertrag beendet und ausgeglichen, sodass nichts mehr läuft."""
        with self.at(TODAY - timedelta(days=60)):
            store.cancel(self.pid, str(TODAY - timedelta(days=20)), reason="customer_request")
        account = self.account(self.ada)
        if Decimal(account["balance"]) > 0:
            store.record_payment(self.pid, account["balance"], str(TODAY), "tester", customer_id=self.ada)
        elif Decimal(account["credit"]) > 0:
            store.record_payout(self.pid, account["credit"], str(TODAY), "tester", "Guthaben", customer_id=self.ada)

    def everything(self):
        """Inhalt aller fachlichen Tabellen."""
        with closing(store.open_store()) as db:
            names = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
            return {name: [tuple(row) for row in db.execute(f'SELECT * FROM "{name}"')] for name in names}

    def change(self, session=None, **changes):
        return self.post(f"customers/{self.ada}/changes", {"changes": changes or {"street": "Neuweg"}, "effective_at": str(TODAY), "reason": "Umzug"}, session)


class ProtectionTests(PortalCase):
    """Kriterien 1 und 2."""

    def test_every_writing_route_of_the_portal_is_classified(self):
        writing = {name for method, _, name in ROUTES["customer"] if method == "POST"}
        self.assertEqual(writing, CONFIRMED | set(UNCONFIRMED))
        self.assertFalse(CONFIRMED & set(UNCONFIRMED))
        self.assertTrue(all(UNCONFIRMED.values()))

    def test_nothing_happens_without_the_second_factor(self):
        patterns = {name: pattern for method, pattern, name in ROUTES["customer"] if name in CONFIRMED}
        own = {"change_own_customer": self.ada, "grant_mandate": self.pid, "name_refund_account": self.pid, "policy_transfer_invite": self.pid}
        self.assertEqual(set(patterns), CONFIRMED)
        before = self.everything()
        for name, pattern in patterns.items():
            path = "/api/customer/" + pattern.replace("{}", own.get(name, ""))
            answer = upload(path, "ausweis.pdf", pdf(), self.session) if name == "attach_birth_date_proof" else request(path, {"reason": "x"}, headers=self.session)
            with self.subTest(name):
                self.assertEqual((answer.status, answer.json()["confirmation_required"]), (403, True))
                self.assertEqual(set(answer.json()), {"error", "confirmation_required"})
        self.assertEqual(self.everything(), before)

    def test_every_protected_action_works_with_it(self):
        self.confirm()
        self.assertEqual(self.change().status, 200)
        self.assertEqual(self.post(f"policies/{self.pid}/mandate", {"account_holder": "Ada Beispiel", "iban": IBAN}).status, 200)
        self.assertEqual(self.post("privacy/disclosure").json()["outcome"], "provided")

    def test_staff_does_not_need_it(self):
        self.assertEqual(request(f"/api/internal/customers/{self.ada}/privacy/disclosure", {"reason": "Brief"}, USERS["internal"]).status, 200)
        self.assertEqual(mails(mail.SECURITY_SUBJECT), [])


class ConfirmationTests(PortalCase):
    """Kriterien 3 bis 6."""

    def allowed(self, session=None):
        return self.post("birth-date/preview", {"birth_date": "x"}, session).status != 403

    def test_confirmation_counts_for_one_session_and_a_short_time(self):
        other = self.login()
        self.confirm()
        self.assertEqual((self.allowed(), self.allowed(other)), (True, False))
        with self.later(minutes=RULES.confirmed_minutes - 1):
            self.assertTrue(self.allowed())
        with self.later(minutes=RULES.confirmed_minutes, seconds=5):
            self.assertFalse(self.allowed())

    def test_code_counts_once_and_only_in_its_session(self):
        other, code = self.login(), self.code()
        self.assertEqual(self.enter(code, other).status, 400)
        self.assertTrue(self.enter(code.lower()).json()["confirmation"]["confirmed"])
        self.assertEqual(self.enter(code).status, 400)
        self.assertFalse(self.allowed(other))

    def test_code_expires_and_a_new_one_replaces_it(self):
        old = self.code()
        new = self.code()
        self.assertFalse(self.enter(old).json()["confirmation"]["confirmed"])
        with self.later(minutes=RULES.mail_minutes, seconds=5):
            self.assertEqual(self.enter(new).status, 400)
        self.assertTrue(self.enter(new).json()["confirmation"]["confirmed"])

    def test_wrong_entries_end_the_code_and_mails_are_limited(self):
        code = self.code()
        for _ in range(RULES.wrong_entries):
            self.assertFalse(self.enter("falsch").json()["confirmation"]["confirmed"])
        self.assertEqual(self.enter(code).status, 400)
        for _ in range(RULES.mails_per_day - 1):
            self.code()
        refused = self.post("confirmation/code", {"channel": "mail"})
        self.assertIn("keine weiteren Codes", refused.json()["error"])

    def test_codes_and_sessions_are_never_stored_or_shown(self):
        mail_code, letter = self.code(), self.code(channel="letter")
        token = self.session["Cookie"].split("=", 1)[1]
        answers = self.get("confirmation").wfile.getvalue() + self.enter(mail_code).wfile.getvalue() + self.post("privacy/disclosure").wfile.getvalue()
        stored = b"".join(path.read_bytes() for path in data_dir().rglob("*.db*"))
        for secret in (mail_code, letter, token):
            self.assertNotIn(secret.encode(), stored)
            self.assertNotIn(secret.encode(), answers)
        self.assertNotIn(auth.session_reference(token).encode(), auth_path().read_bytes())
        self.assertNotIn(auth.session_reference(token).encode(), answers)
        self.assertNotIn(DEMO_CUSTOMER["email"].encode(), self.get("confirmation").wfile.getvalue())

    def test_letter_confirms_unless_the_password_came_by_letter(self):
        self.confirm(channel="letter")
        self.assertTrue(self.allowed())
        self.assertFalse(any((data_dir() / "postausgang").glob("*.txt")))
        # Wer nur die Post liest, setzt mit einem Brief das Passwort neu und kommt mit einem zweiten Brief trotzdem nicht weiter.
        with self.later(days=1):
            order = store.request_code(self.pid, "Beispiel") and self.rows("SELECT id FROM portal_invitation_orders ORDER BY recorded_at DESC, rowid DESC")[0]["id"]
            daily.run_invitations()
            text = (data_dir() / "postausgang" / f"{order}.txt").read_text()
            store.activate(self.pid, text.split("Code: ")[1].split()[0], "ada", "noch-ein-test-kennwort")
            thief = {"Cookie": f"{routes.COOKIE}={auth.login('ada', 'noch-ein-test-kennwort')}"}
            view = self.get("confirmation", thief).json()["confirmation"]
            self.assertFalse(view["letter"]["available"])
            self.assertIn("kein zusätzlicher Schutz", self.post("confirmation/code", {"channel": "letter"}, thief).json()["error"])
            self.assertFalse(self.allowed(thief))
        self.assertEqual(len(mails(mail.SECURITY_SUBJECT)), 1)  # Das neue Passwort meldet eine E-Mail

    def test_letters_are_limited_and_expired_ones_leave_the_outbox(self):
        for _ in range(RULES.letters):
            self.code(channel="letter")
        self.assertIn("Briefe", self.post("confirmation/code", {"channel": "letter"}).json()["error"])
        with self.later(days=RULES.letter_days + 1):
            daily.run_invitations()
        self.assertEqual([path for path in (data_dir() / "postausgang").glob("*.txt") if "dass Sie es sind" in path.read_text()], [])

    def test_notice_goes_to_the_former_address(self):
        self.confirm()
        self.assertEqual(self.change(email="neu@example.invalid").status, 200)
        notice, = mails(mail.SECURITY_SUBJECT)
        self.assertEqual(notice["To"], DEMO_CUSTOMER["email"])
        self.assertNotIn("neu@example.invalid", notice.get_content())
        self.post(f"policies/{self.pid}/mandate", {"account_holder": "Ada Beispiel", "iban": IBAN})
        self.assertEqual([row["occasion"] for row in self.rows("SELECT occasion FROM security_notices ORDER BY recorded_at")], ["customer_change", "bank_account"])

    def test_failed_action_sends_no_notice_and_a_failed_notice_stops_nothing(self):
        self.confirm()
        self.assertEqual(self.change(unbekannt="x").status, 400)
        self.assertEqual(self.rows("SELECT 1 FROM security_notices"), [])
        with patch.dict(mail.SENDERS, mail=lambda *_: (_ for _ in ()).throw(OSError())):
            self.assertEqual(self.change().status, 200)
        self.assertEqual(self.rows("SELECT outcome FROM security_notices"), [{"outcome": "failed"}])

    def test_unreachable_customers_see_other_ways(self):
        with patch.dict(mail.SENDERS, mail=lambda *_: (_ for _ in ()).throw(OSError())):
            answer = self.post("confirmation/code", {"channel": "mail"}).json()["confirmation"]
        self.assertFalse(answer["sent"])
        self.assertTrue(answer["letter"]["available"])
        self.assertIn("ohne Portal", answer["help"])

    def test_a_request_without_a_session_is_never_confirmed(self):
        with self.assertRaises(confirmation_store.ConfirmationRequired):
            confirmation_store.require(self.ada, None)

    def test_stored_codes_and_entries_are_final(self):
        self.confirm()
        for statement in ("UPDATE portal_confirmation_codes SET expires_at = '9999'", "UPDATE portal_confirmation_entries SET confirmed_until = '9999'"):
            with closing(store.open_store()) as db, self.assertRaises(Exception):
                db.execute(statement)


class DisclosureTests(PortalCase):
    """Kriterien 7 und 8."""

    def disclose(self):
        self.confirm()
        answer = self.post("privacy/disclosure")
        self.assertEqual(answer.status, 200, answer.json())
        return answer.json()

    def test_complete_copy_with_all_duties_and_without_staff(self):
        self.confirm()
        self.change()
        result = self.disclose()
        self.assertEqual((result["outcome"], result["conversation_id"], result["disclosure"]["in_review"]), ("provided", None, []))
        self.assertEqual(self.conversations(), [])
        given = {item["name"]: item["records"] for item in result["disclosure"]["tables"]}
        with closing(store.open_store()) as db:
            who = inventory.subject(db, [self.ada])
            for table in inventory.TABLES:
                count = db.execute(f"SELECT COUNT(*) FROM {table.name} WHERE {table.link} AND {table.only}", who.params()).fetchone()[0]
                name = table.section or table.name
                if table.disclosed and count and name not in ("rule_decisions_customer", "customer_privacy_requests"):  # Diese entstehen erst mit der Auskunft.
                    self.assertGreaterEqual(len(given.get(name, ())), count if name != "security_notices" else count - 1, name)
        self.assertIn("Umzug", json.dumps(given["customer_change_reasons"], ensure_ascii=False))  # Eigene Begründungen gehören dazu.
        self.assertEqual([account["username"] for account in result["disclosure"]["accounts"]], ["ada"])
        self.assertIn("experiments", result["disclosure"])
        sections = result["disclosure"]["information"]["sections"]
        self.assertEqual(result["disclosure"]["information"]["version"], information.VERSION)
        text = json.dumps(sections, ensure_ascii=False)
        # Art. 15 Abs. 1 Buchst. a bis h und Abs. 2 DSGVO
        for word in ("Wofür", "Arten von Daten", "erhält", "Wie lange", "berichtigen", "Löschung", "einschränken", "widersprechen",
                     "aufsichtsbehörde", "stammen", "Regel ohne Person", "außerhalb der Europäischen Union"):
            self.assertIn(word, text)
        self.assertTrue(all(section["title"] and section["text"] for section in sections))

    def test_unknown_texts_of_staff_wait_for_a_person_and_the_rest_comes_at_once(self):
        store.place_dunning_hold(self.pid, "Nachbarin Carla Kontaktperson rief an", "tester")
        result = self.disclose()
        text = json.dumps(result, ensure_ascii=False)
        self.assertEqual(result["outcome"], "partly")
        self.assertNotIn("Carla", text)
        self.assertIn(inventory.IN_REVIEW, text)
        self.assertIn(inventory.SECURITY, text)
        self.assertEqual([item["texts"] for item in result["disclosure"]["in_review"]], [1])
        self.assertIn("RE-", text)
        case, = self.conversations()
        self.assertEqual(case["id"], result["conversation_id"])
        # Dieselbe Auswahl landet nur einmal bei einer Person, ein neuer Text löst wieder eine Prüfung aus.
        self.assertIsNone(self.disclose()["conversation_id"])
        self.assertEqual(len(self.conversations()), 1)
        store.release_dunning_hold(self.pid, "Noch ein Vermerk", "tester")
        self.assertIsNotNone(self.disclose()["conversation_id"])

    def test_staff_view_stays_unchanged(self):
        store.place_dunning_hold(self.pid, "Ratenplan", "tester")
        self.assertIn("Ratenplan", json.dumps(store.disclose(self.ada, "Brief", "tester", ()), ensure_ascii=False))

    def test_every_free_text_is_classified(self):
        """Ein neuer Freitext muss geprüft, verborgen oder als bekannt eingeordnet sein."""
        # Texte, die eine Regel schreibt oder die nur Kennungen enthalten
        by_rule = {("customer_privacy_requests", "note"), ("sepa_mandates", "reference"), ("policy_change_evaluations", "reason"), ("dunning_closures", "reason"),
                   ("cancellation_cure_results", "reason"), ("termination_proposals", "reason"), ("withdrawal_results", "reason"), ("refund_results", "reason"),
                   ("identity_decisions", "reason"), ("application_decisions", "reason"), ("attachment_checks", "reason"), ("action_decisions", "reason"), ("expert_invoices", "reason"),
                   ("application_information", "content"), ("change_reviews", "reason")}  # Zu Kündigungen heißt die eigene Begründung ``request_reason``.
        with closing(store.open_store()) as db:
            for table in inventory.TABLES:
                if not table.disclosed or table.name in inventory.KNOWN_TEXT:
                    continue
                texts = by_rule if "request_reason" in table.staff_text else by_rule - {("change_reviews", "reason")}
                columns = {item[0] for item in db.execute(f"SELECT {table.columns} FROM {table.name} LIMIT 0").description}
                self.assertLessEqual(set(table.staff_text), columns, table.name)
                for column in columns & inventory.FREE_TEXT - set(table.staff_text):
                    self.assertTrue((table.name, column) in texts or table.withheld is not inventory.Table.withheld, f"{table.name}.{column}")

    def test_disclosure_is_logged_without_its_content(self):
        self.disclose()
        decision, = self.decisions(register.OWN_REQUESTS)
        self.assertEqual((decision["outcome"], decision["customer_id"], decision["ruleset"], decision["policy_id"]), ("provided", self.ada, self_service.REQUESTS.version, None))
        self.assertEqual(set(decision["inputs"]), {"request", "tables", "held"})
        logged = self.rows("SELECT kind, outcome, recorded_by FROM customer_privacy_requests")
        self.assertEqual(logged, [{"kind": "disclosure", "outcome": "provided", "recorded_by": "ada"}])


class RequestTests(PortalCase):
    """Kriterien 9, 10 und 17."""

    def test_running_contract_goes_to_a_person_and_is_never_refused(self):
        self.confirm()
        for path, body in (("privacy/erasure", {"reason": "Ich kündige bald."}), ("privacy/restriction", {"ground": "claims"})):
            answer = self.post(path, body)
            self.assertEqual((answer.status, answer.json()["outcome"]), (200, "referred"), answer.json())
            self.assertTrue(answer.json()["conversation_id"])
        self.assertEqual(self.rows("SELECT 1 FROM customer_privacy_measures"), [])
        self.assertEqual([row["outcome"] for row in self.rows("SELECT outcome FROM customer_privacy_requests")], ["referred"])
        self.assertEqual(len(self.conversations()), 2)
        self.assertFalse(self.get("privacy").json()["immediate"])

    def test_erasure_is_accepted_and_confirmed_at_once(self):
        self.end_contract()
        self.confirm()
        self.assertTrue(self.get("privacy").json()["immediate"])
        answer = self.post("privacy/erasure").json()
        self.assertEqual(answer["outcome"], "restricted")
        self.assertIn("angenommen", answer["letter"]["content"])
        self.assertIn(answer["erasable_from"], answer["letter"]["content"])
        self.assertEqual(self.rows("SELECT kind, title FROM customer_letters WHERE kind = 'erasure'"), [{"kind": "erasure", "title": answer["letter"]["title"]}])
        self.assertEqual(self.conversations(), [])
        self.assertEqual(self.get("privacy").status, 401)
        self.assertEqual(self.rows("SELECT kind FROM customer_privacy_measures"), [{"kind": "restriction"}])

    def test_restriction_counts_at_once(self):
        self.end_contract()
        self.confirm()
        self.assertEqual(self.post("privacy/restriction", {"ground": "ausgedacht"}).status, 400)
        answer = self.post("privacy/restriction", {"ground": "accuracy"}).json()
        self.assertEqual(answer["outcome"], "restricted")
        self.assertIn("eingeschränkt", answer["letter"]["content"])
        self.assertEqual(self.get("privacy").status, 401)

    def test_internal_hold_is_not_revealed(self):
        self.end_contract()
        store.place_measure(self.ada, "hold", "Verfahren gegen Dritte", "tester")
        self.confirm()
        answer = self.post("privacy/erasure")
        self.assertEqual(answer.json()["outcome"], "referred")
        copy = json.dumps(self.post("privacy/disclosure").json(), ensure_ascii=False)
        self.assertNotIn("Verfahren gegen Dritte", copy)
        self.assertNotIn("Sperre", json.dumps(answer.json(), ensure_ascii=False))

    def test_paused_rule_sends_everything_to_a_person(self):
        self.end_contract()
        for process in (register.OWN_REQUESTS, register.BIRTH_DATES, register.DUPLICATES):
            self.hold(process)
        self.confirm()
        for path, body in (("privacy/disclosure", {}), ("privacy/erasure", {}), ("privacy/restriction", {"ground": "accuracy"}), ("birth-date", {"birth_date": "1990-05-01"})):
            answer = self.post(path, body)
            self.assertEqual((answer.status, answer.json()["outcome"]), (200, "referred"), path)
        self.assertEqual(len(self.conversations()), 4)
        self.assertEqual(self.rows("SELECT 1 FROM customer_privacy_measures"), [])

    def test_every_decision_names_rule_inputs_and_provision(self):
        self.confirm()
        self.post("privacy/disclosure")
        self.post("birth-date", {"birth_date": "1990-05-01"})
        for row in self.decisions(register.OWN_REQUESTS) + self.decisions(register.BIRTH_DATES):
            self.assertEqual(row["ruleset"], rulesets.current()[row["process"]])
            self.assertTrue(row["inputs"] and "DSGVO" in row["provisions"] and row["customer_id"] == self.ada)

    def test_decisions_reach_the_samples(self):
        self.confirm()
        self.post("privacy/disclosure")
        with closing(store.open_store()) as db, db:
            sampling.draw(db, str(TODAY), clock.utc_now())
            item, = [item for item in sampling.listed(db) if item["process"] == register.OWN_REQUESTS]
        self.assertEqual((item["customer_id"], item["decision"]), (self.ada, "Vollständige Auskunft"))
        self.confirm()
        names = {table["name"] for table in self.post("privacy/disclosure").json()["disclosure"]["tables"]}
        self.assertLessEqual({"rule_decisions_customer", "automation_samples_customer"}, names)

    def test_erasure_removes_the_new_records(self):
        self.confirm(channel="letter")
        self.confirm()
        self.post("privacy/disclosure")
        with closing(store.open_store()) as db, db:
            db.execute("BEGIN")
            erased = [table for table in inventory.TABLES if table.name in ("portal_confirmation_codes", "portal_confirmation_entries", "customer_letters") or table.section == "rule_decisions_customer"]
            self.assertEqual(len(erased), 4)
            for table in erased:
                self.assertTrue(table.personal, table.name)
        erasure.confirmation_store.discard_of([self.ada])
        self.assertEqual(mails(mail.CONFIRMATION_SUBJECT) + mails(mail.SECURITY_SUBJECT), [])


class BirthDateCase(PortalCase):
    """Adas Vertrag mit bekanntem Geburtsdatum. 18 bis 29 Jahre zahlen mehr als 30 bis 59."""
    BORN = f"{TODAY.year - 25}-06-10"

    def setUp(self):
        super().setUp()
        store.correct_birth_date(self.ada, self.BORN, "Nachgereicht")
        self.confirm()

    def born(self):
        return store.customer_versions(self.ada)["current"]["birth_date"]

    def other(self, years=0, day="10", month="06"):
        return f"{TODAY.year - 25 - years}-{month}-{day}"

    def current_premium(self):
        return store.policy_at(self.pid, str(TODAY))["quote"]["premium"]

    def preview(self, birth_date):
        return self.post("birth-date/preview", {"birth_date": birth_date}).json()["preview"]

    def proof(self, data=None):
        answer = upload("/api/customer/birth-date/proof", "ausweis.pdf", data or pdf(), self.session)
        self.assertEqual(answer.status, 200, answer.json())
        return answer.json()["attachment"]


class BirthDateTests(BirthDateCase):
    """Kriterien 11 bis 14."""

    def test_without_consequence_it_counts_at_once(self):
        before = self.current_premium()
        self.assertEqual(self.preview(self.other(day="11"))["way"], "immediate")
        self.assertEqual(self.born(), self.BORN)
        answer = self.post("birth-date", {"birth_date": self.other(day="11")}).json()
        self.assertEqual((answer["outcome"], answer["conversation_id"]), ("corrected", None))
        self.assertEqual((self.born(), self.current_premium()), (self.other(day="11"), before))
        self.assertEqual(self.conversations(), [])

    def test_preview_stores_nothing(self):
        before = self.everything()
        for birth_date in (self.other(day="11"), self.other(years=10), self.other(years=-10), "1950-01-01"):
            self.preview(birth_date)
        self.assertEqual(self.everything(), before)

    def test_new_premium_needs_proof_and_agreement(self):
        wanted, before = self.other(years=10), self.current_premium()
        shown = self.preview(wanted)
        contract, = shown["contracts"]
        self.assertEqual((shown["way"], contract["premium_before"]), ("proof", before))
        self.assertLess(Decimal(contract["premium_after"]), Decimal(before))
        self.assertLess(Decimal(contract["difference"]), 0)
        body = {"birth_date": wanted, "agreement": shown["agreement"]}
        self.assertIn("Nachweis", self.post("birth-date", body).json()["error"])
        proof = self.proof()
        self.assertEqual(proof["state"], "released")
        self.assertEqual(self.post("birth-date", {"birth_date": wanted, "evidence": proof["id"]}).status, 400)  # ohne Zustimmung
        self.assertEqual(self.post("birth-date", {"birth_date": self.other(years=11), "agreement": shown["agreement"], "evidence": proof["id"]}).status, 400)
        self.assertEqual((self.born(), self.current_premium()), (self.BORN, before))
        billed = self.billed()
        done = self.post("birth-date", dict(body, evidence=proof["id"]))
        self.assertEqual((done.status, done.json()["outcome"]), (200, "corrected"), done.json())
        self.assertEqual((self.born(), self.current_premium()), (wanted, contract["premium_after"]))
        self.assertEqual(self.billed() - billed, Decimal(contract["difference"]))
        self.assertEqual(self.states(), ["closed"])
        decision, = self.decisions(register.BIRTH_DATES)
        self.assertEqual((decision["inputs"]["evidence"], decision["inputs"]["previous"]), (proof["id"], self.BORN))

    def billed(self):
        return sum(Decimal(row["amount"]) for row in self.rows("SELECT amount FROM invoices WHERE policy_id = ?", self.pid))

    def states(self):
        return [item["state"] for item in self.get("conversations").json()["conversations"]]

    def test_unusable_or_foreign_files_prove_nothing(self):
        wanted = self.other(years=10)
        body = {"birth_date": wanted, "agreement": self.preview(wanted)["agreement"]}
        blocked = self.proof(pdf(b"<< /S /JavaScript /JS (app.alert(1)) >>"))
        self.assertEqual(blocked["state"], "blocked")
        self.assertIn("nicht angenommen", self.post("birth-date", dict(body, evidence=blocked["id"])).json()["error"])
        case = self.post("conversations", {"topic": "general", "subject": "Frage", "content": "Text"}).json()["conversation"]["id"]
        other = upload(f"/api/customer/conversations/{case}/attachments", "a.pdf", pdf(), self.session).json()["attachment"]["id"]
        self.assertIn("zuerst einen Nachweis", self.post("birth-date", dict(body, evidence=other)).json()["error"])
        self.assertEqual(self.born(), self.BORN)

    def test_uninsurable_age_corrects_the_data_and_leaves_the_contract(self):
        before, wanted = self.current_premium(), self.other(years=-10)
        shown = self.preview(wanted)
        self.assertEqual((shown["way"], shown["contracts"]), ("data_only", []))
        answer = self.post("birth-date", {"birth_date": wanted}).json()
        self.assertEqual(answer["outcome"], "data_only")
        self.assertEqual((self.born(), self.current_premium()), (wanted, before))
        self.assertEqual(self.states(), ["waiting"])
        self.assertEqual(self.rows("SELECT 1 FROM policy_changes WHERE birth_date = ?", wanted), [])

    def test_staff_can_finish_the_contract_after_the_rule_corrected_only_the_data(self):
        self.post("birth-date", {"birth_date": self.other(years=-10)})
        with self.assertRaisesRegex(ValueError, "18"):
            store.correct_birth_date(self.ada, self.other(years=-10), "Geprüft", actor="tester")
        self.assertEqual(self.born(), self.other(years=-10))

    def test_another_person_or_a_second_correction_needs_a_person(self):
        self.assertEqual(self.preview("1950-01-01")["way"], "person")
        self.assertEqual(self.preview(f"{TODAY.year - 25}-10-06")["way"], "immediate")  # Tag und Monat vertauscht
        self.assertEqual(self.post("birth-date", {"birth_date": "1950-01-01"}).json()["outcome"], "referred")
        self.assertEqual(self.born(), self.BORN)
        self.post("birth-date", {"birth_date": self.other(day="11")})
        self.assertEqual(self.preview(self.other(day="12"))["way"], "person")

    def test_a_relative_with_the_wanted_date_needs_a_person(self):
        wanted = self.other(day="11")
        risk = dict(self.risk, birth_date=wanted)
        relative = store.submit(risk, calculate_demo(risk), str(TODAY + timedelta(days=5)), customer=dict(DEMO_CUSTOMER, email="anders@example.invalid", birth_date=wanted))
        if relative["status"] == "identity_review":
            store.resolve_identity(relative["id"], None, True)
        self.assertEqual(self.preview(wanted)["way"], "person")

    def test_same_or_invalid_date_is_a_plain_error(self):
        for birth_date in (self.BORN, "2999-01-01", "gestern", None):
            self.assertEqual(self.post("birth-date", {"birth_date": birth_date}).status, 400, birth_date)
        self.assertEqual(self.decisions(register.BIRTH_DATES), [])


class DuplicateTests(PortalCase):
    """Kriterien 15 und 16."""
    BORN = "1990-05-01"

    def setUp(self):
        super().setUp()
        store.correct_birth_date(self.ada, self.BORN, "Nachgereicht")

    def second(self, birth_date=BORN, start=400, **more):
        risk = dict(self.risk, birth_date=birth_date)
        app = store.submit(risk, calculate_demo(risk), str(TODAY + timedelta(days=start)), customer=dict(DEMO_CUSTOMER, email="zweite@example.invalid", birth_date=birth_date, **more))
        if app["status"] == "identity_review":
            store.resolve_identity(app["id"], None, True)
        return store.issue(app["id"])["policy_id"]

    def test_only_the_same_person_is_offered(self):
        self.assertEqual(self.get("duplicate").json(), {"duplicate": {"offer": False, "sent": False}})
        self.second(birth_date="1960-02-02")  # etwa ein Elternteil mit gleichem Namen
        self.assertFalse(self.get("duplicate").json()["duplicate"]["offer"])
        self.assertEqual(self.post("duplicate/code").status, 400)

    def test_code_by_letter_merges_and_nothing_else_does(self):
        policy = self.second()
        other = self.rows("SELECT customer_id FROM issued_policies WHERE id = ?", policy)[0]["customer_id"]
        self.assertNotEqual(other, self.ada)
        store.cancel(self.pid, str(TODAY + timedelta(days=60)), reason="customer_request")
        answers = [self.get("duplicate"), self.post("duplicate/code")]
        self.assertEqual(answers[0].json()["duplicate"], {"offer": True, "sent": False})
        self.assertEqual(answers[1].json(), {"outcome": "offered", "conversation_id": None})
        for answer in answers:
            for secret in (policy, other, "zweite@"):
                self.assertNotIn(secret.encode(), answer.wfile.getvalue())
        self.assertEqual(self.rows("SELECT 1 FROM customer_merges"), [])
        self.assertTrue(self.get("duplicate").json()["duplicate"]["sent"])
        self.assertEqual(self.post("duplicate/code").status, 400)
        letters = [path.read_text() for path in (data_dir() / "postausgang").glob("*.txt")]
        text = next(text for text in letters if policy in text)
        linked = self.post("access/contracts", {"contract_number": policy, "code": text.split("Code: ")[1].split()[0]})
        self.assertEqual(linked.status, 200, linked.json())
        self.assertEqual(len(self.rows("SELECT 1 FROM customer_merges")), 1)
        self.assertFalse(self.get("duplicate").json()["duplicate"]["offer"])

    def test_the_offer_is_not_named_in_the_disclosure(self):
        policy = self.second()
        self.post("duplicate/code")
        self.confirm()
        text = json.dumps(self.post("privacy/disclosure").json(), ensure_ascii=False)
        self.assertNotIn(policy, text)

    def test_paused_rule_asks_a_person(self):
        self.second()
        self.hold(register.DUPLICATES)
        self.assertEqual(self.post("duplicate/code").json()["outcome"], "referred")
        self.assertEqual(len(self.conversations()), 1)


if __name__ == "__main__":
    unittest.main()
