"""Beschlüsse, Schlüsselfunktionen und die Leserolle der Revision, siehe docs/betrieb/schluesselfunktionen.md."""
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import timedelta
from unittest.mock import patch

from api_client import request
from business_time import today
from holder_case import use_empty_store
from backend.api import routes
from backend.api.channels import ROUTES
from backend.auth import service as auth
from backend.database import governance_store as store, worklist_store
from backend.database.store import open_store
from backend.modules.governance.register import conflicts

TODAY = today()
BASE = "/api/internal/governance"
PASSWORD = "nur-fuer-tests-123"
ACCOUNTS = {"lena": ["internal", "management"], "max": ["internal", "management"], "ida": ["internal"], "tom": ["internal", "technical"], "rita": ["audit"], "rolf": ["audit"]}


def user(name):
    return {"username": name, "roles": ACCOUNTS[name], "customer_id": None}


class GovernanceCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        environment = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        environment.start()
        self.addCleanup(environment.stop)
        use_empty_store()
        for name, roles in ACCOUNTS.items():
            auth.create_user(name, PASSWORD, roles)

    def appoint(self, function="compliance", person="ida", deputy=None, starts_on=None):
        return store.propose({"kind": "appointment", "function": function, "person": person, "deputy": deputy,
                              "starts_on": starts_on or str(TODAY), "content": "Lebenslauf und Zeugnisse liegen vor."}, "ida")

    def adopt(self, item):
        store.vote(item["id"], "approved", None, "lena")
        return store.vote(item["id"], "approved", None, "max")

    def function(self, code):
        return next(item for item in store.overview()["functions"] if item["code"] == code)

    def cases(self, kind):
        return [item for item in worklist_store.overview()["cases"] if item["kind"] == kind]


class ResolutionTests(GovernanceCase):
    def propose(self):
        return store.propose({"kind": "guideline", "title": "Risikostrategie", "content": "Wir zeichnen nur Privatkunden."}, "ida")

    def test_zwei_verschiedene_personen_muessen_zustimmen(self):
        item = self.propose()
        self.assertEqual(store.vote(item["id"], "approved", None, "lena")["state"], "open")
        with self.assertRaisesRegex(ValueError, "zweite Person"):
            store.vote(item["id"], "approved", None, "lena")
        self.assertEqual(store.vote(item["id"], "approved", None, "max")["state"], "adopted")
        with self.assertRaisesRegex(ValueError, "bereits entschieden"):
            store.vote(item["id"], "rejected", "Zu spät", "ida")

    def test_eine_ablehnung_beendet_und_braucht_eine_begruendung(self):
        item = self.propose()
        store.vote(item["id"], "approved", None, "lena")
        with self.assertRaisesRegex(ValueError, "Begründung"):
            store.vote(item["id"], "rejected", " ", "max")
        self.assertEqual(store.vote(item["id"], "rejected", "Zu eng", "max")["state"], "rejected")

    def test_eintraege_sind_unveraenderlich(self):
        item = self.adopt(self.propose())
        with closing(open_store()) as db:
            for sql in ("UPDATE governance_resolutions SET content = 'x'", "UPDATE governance_votes SET outcome = 'rejected', reason = 'x'",
                        "DELETE FROM governance_votes", "DELETE FROM governance_resolutions"):
                with self.subTest(sql), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
        self.assertEqual(len(item["content_sha256"]), 64)

    def test_geaenderter_wortlaut_laesst_sich_nicht_beschliessen(self):
        item = self.propose()
        with closing(open_store()) as db, db:
            db.execute("DROP TRIGGER governance_resolutions_are_final")
            db.execute("UPDATE governance_resolutions SET content = 'Wir zeichnen alles.'")
        with self.assertRaisesRegex(ValueError, "Prüfsumme"):
            store.vote(item["id"], "approved", None, "lena")

    def test_unbrauchbare_angaben(self):
        for payload in ({}, {"kind": "anders"}, {"kind": "guideline", "title": "", "content": "x"}, {"kind": "guideline", "title": "x", "content": 5},
                        {"kind": "guideline", "title": "x" * 161, "content": "x"}, {"kind": "guideline", "title": "x", "content": "x", "person": "ida"},
                        {"kind": "appointment", "function": "chef", "person": "ida", "starts_on": str(TODAY), "content": "x"},
                        {"kind": ["guideline"], "title": "x", "content": "x"}, {"kind": "appointment", "function": ["risk"], "content": "x"}):
            with self.subTest(payload), self.assertRaises(ValueError):
                store.propose(payload, "ida")

    def test_offener_beschluss_steht_im_arbeitskorb(self):
        item = self.propose()
        self.assertEqual([(case["title"], case["role"]) for case in self.cases("resolution")], [("Risikostrategie", "management")])
        self.adopt(item)
        self.assertEqual(self.cases("resolution"), [])


