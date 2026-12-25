"""Fachlicher Tag kurz nach Mitternacht deutscher Zeit, wenn UTC noch den Vortag nennt."""
import os
import re
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.automation.store import record_policy_event
from backend.database import applications as store
from backend.database import clock
from backend.database.calculation_history import record_calculation
from backend.database.paths import calculations_path, data_dir
from backend.jobs import daily, erasure
from backend.modules.policies import holders
from backend.modules.policies.periods import next_working_day
from backend.modules.products.demo_tariff import calculate_demo

ROOT = Path(__file__).resolve().parents[1]
RISK = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
# Fachlicher Tag und der Zeitpunkt 0:30 Uhr deutscher Zeit an diesem Tag.
WINTER = ("2027-01-01", "2026-12-31T23:30:00.000000+00:00")
SUMMER = ("2027-07-15", "2027-07-14T22:30:00.000000+00:00")
CLOCKS = ("backend.database.clock", "backend.modules.policies.endorsements", "backend.modules.customers.identity",
          "backend.modules.customers.repository", "backend.database.calculation_history", "backend.automation.store")


def after(day, days):
    return str(date.fromisoformat(day) + timedelta(days=days))


@contextmanager
def clock_at(stamp):
    """Stellt die Uhr aller Schreibwege auf einen festen Zeitpunkt."""
    patches = [patch(name + ".utc_now", return_value=stamp) for name in CLOCKS]
    for item in patches:
        item.start()
    try:
        yield
    finally:
        for item in patches:
            item.stop()


class ClockTests(unittest.TestCase):
    def test_day_changes_at_german_midnight(self):
        for stamp, day in (("2026-12-31T22:59:59.999999+00:00", "2026-12-31"), ("2026-12-31T23:00:00+00:00", "2027-01-01"),
                           ("2027-07-14T21:59:59.999999+00:00", "2027-07-14"), ("2027-07-14T22:00:00+00:00", "2027-07-15"),
                           ("2027-07-15T00:30:00+02:00", "2027-07-15"), ("2027-07-14T22:30:00Z", "2027-07-15"), WINTER[::-1], SUMMER[::-1]):
            with self.subTest(stamp=stamp):
                self.assertEqual(clock.business_day(stamp), day)

    def test_day_start_is_the_first_moment_of_the_day(self):
        # Am 28. März und 31. Oktober 2027 wird die Uhr umgestellt.
        for day, start in (("2027-01-01", "2026-12-31T23:00:00.000000+00:00"), ("2027-03-28", "2027-03-27T23:00:00.000000+00:00"),
                           ("2027-03-29", "2027-03-28T22:00:00.000000+00:00"), ("2027-10-31", "2027-10-30T22:00:00.000000+00:00"),
                           ("2027-11-01", "2027-10-31T23:00:00.000000+00:00")):
            with self.subTest(day=day):
                self.assertEqual((clock.day_start(day), clock.business_day(start)), (start, day))

    def test_stamp_without_time_zone_is_refused(self):
        for value in ("2027-01-01T00:30:00", "2027-01-01"):
            with self.assertRaisesRegex(ValueError, "Zeitzone"):
                clock.business_day(value)

    def test_server_time_zone_does_not_matter(self):
        self.addCleanup(time.tzset)
        for zone in ("UTC", "Europe/Berlin", "America/New_York"):
            with patch.dict(os.environ, {"TZ": zone}):
                time.tzset()
                for day, stamp in (WINTER, SUMMER):
                    with self.subTest(zone=zone, day=day), clock_at(stamp):
                        self.assertEqual((clock.today(), clock.day_start(day) < stamp), (day, True))


class SourceTests(unittest.TestCase):
    def test_days_come_from_the_central_functions_only(self):
        """Ausgenommen sind Migrationen für Altbestände und das Entscheidungsdatum aus der EU-Quelle, ein reines Datum."""
        allowed = {("backend/modules/customers/identity.py", 'row["recorded_at"][:10]'),
                   ("backend/jobs/legal_decisions.py", 'row["day"]["value"][:10]')}
        python = re.compile(r"""date\.today\(\)|[\w.\[\]"']+\[:10\]|date\('now'\)|substr\([^()]*_at, 1, 10\)""")
        script = re.compile(r"toLocaleDateString|\.getDate\(\)|_at\.slice\(0, 10\)")
        found = set()
        for folder, suffix, pattern in (("backend", "*.py", python), ("webapp", "*.mjs", script)):
            for path in (ROOT / folder).rglob(suffix):
                name = path.relative_to(ROOT).as_posix()
                if "/migrations/" not in name and name not in ("backend/database/clock.py", "backend/database/temporal.py"):
                    found |= {(name, match) for match in pattern.findall(path.read_text(encoding="utf-8"))}
        self.assertEqual(found - allowed, set())


class MidnightCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        use_empty_store()

    def rows(self, sql, *params):
        with closing(store.open_store()) as db:
            return [dict(row) for row in db.execute(sql, params)]

    def contract(self, start, **customer):
        app = store.submit(RISK, calculate_demo(RISK), start, customer=dict(DEMO_CUSTOMER, **customer))
        return app, store.issue(app["id"])["policy_id"]


