import json
import os
import tempfile
import unittest
from contextlib import closing
from unittest.mock import patch

from backend.database import privacy_record_store as store
from backend.database.paths import contracts_path
from backend.database.specifications.areas import AREAS
from backend.database.store import open_store
from backend.modules.oversight import journal as oversight_journal
from backend.modules.customers.privacy import inventory
from backend.modules.data_protection import activities, gate, journal, records
from backend.modules.governance.register import MISSING
from backend.processes import general_events

ACTIVE = {activity.area: activity for activity in activities.ACTIVITIES}


class CompletenessTests(unittest.TestCase):
    def test_every_area_is_an_activity_or_has_a_reason(self):
        self.assertEqual({area.id for area in AREAS}, set(ACTIVE) | set(activities.WITHOUT_PERSON))
        self.assertFalse(set(ACTIVE) & set(activities.WITHOUT_PERSON))

    def test_every_event_category_belongs_to_an_activity(self):
        named = {category for activity in activities.ACTIVITIES for category in activity.categories} | activities.WITHOUT_PERSON_CATEGORIES
        self.assertEqual({event.describe()["category"] for event in general_events.EVENTS} - named, set())

    def test_every_personal_table_of_the_contract_database_is_in_the_register(self):
        listed = {table for item in records.register([]) for table in item["tables"]}
        self.assertEqual({table.name for table in inventory.TABLES if table.personal} - listed, set())

    def test_every_activity_names_period_and_provision(self):
        for item in activities.ACTIVITIES:
            with self.subTest(item.area):
                self.assertTrue(item.purpose and item.basis and item.persons and item.recipients and item.retention and item.provision)

    def test_the_draft_names_every_deciding_process_and_has_gaps(self):
        draft = records.assessment_draft()
        self.assertTrue(all(process.code in draft for process in records.deciding()))
        self.assertIn(MISSING, draft)


class RecordCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        environ = patch.dict(os.environ, KIV_DATA_DIR=temp.name)
        environ.start()
        self.addCleanup(temp.cleanup)
        self.addCleanup(environ.stop)

    def text(self):
        return records.assessment_draft().replace(MISSING, "Beurteilt.")

    def officer(self, name="dora"):
        return patch.object(store.governance, "holder", return_value=name)

    def confirm(self, document):
        for person in ("erik", "frida"):
            store.governance_store.vote(self.resolution, "approved", None, person)


class RecordTests(RecordCase):
    def test_gaps_are_refused(self):
        with self.assertRaisesRegex(ValueError, "fehlen noch"):
            store.save({"subject": "assessment", "content": records.assessment_draft()}, "max")

    def test_confirmation_needs_advice_and_two_leaders(self):
        document = store.save({"subject": "assessment", "content": self.text()}, "max")
        with self.assertRaisesRegex(ValueError, "Rat"):
            store.submit(document["id"], "max")
        with self.officer(), self.assertRaisesRegex(ValueError, "bestellte Person"):
            store.advise(document["id"], "Passt.", "max")
        with self.officer():
            store.advise(document["id"], "Passt.", "dora")
        self.resolution = store.submit(document["id"], "max")["id"]
        store.governance_store.vote(self.resolution, "approved", None, "erik")
        self.assertFalse(store.overview("max")["documents"][0]["confirmed"])
        store.governance_store.vote(self.resolution, "approved", None, "frida")
        self.assertTrue(store.overview("max")["documents"][0]["confirmed"])

    def test_a_confirmed_register_is_compared_with_the_current_one(self):
        with self.officer():
            document = store.save({"subject": "register"}, "max")
            store.advise(document["id"], "Passt.", "dora")
            self.resolution = store.submit(document["id"], "max")["id"]
            self.confirm(document)
            self.assertTrue(store.overview("max")["register_current"])
            with patch.object(records, "MEASURES", ("Neu",)), closing(open_store()) as db:
                self.assertIn("register-changed", [key for key, _ in store.problems(db)])

    def test_records_are_final(self):
        store.save({"subject": "register"}, "max")
        with closing(open_store()) as db:
            for statement in ("UPDATE privacy_documents SET content = 'x'", "DELETE FROM privacy_documents"):
                with self.subTest(statement), self.assertRaisesRegex(Exception, "final"):
                    db.execute(statement)


class NewInstallationTests(RecordCase):
    def test_deciding_processes_wait_for_the_assessment_in_new_installations_only(self):
        with closing(open_store()) as db:
            self.assertFalse(gate.blocked(db, "dunning", True))
        contracts_path().unlink()
        store.mark_new_installation()
        with closing(open_store()) as db:
            self.assertTrue(gate.blocked(db, "dunning", True))
            self.assertFalse(gate.blocked(db, "document-delivery", False))
            self.assertEqual(oversight_journal.standing(db, "dunning", "x"), "unassessed")
        document = store.save({"subject": "assessment", "content": self.text()}, "max")
        with self.officer():
            store.advise(document["id"], "Passt.", "dora")
        self.resolution = store.submit(document["id"], "max")["id"]
        self.confirm(document)
        with closing(open_store()) as db:
            self.assertFalse(gate.blocked(db, "dunning", True))

    def test_an_existing_database_is_not_marked(self):
        with closing(open_store()):
            pass
        store.mark_new_installation()
        with closing(open_store()) as db:
            self.assertFalse(gate.required(db))


if __name__ == "__main__":
    unittest.main()