class FunctionTests(GovernanceCase):
    def test_rollen_die_sich_nicht_vertragen(self):
        self.assertTrue(conflicts("audit", {"internal"}) and conflicts("audit", {"audit", "internal"}) and conflicts("risk", {"audit"}) and conflicts("risk", {"technical"}))
        for role in ("admin", "management", "technical"):
            self.assertTrue(conflicts("data_protection", {"internal", role}))
        self.assertEqual([conflicts("audit", {"audit"}), conflicts("risk", {"internal", "management"}), conflicts("data_protection", {"internal", "legal"})], [[], [], []])

    def test_besetzung_beginnt_mit_dem_beschluss_und_loest_die_vorige_ab(self):
        self.adopt(self.appoint())
        self.assertEqual([(entry["person"], entry["state"]) for entry in self.function("compliance")["terms"]], [("ida", "active")])
        self.adopt(self.appoint(person="tom", deputy="ida", starts_on=str(TODAY + timedelta(days=30))))
        self.assertEqual([(entry["person"], entry["state"]) for entry in self.function("compliance")["terms"]], [("tom", "planned"), ("ida", "active")])

    def test_abberufung_laesst_die_funktion_unbesetzt(self):
        with self.assertRaisesRegex(ValueError, "nicht besetzt"):
            store.propose({"kind": "dismissal", "function": "risk", "starts_on": str(TODAY), "content": "Wechsel"}, "ida")
        self.adopt(self.appoint("risk"))
        self.adopt(store.propose({"kind": "dismissal", "function": "risk", "starts_on": str(TODAY), "content": "Wechsel"}, "ida"))
        self.assertEqual([entry["state"] for entry in self.function("risk")["terms"]], ["ended"])

    def test_ungeeignete_personen_werden_abgelehnt(self):
        for function, person, deputy, text in (("audit", "ida", None, "nur die Rolle audit"), ("audit", "rita", "ida", "nur die Rolle audit"), ("risk", "rita", None, "vorbehalten"),
                                               ("data_protection", "lena", None, "Geschäftsleitung"), ("data_protection", "ida", "tom", "Technik"),
                                               ("risk", "niemand", None, "kein aktives Konto"), ("risk", "ida", "ida", "verschieden")):
            with self.subTest(function=function, person=person), self.assertRaisesRegex(ValueError, text):
                self.appoint(function, person, deputy)
        self.assertEqual(self.function("audit")["candidates"], ["rita", "rolf"])

    def test_niemand_stimmt_ueber_sich_selbst_ab(self):
        item = self.appoint("risk", "lena", "max")
        for name in ("lena", "max"):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "eigene Besetzung"):
                store.vote(item["id"], "approved", None, name)

    def test_geaenderte_rolle_verhindert_den_beschluss_und_faellt_spaeter_auf(self):
        item = self.appoint("data_protection")
        auth.set_roles("ida", ["internal", "technical"])
        with self.assertRaisesRegex(ValueError, "Technik"):
            store.vote(item["id"], "approved", None, "lena")
        auth.set_roles("ida", ["internal"])
        store.notify(self.adopt(item)["id"], str(TODAY), None, "ida")
        self.assertEqual((self.function("data_protection")["problems"], self.cases("key-function")), ([], []))
        auth.set_roles("ida", ["internal", "management"])
        self.assertIn("Geschäftsleitung", self.function("data_protection")["problems"][0])
        self.assertEqual([case["title"] for case in self.cases("key-function")], ["Datenschutz"])

    def test_anzeige_bleibt_im_arbeitskorb_bis_sie_eingetragen_ist(self):
        item = self.appoint("audit", "rita", "rolf")
        with self.assertRaisesRegex(ValueError, "nur beschlossene"):
            store.notify(item["id"], str(TODAY), None, "ida")
        self.adopt(item)
        self.assertEqual([(case["due_on"], case["source"]) for case in self.cases("key-function")], [(str(TODAY), "law")])
        with self.assertRaisesRegex(ValueError, "zwischen dem Beschluss und heute"):
            store.notify(item["id"], str(TODAY + timedelta(days=1)), None, "ida")
        self.assertEqual(store.notify(item["id"], str(TODAY), "VA-1", "ida")["notice"]["reference"], "VA-1")
        self.assertEqual(self.cases("key-function"), [])


