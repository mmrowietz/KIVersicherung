"""Geschlüsselte Änderungen: Jede Bewegung und jede Zeitscheibe nennt ihren Anlass."""
import sqlite3
import unittest
from contextlib import closing
from datetime import date, timedelta

from api_client import USERS, request
from test_todesfall import CONTACT, DeathCase, ago
from backend.database import applications as store
from backend.database import consequences
from backend.database.migrations import v013_death_reports, v026_change_types
from backend.modules.policies import change_types
from backend.modules.products.line_events import PRIVATE_LIABILITY_EVENTS

DAY = timedelta(days=1)
KEYED = v026_change_types.KEYED


class ChangeTypeCase(DeathCase):
    def codes(self, table="policy_versions"):
        return [row["change_code"] for row in self.rows(f"SELECT change_code FROM {table} ORDER BY rowid")]

    def slices(self):
        """Zeitscheiben nach heutigem Wissen mit dem Anlass ihrer Entstehung."""
        return [(i["snapshot"]["status"], i["business_valid_from"], i["business_valid_to"], i["change_code"])
                for i in store.policy_intervals(self.pid) if i["technical_valid_to"] is None]

    def opened(self, code):
        return [i for i in store.policy_intervals(self.pid) if i["change_code"] == code]


class CatalogTests(ChangeTypeCase):
    def test_database_and_code_hold_the_same_keys(self):
        rows = [tuple(row.values()) for row in self.rows("SELECT code, label, category FROM change_types ORDER BY rowid")]
        self.assertEqual(rows, [(t.code, t.label, t.category) for t in change_types.CHANGE_TYPES])
        self.assertLessEqual({t.category for t in change_types.CHANGE_TYPES}, set(change_types.CATEGORIES))

    def test_every_event_that_moves_a_contract_has_a_key(self):
        self.assertLessEqual(change_types.MOVING_CONSEQUENCES, set(consequences.HANDLERS))
        moving = {event.code: event.label for event in PRIVATE_LIABILITY_EVENTS.events
                  if change_types.MOVING_CONSEQUENCES & set(event.consequences)}
        self.assertEqual({code: change_types.LABELS.get(code) for code in moving}, moving)
        self.assertLessEqual(set(change_types.BY_KIND.values()), set(change_types.LABELS))

    def test_key_is_required_known_and_final(self):
        store.change_policy(self.pid, {"children": 1}, self.day(130), "Geburt")
        with closing(store.open_store()) as db:
            for table in KEYED:
                columns = [r[1] for r in db.execute(f"PRAGMA table_info({table})") if r[1] not in ("id", "change_code")]
                names, key = ", ".join(columns), "'neu', " if table == "policy_changes" else ""
                insert = f"INSERT INTO {table} ({'id, ' if key else ''}{names}, change_code) SELECT {key}{names}, ? FROM {table} LIMIT 1"
                for code in (None, "unbekannt"):
                    with self.subTest(table=table, code=code), self.assertRaises(sqlite3.IntegrityError):
                        db.execute(insert, (code,))
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(f"UPDATE {table} SET change_code = 'address_change'")


class MovementTests(ChangeTypeCase):
    def test_a_change_splits_the_time_slices(self):
        self.assertEqual(self.slices(), [("active", self.day(0), None, "contract_issue")])
        store.change_policy(self.pid, {"children": 1}, self.day(130), "Geburt")
        self.assertEqual(self.slices(), [("active", self.day(0), self.day(130), "household_change"),
                                         ("active", self.day(130), None, "household_change")])
        closed, = [i for i in store.policy_intervals(self.pid) if i["technical_valid_to"]]
        self.assertEqual((closed["change_code"], closed["business_valid_to"]), ("contract_issue", None))
        self.assertEqual({i["technical_valid_from"] for i in self.opened("household_change")}, {closed["technical_valid_to"]})

    def test_cancellation_and_its_withdrawal(self):
        store.change_policy(self.pid, {"children": 1}, self.day(200), "Geburt")
        store.cancel(self.pid, self.day(150), reason="customer_request")
        self.assertEqual(self.slices()[-1][3], "customer_cancellation")
        # Die geplante Änderung entfällt durch die Kündigung, das ist ihr Anlass.
        cancelled = self.codes()
        self.assertEqual((cancelled[:2], set(cancelled[2:])), (["contract_issue", "household_change"], {"customer_cancellation"}))
        lapsed = self.rows("SELECT change_code FROM policy_versions WHERE operation = 'withdraw'")
        self.assertEqual(lapsed, [{"change_code": "customer_cancellation"}])
        store.withdraw_cancellation(self.pid)
        self.assertEqual(set(self.codes()[len(cancelled):]), {"cancellation_withdrawal"})
        self.assertEqual([s[0] for s in self.slices()], ["active", "active"])

    def test_death_is_a_change_like_any_other(self):
        self.report()
        self.assertEqual(self.slices(), [("active", self.day(0), ago(9), "policyholder_death"),
                                         ("cancelled", ago(9), None, "policyholder_death")])
        self.retract()
        self.assertEqual(self.slices(), [("active", self.day(0), None, "policyholder_death_retraction")])
        cases = self.rows("SELECT id, change_code, customer_id, reverses_id, effective_at FROM change_cases ORDER BY id")
        self.assertEqual([(c["change_code"], c["customer_id"], c["reverses_id"], c["effective_at"]) for c in cases],
                         [("policyholder_death", self.ada, None, ago(10)),
                          ("policyholder_death_retraction", self.ada, cases[0]["id"], ago(0))])
        self.assertEqual({row["effect"] for row in self.rows("SELECT effect FROM change_effects")},
                         {"ended", "dunning", "mandate", "portal"})
        self.assertEqual(self.rows("SELECT name FROM sqlite_master WHERE name LIKE 'customer_death%'"), [])

    def test_continuation_differs_from_an_ordinary_transfer(self):
        self.continue_with()
        self.assertEqual(self.rows("SELECT kind, change_code FROM policy_changes"),
                         [{"kind": "holder", "change_code": "policyholder_death_continuation"}])
        self.assertEqual(self.slices()[-1][1::2], (ago(0), "policyholder_death_continuation"))

    def test_new_holder_does_not_learn_the_reason(self):
        berta = self.continue_with()
        for rows in (store.policy_intervals(self.pid, customer_id=berta), store.policy_history(self.pid, customer_id=berta),
                     store.policy_changes(self.pid, customer_id=berta)["changes"],
                     [store.policy_at(self.pid, ago(0), customer_id=berta)]):
            self.assertTrue(rows)
            self.assertFalse([row for row in rows if "change_code" in row or "change_label" in row])
        self.assertNotIn("policyholder_death", str(store.disclose(berta, "Anfrage", "tester")["tables"]))

    def test_internal_views_show_the_label(self):
        store.change_policy(self.pid, {"children": 1}, self.day(130), "Geburt")
        for part, key in (("intervals", "intervals"), ("history", "versions")):
            rows = request(f"/api/internal/policies/{self.pid}/{part}", user=USERS["internal"]).json()[key]
            self.assertEqual(rows[-1]["change_label"], "Änderung von Familienstand oder Kindern")


