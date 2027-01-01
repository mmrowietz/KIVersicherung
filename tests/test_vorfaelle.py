"""IT-Vorfälle und Datenpannen, siehe docs/betrieb/vorfaelle.md. Alle Angaben sind erfunden."""
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from unittest.mock import patch

from api_client import USERS, request
from holder_case import HolderCase
from backend.auth import service as auth
from backend.database import clock, incident_store as store, oversight_store, worklist_store
from backend.database.store import open_store
from backend.jobs import daily, rulesets
from backend.modules.incidents import rules
from backend.modules.incidents.drafts import MISSING
from backend.modules.oversight.register import INCIDENTS

BASE = "/api/internal/incidents"
ANNA = USERS["internal"]
LETTER = {"what": "Eine Liste mit Adressen war offen abrufbar.", "consequences": "Fremde können Ihre Adresse kennen.",
          "measures": "Wir haben die Liste gesperrt.", "advice": "Achten Sie auf verdächtige Post."}
_TWO = ["critical_service", "duration", "clients"]


def stamp(local):
    return clock.local_moment(local)


class RuleTests(unittest.TestCase):
    def test_schwellen(self):
        for criteria, major in (([], False), (["malicious_access"], True), (["critical_service"], False), (["critical_service", "duration"], False), (_TWO, True),
                                (["duration", "clients", "costs"], False), (["critical_service", "customer_finances", "costs"], False)):
            with self.subTest(criteria):
                self.assertEqual(rules.propose(criteria)[0], major)

    def test_erstmeldung(self):
        known = stamp("2027-03-01T08:00")
        for classified, due in (("2027-03-01T10:00", "2027-03-01T14:00"), ("2027-03-02T06:00", "2027-03-02T08:00"), ("2027-03-02T09:00", "2027-03-02T13:00")):
            with self.subTest(classified):
                self.assertEqual(rules.initial_due(known, stamp(classified)), stamp(due))

    def test_ein_monat_bleibt_bei_gleicher_ortszeit(self):
        self.assertEqual(rules.month_after(stamp("2027-01-31T09:00")), stamp("2027-02-28T09:00"))
        self.assertEqual(rules.month_after(stamp("2027-03-10T09:00")), stamp("2027-04-10T09:00"))  # Umstellung auf Sommerzeit dazwischen

    def test_erinnerungen_bei_72_stunden(self):
        start = datetime.fromisoformat(stamp("2027-03-01T08:00"))
        at = lambda hours: (start + timedelta(hours=hours)).isoformat(timespec="microseconds")
        duty = rules.Duty("x", "x", at(0), at(72), "x")
        self.assertEqual([rules.reminder_step(duty, at(hours)) for hours in (0, 23, 24, 47, 48, 59, 60, 90)], [0, 0, 1, 1, 2, 2, 3, 3])


class IncidentCase(HolderCase):
    begins_in = -100

    def setUp(self):
        super().setUp()
        self.now("2027-03-01T08:00")
        self.addCleanup(lambda: self.clock.stop())

    def now(self, local):
        if hasattr(self, "clock"):
            self.clock.stop()
        start, ticks = datetime.fromisoformat(stamp(local)), iter(range(1, 999999))
        self.clock = patch("backend.database.clock.utc_now", lambda: (start + timedelta(microseconds=next(ticks))).isoformat(timespec="microseconds"))
        self.clock.start()

    def report(self, known="2027-03-01T07:00"):
        return store.report("Adressliste offen", "Eine interne Liste war ohne Anmeldung abrufbar.", known, None, "anna")["id"]

    def assess(self, number, criteria=(), major=False, risk="none", reason="Geprüft"):
        return store.assess(number, list(criteria), major, risk, reason, "anna")

    def submit(self, number, code, at, content="Vollständige Angaben", **more):
        return store.submit(number, code, at, content, more.get("reference"), more.get("late"), "anna")

    def due(self, item):
        return [(duty["code"], duty["due_at"]) for duty in item["duties"]]