class AuditRoleTests(GovernanceCase):
    def test_rolle_steht_allein_und_gilt_befristet(self):
        for roles in (["audit", "internal"], ["audit", "admin"]):
            with self.subTest(roles), self.assertRaisesRegex(ValueError, "steht allein"):
                auth.create_user("neu", PASSWORD, roles)
        self.assertEqual(next(item for item in auth.list_users() if item["username"] == "rita")["rights"]["audit"]["state"], "valid")
        self.assertNotIn("rita", auth.staff_names())

    def test_revision_liest_alles_und_schreibt_nichts(self):
        handlers = {name: lambda _: {} for area in auth.AUDIT_AREAS for _, _, name in ROUTES[area]}
        with patch.object(routes, "HANDLERS", handlers):
            for area in auth.AUDIT_AREAS:
                for method, pattern, _ in ROUTES[area]:
                    with self.subTest(f"{method} {area}/{pattern}"):
                        answer = request(f"/api/{area}/{pattern.replace('{}', '1')}", None if method == "GET" else {}, user("rita"))
                        self.assertEqual(answer.status, 200 if method == "GET" else 403)

    def test_revision_kommt_nicht_ins_kundenportal(self):
        self.assertEqual(request("/api/customer/policies", None, user("rita")).status, 403)

    def test_lesen_der_revision_aendert_keine_fachlichen_daten(self):
        request(BASE, None, user("rita"))
        with closing(open_store()) as db:
            tables = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
            count = lambda: {table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in tables}
            before = count()
            for method, pattern, _ in ROUTES["internal"]:
                if method == "GET":
                    request(f"/api/internal/{pattern.replace('{}', '1')}", None, user("rita"))
            self.assertEqual(count(), before)


class InterfaceTests(GovernanceCase):
    def test_nur_die_geschaeftsleitung_stimmt_ab(self):
        created = request(f"{BASE}/resolutions", {"kind": "emergency", "title": "Notfallplan", "content": "Zuständige und Ausweichwege."}, user("ida"))
        number = created.json()["resolution"]["id"]
        self.assertEqual(request(f"{BASE}/resolutions/{number}/vote", {"outcome": "approved"}, user("ida")).status, 403)
        for name, state in (("lena", "open"), ("max", "adopted")):
            self.assertEqual(request(f"{BASE}/resolutions/{number}/vote", {"outcome": "approved"}, user(name)).json()["resolution"]["state"], state)
        self.assertEqual(request(f"{BASE}/resolutions/99/vote", {"outcome": "approved"}, user("lena")).status, 404)
        shown = request(BASE, None, user("ida")).json()
        self.assertEqual((shown["can_decide"], len(shown["functions"]), shown["approvals"]), (False, 5, 2))


if __name__ == "__main__":
    unittest.main()