class Rules:
    """Dieselben Abläufe um 0:30 Uhr, einmal in der Winterzeit und einmal in der Sommerzeit."""

    def test_records_carry_the_german_day_and_a_utc_stamp(self):
        with clock_at(self.stamp):
            app, _ = self.contract(self.day)
            record_calculation(RISK, calculate_demo(RISK))
            invoice, = self.rows("SELECT number, recorded_at, effective_at FROM invoices")
            customer, = self.rows("SELECT recorded_at, technical_valid_from, business_valid_from FROM customers")
        self.assertEqual(invoice, {"number": f"RE-{self.day[:4]}-000001", "recorded_at": self.stamp, "effective_at": self.day})
        self.assertEqual(customer, {"recorded_at": self.stamp, "technical_valid_from": self.stamp, "business_valid_from": self.day})
        with closing(sqlite3.connect(calculations_path())) as db:
            self.assertEqual(tuple(db.execute("SELECT calculated_at, business_valid_from FROM premium_calculations").fetchone()),
                             (self.stamp, self.day))

    def test_today_is_allowed_and_tomorrow_is_the_future(self):
        with clock_at(self.stamp):
            _, policy = self.contract(self.day)
            store.record_payment(policy, "1.00", self.day, "tester")
            with self.assertRaisesRegex(ValueError, "Zukunft"):
                store.record_payment(policy, "1.00", after(self.day, 1), "tester")
            damage = {"description": "Vase", "location": None, "items": [{"damage_kind": "property_damage", "description": "Vase"}]}
            claim = store.report_claim(policy, {"occurred_on": self.day, **damage}, "tester")
            self.assertEqual(claim["number"], f"SCH-{self.day[:4]}-000001")
            with self.assertRaisesRegex(ValueError, "Zukunft"):
                store.report_claim(policy, {"occurred_on": after(self.day, 1), **damage}, "tester")

    def test_withdrawal_period_starts_and_ends_on_german_days(self):
        with clock_at(self.stamp):
            in_time, _ = self.contract(self.day)
            late, _ = self.contract(self.day, first_name="Berta", email="berta@example.invalid", street="Anderer Weg", last_name="Muster")
            daily.run_deliveries(self.day)
        last = str(next_working_day(date.fromisoformat(after(self.day, 4 + 14))))  # Zugang nach vier Tagen, dann 14 Tage.
        with clock_at(clock.day_start(after(last, 1))):
            self.assertEqual(store.revoke_application(late["id"], reason="customer_request")["outcome"], "rejected")
        with clock_at(clock.day_start(last)):
            self.assertEqual(store.revoke_application(in_time["id"], reason="customer_request")["outcome"], "accepted")

    def test_offer_counts_from_the_german_day(self):
        with clock_at(self.stamp):
            offer = store.create_offer(dict(RISK, birth_date="1990-05-01"), calculate_demo(RISK), after(self.day, 60), channel="internal")
        self.assertEqual(offer["valid_until"], after(self.day, 30))
        with clock_at(clock.day_start(after(self.day, 31))):
            self.assertEqual(store.get_offer(offer["id"])["status"], "expired")

    def test_daily_run_starts_with_the_new_german_day(self):
        with clock_at(self.stamp.replace(self.stamp[11:13], f"{int(self.stamp[11:13]) - 1}")):  # 23:30 Uhr am Vortag.
            self.assertEqual(clock.today(), after(self.day, -1))
            self.assertTrue(daily.run_if_due())
            self.assertIsNone(daily.run_if_due())
        with clock_at(self.stamp):
            self.assertTrue(daily.run_if_due())
            self.assertIsNone(daily.run_if_due())
        self.assertEqual({row["effective_at"] for row in self.rows("SELECT effective_at FROM job_runs")}, {after(self.day, -1), self.day})

    def test_retention_counts_german_days(self):
        with clock_at(self.stamp):
            record_calculation(RISK, calculate_demo(RISK))
        folder = data_dir() / "backups"
        folder.mkdir()
        (folder / "alt.db").write_bytes(b"x")
        moment = datetime.fromisoformat(self.stamp).timestamp()
        os.utime(folder / "alt.db", (moment, moment))
        for days, expected in ((90, 0), (91, 2)):  # Gelöscht wird, was vor dem Stichtag heute minus 90 Tage entstand.
            with self.subTest(days=days), clock_at(after(self.day, days) + "T10:00:00.000000+00:00"):
                self.assertEqual(erasure.preview("chefin")["items"], expected)

    def test_external_event_keeps_its_german_day(self):
        for name, occurred, day in (("e1", self.stamp, self.day), ("e2", "2026-05-05", "2026-05-05"), ("e3", "unklar", self.day)):
            with clock_at(self.stamp):
                record_policy_event(name, "extern", {"status": "x"}, "Sonstiges", "import", occurred)
            event, = self.rows("SELECT e.business_valid_from AS event, s.business_valid_from AS snapshot, o.business_valid_from AS outbox "
                               "FROM domain_events e JOIN policy_snapshots s ON s.id = e.snapshot_id JOIN event_outbox o ON o.event_id = e.id "
                               "WHERE e.id = ?", name)
            self.assertEqual(event, {"event": day, "snapshot": self.day, "outbox": day})

    def test_records_after_midnight_belong_to_the_new_holder(self):
        with clock_at(clock.day_start(after(self.day, -20))):
            _, policy = self.contract(after(self.day, -20))
            changed = store.change_holder(policy, self.day, family="Single", children=0, reason="Umzug", actor="tester",
                                          birth_date="1980-05-05", create_new=True,
                                          customer=dict(DEMO_CUSTOMER, first_name="Berta", last_name="Muster",
                                                        email="berta@example.invalid"))
        with closing(store.open_store()) as db:
            spans = holders.owners_when_recorded(db, policy)
        self.assertEqual((spans[-1]["customer_id"], spans[-1]["from"]), (changed["customer_id"], clock.day_start(self.day)))
        self.assertLess(spans[-1]["from"], self.stamp)


class WinterTests(Rules, MidnightCase):
    day, stamp = WINTER


class SummerTests(Rules, MidnightCase):
    day, stamp = SUMMER


if __name__ == "__main__":
    unittest.main()