class ReportingTests(IncidentCase):
    def test_kenntnis_startet_die_frist_zur_einstufung(self):
        item = store.details(self.report())
        self.assertEqual((item["number"], item["state"], self.due(item)), ("VF-2027-0001", "reported", [("assessment", stamp("2027-03-02T07:00"))]))
        for known, occurred in (("2027-03-01T09:00", None), ("2027-03-01T07:00", "2027-03-01T07:30"), ("gestern", None), (None, None)):
            with self.subTest(known), self.assertRaises(ValueError):
                store.report("x", "x", known, occurred, "anna")

    def test_ganzer_weg_eines_schwerwiegenden_vorfalls(self):
        number = self.report()
        item = self.assess(number, _TWO, True, "risk")
        self.assertEqual(self.due(item), [("initial", stamp("2027-03-01T12:00")[:-9] + item["duties"][0]["due_at"][-9:]), ("data_breach", stamp("2027-03-04T07:00"))])
        self.assertEqual([entry["code"] for entry in item["reports"]], ["initial", "data_breach"])
        with self.assertRaisesRegex(ValueError, "fehlt noch"):
            store.close(number, "x", "anna")
        with self.assertRaisesRegex(ValueError, "offene Stellen"):
            self.submit(number, "initial", "2027-03-01T08:00", item["reports"][0]["draft"])
        self.now("2027-03-01T11:00")
        item = self.submit(number, "initial", "2027-03-01T10:30", reference="B-7")
        self.assertEqual(dict(self.due(item))["intermediate"], stamp("2027-03-04T10:30"))
        item = self.submit(number, "data_breach", "2027-03-01T10:45")
        self.assertIn("Zeichen der Behörde: B-7", item["reports"][0]["draft"])
        self.now("2027-03-03T11:00")
        self.submit(number, "intermediate", "2027-03-03T10:00")
        item = self.submit(number, "intermediate", "2027-03-03T10:30")
        self.assertEqual(self.due(item), [("final", stamp("2027-04-03T10:30"))])
        item = self.submit(number, "final", "2027-03-03T10:50")
        self.assertEqual(item["duties"], [])
        self.assertEqual(store.close(number, "Falsche Freigabe, jetzt geprüft", "anna")["state"], "closed")
        for action in (lambda: self.assess(number), lambda: store.add_measure(number, "x", "anna")):
            with self.assertRaisesRegex(ValueError, "abgeschlossen"):
                action()

    def test_spaetere_fassung_mit_gleichem_ergebnis_verschiebt_die_frist_nicht(self):
        number = self.report()
        before = self.due(self.assess(number, _TWO, True))
        self.now("2027-03-01T10:00")
        self.assertEqual(self.due(self.assess(number, _TWO, True, reason="Weitere Angaben")), before)

    def test_herabstufung_nach_der_erstmeldung_ist_mitzuteilen(self):
        number = self.report()
        self.assess(number, _TWO, True)
        self.submit(number, "initial", "2027-03-01T08:00")
        self.assertEqual([code for code, _ in self.due(self.assess(number, ["critical_service"], False))], ["reclassification"])
        self.assertEqual(self.submit(number, "reclassification", "2027-03-01T08:00")["duties"], [])
        self.assertEqual([code for code, _ in self.due(self.assess(number, _TWO, True))], ["initial"])

    def test_verspaetung_braucht_einen_grund(self):
        number = self.report()
        self.assess(number, risk="risk")
        self.now("2027-03-05T08:00")
        with self.assertRaisesRegex(ValueError, "Grund der Verspätung"):
            self.submit(number, "data_breach", "2027-03-05T07:30")
        self.assertEqual(self.submit(number, "data_breach", "2027-03-05T07:30", late="Umfang war unklar")["submissions"][0]["late_reason"], "Umfang war unklar")

    def test_unpassende_meldungen(self):
        number = self.report()
        with self.assertRaisesRegex(ValueError, "nicht vorgesehen"):
            self.submit(number, "initial", "2027-03-01T07:30")
        self.assess(number, risk="risk")
        for code, at, text in (("initial", "2027-03-01T07:30", "nicht vorgesehen"), ("anders", "2027-03-01T07:30", "nicht vorgesehen"),
                               ("data_breach", "2027-03-01T06:00", "Zeitpunkt"), ("data_breach", "2027-03-01T09:00", "Zeitpunkt")):
            with self.subTest(code=code, at=at), self.assertRaisesRegex(ValueError, text):
                self.submit(number, code, at)

    def test_ohne_risiko_bleibt_die_begruendung(self):
        number = self.report()
        with self.assertRaisesRegex(ValueError, "Begründung"):
            self.assess(number, reason=" ")
        item = self.assess(number, reason="Die Liste enthielt nur Firmennamen.")
        self.assertEqual((item["duties"], item["assessments"][0]["reason"]), ([], "Die Liste enthielt nur Firmennamen."))

    def test_abweichung_vom_vorschlag_wird_mit_gespeichert(self):
        entry = self.assess(self.report(), ["malicious_access"], False)["assessments"][0]
        self.assertEqual((entry["proposed"], entry["major"], entry["ruleset"]), (True, False, rules.VERSION))

    def test_unbrauchbare_einstufung(self):
        number = self.report()
        for values in ((["x"], False, "none"), ("malicious_access", False, "none"), ([["x"]], False, "none"), (["costs", "costs"], False, "none"), ([], 1, "none"), ([], False, "viel")):
            with self.subTest(values), self.assertRaises(ValueError):
                store.assess(number, *values, "x", "anna")

    def test_entwurf_markiert_was_fehlt(self):
        number = self.report()
        store.add_measure(number, "Liste gesperrt", "anna")
        draft = self.assess(number, risk="risk")["reports"][0]["draft"]
        self.assertIn(MISSING, draft)
        self.assertIn("Ergriffene und geplante Maßnahmen: Liste gesperrt", draft)
        self.assertIn("01.03.2027, 07:00 Uhr", draft)

    def test_eintraege_sind_unveraenderlich(self):
        number = self.report()
        self.assess(number)
        store.close(number, "Behoben", "anna")
        with closing(open_store()) as db:
            for sql in ("UPDATE incidents SET known_at = 'x'", "UPDATE incident_assessments SET risk = 'high'", "DELETE FROM incident_closures",
                        "INSERT INTO incident_measures (incident_id, text, recorded_by, recorded_at, effective_at) VALUES (1, 'x', 'x', '2027-03-01T08:00:00.000000+00:00', '2027-03-01')"):
                with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)