class MigrationTests(ChangeTypeCase):
    def story(self):
        store.change_policy(self.pid, {"children": 1}, self.day(130), "Geburt")
        store.cancel(self.pid, self.day(150), reason="customer_request")
        store.withdraw_cancellation(self.pid)
        self.continue_with()
        self.retract()
        self.report()

    def test_known_changes_receive_their_key(self):
        self.story()
        before = {table: self.codes(table) for table in KEYED}
        self.assertEqual(len(set(before["policy_versions"])), 7)
        with closing(store.open_store()) as db, db:
            for table in KEYED:
                db.execute(f"DROP TRIGGER {table}_keeps_change_code")
                db.execute(f"UPDATE {table} SET change_code = NULL")
            v026_change_types.apply(db)
        self.assertEqual({table: self.codes(table) for table in KEYED}, before)

    def test_death_tables_move_without_loss(self):
        self.story()
        reports, state = store.death_reports(self.ada), self.state()
        contact = ", ".join("contact_" + name for name in CONTACT)
        with closing(store.open_store()) as db, db:
            v013_death_reports.apply(db)
            db.executescript(f"""
                INSERT INTO customer_death_reports (id, customer_id, date_of_death, evidence, {contact}, recorded_by, recorded_at, effective_at)
                    SELECT id, customer_id, effective_at, reason, {contact}, recorded_by, recorded_at, effective_at
                    FROM change_cases WHERE reverses_id IS NULL;
                INSERT INTO customer_death_retractions (report_id, reason, recorded_by, recorded_at, effective_at)
                    SELECT reverses_id, reason, recorded_by, recorded_at, effective_at FROM change_cases WHERE reverses_id IS NOT NULL;
                INSERT INTO customer_death_contracts
                    (report_id, policy_id, outcome, ruleset, previous_version_id, change_id, recorded_at, effective_at)
                    SELECT case_id, policy_id, effect, ruleset, previous_version_id, change_id, recorded_at, effective_at
                    FROM change_effects WHERE ruleset IS NOT NULL ORDER BY id;
                INSERT INTO customer_death_measures (report_id, measure, policy_id, recorded_at, effective_at)
                    SELECT case_id, effect, policy_id, recorded_at, effective_at FROM change_effects WHERE ruleset IS NULL ORDER BY id;
                DELETE FROM change_effects; DELETE FROM change_cases WHERE reverses_id IS NOT NULL; DELETE FROM change_cases;
            """)
            v026_change_types.apply(db)
        self.assertEqual((store.death_reports(self.ada), self.state()), (reports, state))
        self.assertTrue(store.portal_locked(self.ada))
        self.retract()
        self.assertEqual(self.slices()[-1][0], "active")

    def test_unknown_reason_is_not_guessed(self):
        code = v026_change_types._cancellation_code
        self.assertEqual([code(s) for s in ({}, {"cancelled_by": "insurer", "cancellation_reason_code": "payment_default"},
                                            {"cancelled_by": "insurer"}, {"cancelled_by": "death", "erased": True})],
                         ["customer_cancellation", "payment_default", "legacy_change", "policyholder_death"])


if __name__ == "__main__":
    unittest.main()
