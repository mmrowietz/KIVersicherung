"""Prüfungen von Vertragsänderungen in einer Tabelle: Regeln je Art, Unveränderlichkeit und Übernahme des Bestands."""
import sqlite3
import unittest
from contextlib import closing
from uuid import uuid4

from holder_case import BERTA, HolderCase
from test_todesfall import DeathCase, ago
from backend.database import applications as store
from backend.database.migrations import (runner, v001_baseline, v009_insurer_termination, v012_policy_holders, v015_renewals,
                                         v016_tariff_changes, v017_premium_adjustments, v027_change_reviews,
                                         v030_customer_termination, v044_statutory_rights, v063_disclosure)
from backend.database.paths import contracts_path
from backend.modules.policies import change_reviews

AT = "2026-03-{:02}T08:00:00.123456+00:00"
TABLES = {"policy_holder_requests": change_reviews.HOLDER, "policy_tariff_requests": change_reviews.TARIFF,
          "policy_renewals": change_reviews.RENEWAL, "policy_premium_adjustments": change_reviews.ADJUSTMENT,
          "termination_requests": change_reviews.TERMINATION}
RULES = {rule.name: rule for rule in v027_change_reviews.RULES}


class ReviewCase(HolderCase):
    """Ein Bestand auf v26 mit angenommenen und abgelehnten Prüfungen jeder Art."""
    begins_in = -100

    def setUp(self):
        super().setUp()
        with closing(store.open_store()) as db:
            self.downgrade(db)
            self.fill(db)
            db.commit()

    def downgrade(self, db):
        db.execute("DROP TABLE termination_proposal_decisions")
        db.execute("DROP TABLE change_reviews")
        for migration in (v001_baseline, v009_insurer_termination, v012_policy_holders, v015_renewals, v016_tariff_changes,
                          v017_premium_adjustments):
            migration.apply(db)
        db.execute("PRAGMA user_version = 26")

    def add(self, db, table, **values):
        db.execute(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join('?' for _ in values)})", tuple(values.values()))

    def change(self, db, kind, code, **values):
        self.add(db, "policy_changes", id=code, policy_id=self.pid, kind=kind, change_code=code, recorded_at=AT.format(1),
                 effective_at="2026-04-01", reason="Test", **values)
        return code

    def fill(self, db):
        db.execute(self.copy_customer(db), (self.ada,))
        checked = dict(decision_reason="Geprüft", ruleset="regel-v1", effective_at="2026-04-01")
        holder = dict(checked, policy_id=self.pid, previous_customer_id=self.ada, customer_id="berta", details='{"b": [1], "ä": null}',
                      recorded_by="tester")
        transfer = self.change(db, "holder", "policyholder_change", customer_id="berta")
        heir = self.change(db, "holder", "policyholder_death_continuation", customer_id="berta")
        # Die Nummern haben Lücken und überschneiden sich zwischen den Tabellen.
        for number, outcome, change, reason in ((2, "rejected", None, "Umzug"), (5, "accepted", transfer, "Trennung"),
                                                (6, "rejected", None, "Fortführung nach Todesfall"),
                                                (90, "accepted", heir, "gelöscht")):
            self.add(db, "policy_holder_requests", id=number, outcome=outcome, change_id=change, reason=reason,
                     recorded_at=AT.format(9), **holder)
        tariff = dict(checked, policy_id=self.pid, customer_id=self.ada, product_id="privathaftpflicht", previous_version="demo-2",
                      tariff_version="demo-3", previous_premium="70.10", currency="EUR", acceptance_ruleset="annahme-v1", details="{}",
                      recorded_by="tester")
        for number, outcome, change, premium, reason in (
                (2, "accepted", self.change(db, "tariff", "tariff_change", tariff_version="demo-3"), "80.00", None),
                (3, "rejected", None, None, "Wunsch"), (4, "rejected", None, "81.00", None)):
            self.add(db, "policy_tariff_requests", id=number, outcome=outcome, change_id=change, premium=premium, reason=reason,
                     recorded_at=AT.format(number), **tariff)
        renewal = dict(checked, policy_id=self.pid, customer_id=self.ada, acceptance_ruleset="annahme-v1", details='{"checks": []}')
        change = self.change(db, "renewal", "contract_renewal", renewed_until="2027-04-01")
        self.add(db, "policy_renewals", id=1, outcome="rejected", recorded_at=AT.format(3), **renewal)
        self.add(db, "policy_renewals", id=2, outcome="renewed", change_id=change, renewed_until="2027-04-01",
                 recorded_at=AT.format(4), **renewal)
        for number in (1, 2, 3):
            self.add(db, "premium_adjustments", id=number, product_id="privathaftpflicht", product_version="demo-2", percent="5",
                     ruleset="regel-v1", reason="Test", recorded_by="a", recorded_at=AT.format(1), effective_at="2026-04-01")
        for person in ("b", "c"):
            self.add(db, "premium_adjustment_approvals", adjustment_id=1, recorded_by=person, recorded_at=AT.format(2), effective_at="2026-03-02")
        self.add(db, "premium_adjustment_decisions", adjustment_id=1, outcome="approved", recorded_by="b", recorded_at=AT.format(2),
                 effective_at="2026-03-02")
        adjustment = dict(checked, policy_id=self.pid, customer_id=self.ada)
        self.add(db, "policy_premium_adjustments", id=1, adjustment_id=1, outcome="adjusted", previous_premium="70.10",
                 premium="73.61", currency="EUR", terminable_until="2026-04-30", recorded_at=AT.format(5),
                 change_id=self.change(db, "adjustment", "premium_adjustment", adjustment_id=1), **adjustment)
        self.add(db, "policy_premium_adjustments", id=2, adjustment_id=2, outcome="skipped", recorded_at=AT.format(6), **adjustment)
        ending = dict(application_id=self.app, effective_at="2026-04-01", deadline="2026-03-01", ruleset="regel-v1", reason="Geprüft",
                      request_reason="Kundenwunsch")
        catalogs = dict(reason_catalog_version="g1", line_reason_catalog_version="s1")
        for kind, code, outcome, extra in (
                ("cancellation", None, "accepted", {}), ("cancellation", "customer_request", "rejected", catalogs),
                ("cancellation", "special_cancellation", "accepted", catalogs), ("application_withdrawal", None, "rejected", {}),
                ("application_withdrawal", "customer_request", "accepted", dict(catalogs, policy_id=None)),
                *(("insurer_cancellation", code, "accepted", dict(catalogs, recorded_by="tester"))
                  for code in ("payment_default", "insurer_ordinary", "insurer_after_claim"))):
            self.add(db, "termination_requests", id=str(uuid4()), kind=kind, reason_code=code, outcome=outcome,
                     **{"recorded_at": AT.format(7), "policy_id": self.pid, **ending, **extra})
        self.approve(db)

    def copy_customer(self, db):
        columns = [row[1] for row in db.execute("PRAGMA table_info(customers)")]
        values = [{"id": "'berta'", "identity_key": "'berta'"}.get(name, name) for name in columns]
        return f"INSERT INTO customers ({', '.join(columns)}) SELECT {', '.join(values)} FROM customers WHERE id = ?"

    def approve(self, db):
        """Freigegebener Kündigungsvorschlag, der auf eine Prüfung verweist."""
        request_id = db.execute("SELECT id FROM termination_requests WHERE reason_code = 'payment_default'").fetchone()[0]
        db.commit()
        db.execute("PRAGMA foreign_keys = OFF")  # Ein Mahnverfahren ist hier nicht nötig.
        self.add(db, "termination_proposals", id=4, policy_id=self.pid, case_id=1, event_code="payment_default", ruleset="r",
                 recorded_at=AT.format(6), effective_at="2026-03-06")
        self.add(db, "termination_proposal_decisions", id=7, proposal_id=4, outcome="approved", request_id=request_id,
                 recorded_by="tester", recorded_at=AT.format(7), effective_at="2026-03-07")

    def old_rows(self, *tables):
        """Liest ohne Migration."""
        with closing(sqlite3.connect(contracts_path())) as db:
            db.row_factory = sqlite3.Row
            return {table: [dict(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid")] for table in tables}


class MigrationTests(ReviewCase):
    def test_every_row_of_every_table_is_taken_over(self):
        before = self.old_rows(*TABLES, "termination_proposal_decisions")
        self.assertEqual([len(before[table]) for table in TABLES], [4, 3, 2, 2, 8])
        for table, kind in TABLES.items():
            with self.subTest(table=table):
                after = self.rows(f"SELECT {kind.columns} FROM change_reviews WHERE {kind.condition} ORDER BY rowid")
                self.assertEqual(after, before[table])
                self.assertEqual([list(row) for row in after], [list(row) for row in before[table]])  # auch die Reihenfolge
        self.assertEqual(self.rows("SELECT COUNT(*) AS n FROM change_reviews"), [{"n": 19}])
        self.assertEqual(self.rows("SELECT * FROM termination_proposal_decisions"), before["termination_proposal_decisions"])
        names = {row["name"] for row in self.rows("SELECT name FROM sqlite_master WHERE type = 'table'")}
        self.assertFalse(names & {*TABLES, "termination_proposal_decisions_new"})
        with closing(store.open_store()) as db:
            self.assertEqual(runner.version(db), runner.LATEST)
            self.assertEqual({row[0] for row in db.execute("PRAGMA foreign_key_check")}, {"termination_proposals"})  # siehe approve
            self.assertIn(("change_reviews", "request_id", "request_id"),
                          {tuple(row)[2:5] for row in db.execute("PRAGMA foreign_key_list(termination_proposal_decisions)")})

    def test_every_row_receives_the_key_of_its_change(self):
        codes = [row["change_code"] for row in self.rows("SELECT change_code FROM change_reviews ORDER BY id")]
        self.assertEqual(codes, [
            "policyholder_change", "policyholder_change", "policyholder_death_continuation", "policyholder_death_continuation",
            *["tariff_change"] * 3, *["contract_renewal"] * 2, *["premium_adjustment"] * 2,
            "customer_cancellation", "customer_cancellation", "special_cancellation", "application_withdrawal",
            "application_withdrawal", "payment_default", "insurer_ordinary", "insurer_after_claim"])

    def test_new_numbers_stay_above_the_former_ones(self):
        self.assertGreater(self.rows("SELECT MIN(id) AS n FROM change_reviews")[0]["n"], 90)
        with closing(store.open_store()) as db, db:
            change_reviews.record(db, "contract_renewal", "rejected", "Neu", "regel-v2", AT.format(20), "2027-04-01", details={},
                                  policy_id=self.pid, customer_id=self.ada, acceptance_ruleset="annahme-v1")
        numbers = [row["id"] for row in self.rows(f"SELECT id FROM {change_reviews.RENEWAL.rows} ORDER BY id")]
        self.assertEqual((numbers[:2], len(set(numbers))), ([1, 2], 3))
        self.assertGreater(numbers[2], 90)

    def test_unknown_kind_stops_the_migration_without_changes(self):
        with closing(sqlite3.connect(contracts_path())) as db, db:
            db.execute("UPDATE termination_requests SET kind = 'unbekannt' WHERE reason_code = 'insurer_ordinary'")
        everything = (*TABLES, "termination_proposal_decisions", "sqlite_master")
        before = self.old_rows(*everything)
        with self.assertRaises(sqlite3.IntegrityError):
            store.open_store()
        self.assertEqual(self.old_rows(*everything), before)
        with closing(sqlite3.connect(contracts_path())) as db:
            self.assertEqual(runner.version(db), 26)

    def test_repeated_migration_keeps_the_reviews(self):
        before = self.rows("SELECT * FROM change_reviews ORDER BY id")
        for version in (26, 8):
            with closing(store.open_store()) as db, db:
                db.execute(f"PRAGMA user_version = {version}")
            self.assertEqual(self.rows("SELECT * FROM change_reviews ORDER BY id"), before)


class RuleTests(ReviewCase):
    def insert(self, db, row, **values):
        values = {name: value for name, value in {**row, **values}.items() if name not in ("id", "former_id")}
        db.execute("SAVEPOINT versuch")
        try:
            self.add(db, "change_reviews", **values)
        finally:
            db.execute("ROLLBACK TO versuch")
            db.execute("RELEASE versuch")

    def samples(self, db):
        """Je Art eine abgelehnte Zeile, die sich erneut einfügen lässt."""
        for rule in RULES.values():
            row = dict(db.execute(f"""SELECT * FROM change_reviews WHERE outcome = ? AND change_code IN
                ({', '.join('?' for _ in rule.codes)}) ORDER BY id LIMIT 1""", (rule.refused, *rule.codes)).fetchone())
            if rule.name == "termination":
                row["request_id"] = "neu"
            if rule.name == "adjustment":
                row["adjustment_id"] = 3
            yield rule, row

    def test_code_and_migration_know_the_same_types(self):
        later = {v030_customer_termination.ADDED, v030_customer_termination.REVERSAL, v044_statutory_rights.ADDED, *v063_disclosure.TERMINATIONS}
        self.assertEqual({tuple(code for code in kind.codes if code not in later) for kind in change_reviews.TYPES},
                         {rule.codes for rule in RULES.values()})
        self.assertLessEqual(later, set(change_reviews.TERMINATION.codes))
        known = {row["code"] for row in self.rows("SELECT code FROM change_types")}
        self.assertLessEqual({code for rule in RULES.values() for code in rule.codes}, known)

    def test_each_type_needs_its_own_values_and_no_others(self):
        with closing(store.open_store()) as db:
            for rule, row in self.samples(db):
                self.insert(db, row)  # Ohne Änderung zulässig.
                own = {*rule.required, *rule.when_done, *rule.needed_when_done, *rule.only_when_done, *rule.optional}
                wrong = [{name: None} for name in rule.required]
                wrong += [{name: 1} for name in (*v027_change_reviews.SPECIFIC, *v027_change_reviews.ERASABLE) if name not in own]
                wrong += [{name: "2027-01-01"} for name in (*rule.when_done, *rule.only_when_done)]
                wrong += [{"outcome": value} for value in (rule.done if rule.when_done else "offen", "unbekannt", None)]
                wrong += [{"change_code": value} for value in ("address_change", "unbekannt", None)]
                wrong += [{name: None} for name in ("decision_reason", "ruleset", "recorded_at", "effective_at")]
                for values in wrong:
                    with self.subTest(type=rule.name, values=values), self.assertRaises(sqlite3.IntegrityError):
                        self.insert(db, row, **values)

    def test_a_done_change_has_exactly_one_matching_review(self):
        with closing(store.open_store()) as db:
            row = dict(db.execute("SELECT * FROM change_reviews WHERE change_id = 'contract_renewal'").fetchone())
            with self.assertRaisesRegex(sqlite3.IntegrityError, "UNIQUE"):
                self.insert(db, row)
            for change in ("tariff_change", "unbekannt"):
                with self.subTest(change=change), self.assertRaisesRegex(sqlite3.IntegrityError, "its own change"):
                    self.insert(db, row, change_id=change)
            skipped = dict(db.execute("SELECT * FROM change_reviews WHERE outcome = 'skipped'").fetchone())
            with self.assertRaisesRegex(sqlite3.IntegrityError, "UNIQUE"):
                self.insert(db, skipped)

    def test_reviews_are_final_except_for_erasure(self):
        with closing(store.open_store()) as db:
            columns = [row[1] for row in db.execute("PRAGMA table_info(change_reviews)")]
            for column in columns:
                with self.subTest(column=column), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(f"UPDATE change_reviews SET {column} = 'x'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM change_reviews")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE change_reviews SET reason = NULL")
            db.execute("UPDATE change_reviews SET reason = 'gelöscht' WHERE reason IS NOT NULL")
            db.execute("UPDATE change_reviews SET recorded_by = 'gelöschtes Konto' WHERE recorded_by = 'tester'")


class RecordingTests(DeathCase):
    def codes(self):
        return [(row["change_code"], row["outcome"]) for row in self.rows("SELECT change_code, outcome FROM change_reviews ORDER BY id")]

    def test_transfer_and_continuation_have_different_keys(self):
        self.continue_with()
        self.retract()
        store.change_holder(self.pid, ago(0), "Single", 0, "Verkauf", "tester", customer=dict(BERTA, first_name="Clara"),
                            create_new=True, birth_date="1980-05-05")
        self.assertEqual(self.codes(), [("policyholder_death_continuation", "accepted"), ("policyholder_change", "accepted")])

    def test_rejected_continuation_keeps_its_key(self):
        with self.assertRaises(ValueError):
            self.continue_with(birth_date="2015-05-05")
        self.assertEqual(self.codes(), [("policyholder_death_continuation", "rejected")])

    def test_disclosure_names_the_sections_as_before_and_no_key(self):
        store.cancel(self.pid, self.day(300), reason="customer_request")
        store.withdraw_cancellation(self.pid)
        berta = self.continue_with()
        for customer, sections in ((self.ada, {"policy_holder_requests", "termination_requests"}), (berta, {"policy_holder_requests"})):
            tables = {t["name"]: t["records"] for t in store.disclose(customer, "Anfrage", "tester")["tables"]}
            self.assertEqual({name for name in tables if name in TABLES or name == "change_reviews"}, sections)
            self.assertFalse([row for name in sections for row in tables[name] if "change_code" in row or "former_id" in row])


if __name__ == "__main__":
    unittest.main()