class CustomerTests(IncidentCase):
    def high(self, criteria=(), major=False):
        number = self.report()
        self.assess(number, criteria, major, "high")
        return number

    def test_jeder_kunde_erhaelt_ein_schreiben(self):
        number = self.high()
        self.assertEqual(store.notify_customers(number, [self.pid.upper(), self.ada], LETTER, "anna")["recipients"], 1)
        with self.assertRaisesRegex(ValueError, "schon unterrichtet"):
            store.notify_customers(number, "all", LETTER, "anna")
        letters = self.rows("SELECT * FROM customer_letters WHERE kind = 'incident'")
        self.assertEqual([letter["customer_id"] for letter in letters], [self.ada])
        for text in LETTER.values():
            self.assertIn(text, letters[0]["content"])

    def test_nur_wenn_noetig_und_nur_bekannte_nummern(self):
        number = self.report()
        self.assess(number, risk="risk")
        with self.assertRaisesRegex(ValueError, "keine Unterrichtung"):
            store.notify_customers(number, "all", LETTER, "anna")
        number = self.high()
        for recipients in ([], ["unbekannt"], "einer", None, [5]):
            with self.subTest(recipients), self.assertRaises(ValueError):
                store.notify_customers(number, recipients, LETTER, "anna")
        with self.assertRaisesRegex(ValueError, "Was Sie tun können"):
            store.notify_customers(number, "all", {**LETTER, "advice": ""}, "anna")
        self.assertEqual(self.rows("SELECT * FROM customer_letters WHERE kind = 'incident'"), [])

    def test_ausnahme_nur_nach_dsgvo(self):
        number = self.high()
        with self.assertRaisesRegex(ValueError, "Art. 34"):
            store.waive_notice(number, "keine Lust", "x", "anna")
        self.assertEqual([code for code, _ in self.due(store.waive_notice(number, "protected", "Die Datei war verschlüsselt.", "anna"))], ["data_breach"])
        item = self.assess(number, ["malicious_access", "customer_finances"], True, "high")
        self.assertIn("letters", [code for code, _ in self.due(item)])
        with self.assertRaisesRegex(ValueError, "zulässig"):
            store.waive_notice(number, "averted", "x", "anna")


class WatchTests(IncidentCase):
    def attack(self, count, names=10):
        with closing(auth._open()) as db, db:
            db.executemany("INSERT INTO login_attempts VALUES (?, ?, 0)", [(f"name{index % names}", clock.utc_now()) for index in range(count)])

    def test_viele_fehlversuche_ergeben_einen_vorfall_ohne_namen(self):
        self.attack(29)
        self.assertEqual(store.detect(), (1, 0, 0))
        self.attack(1)
        self.assertEqual((store.detect(), store.detect()), ((1, 1, 0), (1, 0, 0)))
        item = store.details(1)
        self.assertEqual(item["recorded_by"], "Anmelderegel")
        self.assertIn("30 Anmeldungen mit 10 verschiedenen", item["description"])
        self.assertNotIn("name1", item["description"])

    def test_nach_dem_abschluss_zaehlen_nur_neue_versuche(self):
        self.attack(40)
        store.detect()
        self.assess(1)
        store.close(1, "Fehlerhafte Anwendung eines Kunden", "anna")
        self.assertEqual(store.detect()[1], 0)
        self.attack(30)
        self.assertEqual(store.detect()[1], 1)

    def test_erinnerung_je_stufe_einmal_und_nach_pause_nur_die_letzte(self):
        number = self.report()
        self.assess(number, risk="risk")
        self.assertEqual(store.remind(), (1, 0, 0))
        for local, steps in (("2027-03-02T08:00", [1]), ("2027-03-02T09:00", [1]), ("2027-03-04T00:00", [1, 3])):
            self.now(local)
            store.remind()
            self.assertEqual([entry["step"] for entry in store.details(number)["reminders"]], steps)

    def test_angehaltener_ablauf_erkennt_und_erinnert_nicht(self):
        oversight_store.switch(INCIDENTS, "paused", "Test", "lena", True, rulesets.current())
        self.attack(50)
        self.report("2027-02-20T07:00")
        self.assertEqual((store.detect()[1], store.remind()), (0, (0, 0, 0)))

    def test_lauf_prueft_stuendlich(self):
        self.attack(30)
        self.assertEqual(daily.run_incidents()["created"], 1)
        self.assertIn("neue Vorfälle", daily.summary(daily.run_incidents()))
        ran, stop = [], unittest.mock.Mock(is_set=unittest.mock.Mock(side_effect=[False, True]))
        with patch.object(daily, "run_if_due", lambda: None), patch.object(daily, "run_incidents", lambda: ran.append(1) or {"job": daily.INCIDENT_JOB, "created": 0, "failed": 0}):
            daily._loop(stop)
        self.assertEqual(ran, [1])


class InterfaceTests(IncidentCase):
    def test_weg_ueber_die_schnittstelle_und_arbeitskorb(self):
        answer = request(BASE, {"title": "Ausfall", "description": "Portal nicht erreichbar", "known_at": "2027-03-01T07:00"}, ANNA)
        self.assertEqual(answer.status, 200, answer.json())
        number = answer.json()["incident"]["id"]
        case = next(item for item in worklist_store.overview()["cases"] if item["kind"] == "incident")
        self.assertEqual((case["title"], case["due_on"], case["href"]), ("VF-2027-0001: Ausfall", "2027-03-02", f"#/incidents/{number}"))
        post = lambda path, body: request(f"{BASE}/{number}/{path}", body, ANNA)
        self.assertEqual(post("assessments", {"criteria": [], "major": False, "risk": "high", "reason": "Namen und Konten"}).status, 200)
        self.assertEqual(post("measures", {"text": "Zugang gesperrt"}).status, 200)
        self.assertEqual(post("submissions", {"report": "data_breach", "submitted_at": "2027-03-01T07:30", "content": "Alles"}).status, 200)
        self.assertEqual(post("notices", {"recipients": "all", **LETTER}).json()["incident"]["duties"], [])
        self.assertEqual(post("waiver", {"ground": "public", "reason": "x"}).status, 400)
        self.assertEqual(post("closure", {"cause": "Fehler behoben"}).json()["incident"]["state"], "closed")
        shown = request(BASE, None, ANNA).json()
        self.assertEqual((shown["open"], [item["id"] for item in shown["closed"]], shown["recent"]), ([], [number], 1))
        details = request(f"{BASE}/{number}", None, ANNA).json()["incident"]
        self.assertEqual((len(details["criteria"]), details["reports"]), (9, []))
        self.assertEqual([request(f"{BASE}/99", None, ANNA).status, request(f"{BASE}/99/measures", {"text": "x"}, ANNA).status], [404, 404])


if __name__ == "__main__":
    unittest.main()
