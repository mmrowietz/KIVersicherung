"""Mitarbeiterbeteiligung: vollständige Zuordnung der Vorgänge, lesbare Vorschriften, Zählung und Prüfaufträge."""
import dataclasses
import unittest
from unittest.mock import patch

from api_client import USERS, request
from test_pruefauftraege import WORDING, ReviewCase as Case
from backend.database import clock
from backend.modules.law_compliance_reporting.legal import citations, reviews
from backend.processes import review_subjects, staff_duties, staff_reviews, staff_tasks
from backend.processes.event_catalog import event_catalog

STAFF = {"Interne Steuerung", "Technischer Arbeitsplatz", "Kontenverwaltung"}


def events():
    data = event_catalog()
    return {event["code"]: event for group in (*(entry["catalog"]["events"] for entry in data["catalogs"]), data["general"]["events"]) for event in group}


class CatalogTests(unittest.TestCase):
    def test_every_event_triggered_by_staff_belongs_to_one_task_or_follows_a_rule(self):
        known, assigned = events(), [code for task in staff_tasks.TASKS for code in task.events]
        self.assertEqual(len(assigned), len(set(assigned)))
        self.assertFalse(set(assigned) & set(staff_tasks.BY_RULE))
        triggered = {code for code, event in known.items() if STAFF & set(event["triggers"])}
        planned = {code for code in assigned if known[code]["state"] == "planned"}
        self.assertEqual(triggered, set(assigned) - planned | set(staff_tasks.BY_RULE))
        self.assertEqual(len({task.code for task in staff_tasks.TASKS}), len(staff_tasks.TASKS))

    def test_done_means_the_customer_has_an_own_way(self):
        known = events()
        for task in staff_tasks.TASKS:
            self.assertEqual(task.role == "channel", task.verdict == "done", task.code)
            if task.role == "channel":
                for code in task.events:
                    self.assertTrue({"Kundenportal", "Öffentlicher Auftritt"} & set(known[code]["triggers"]), code)

    def test_provisions_are_readable_and_open_questions_are_not_recommended(self):
        for item in (*staff_tasks.TASKS, *staff_tasks.PRINCIPLES):
            found = citations.in_text(item.provisions, staff_tasks.AS_OF)
            self.assertTrue(found and not any(citation.unclear for citation in found), item.title)
            reviews.check_review({"kind": "workflow", "code": "x", "question": staff_reviews.QUESTION, "provisions": item.provisions, "on_date": clock.today()})
        for task in staff_tasks.TASKS:
            if task.recommended:
                self.assertIn(task.verdict, ("automate", "partly"), task.code)
                self.assertNotEqual(task.legal, "open", task.code)

    def test_every_task_names_whether_the_law_requires_a_person(self):
        self.assertEqual(set(staff_duties.BY_TASK), {task.code for task in staff_tasks.TASKS})
        for code, duty in staff_duties.BY_TASK.items():
            if duty.provisions:
                found = citations.in_text(duty.provisions, staff_tasks.AS_OF)
                self.assertTrue(found and not any(item.unclear for item in found), code)
        for kind, provisions in (("required", ""), ("none", ""), ("vielleicht", "§ 1 VVG")):
            with self.assertRaises(ValueError):
                staff_duties.Duty(kind, "Text", provisions)
        shown = {task["code"]: task["duty"] for task in staff_reviews.overview([])["tasks"]}
        self.assertEqual((shown["claim-decision"]["id"], shown["claim-payment"]["id"], shown["death"]["id"]), ("cases", "none", "open"))
        self.assertIn("p37", [item["key"] for item in shown["claim-decision"]["provisions"]])

    def test_incomplete_tasks_are_refused(self):
        for changes in ({"proposal": ""}, {"legal": "sicher"}, {"events": ()}, {"provisions": ""}):
            with self.assertRaises(ValueError):
                dataclasses.replace(staff_tasks.TASKS[0], **changes)

    def test_subjects_hold_the_proposal_but_not_the_preliminary_opinion(self):
        catalog = review_subjects.catalog()
        for task in staff_tasks.TASKS:
            subject = catalog.get(("workflow", staff_reviews.PREFIX + task.code))
            self.assertEqual(subject is not None, task.verdict in ("automate", "partly"), task.code)
            if subject:
                texts = [text for _, _, text in subject.points]
                self.assertEqual(subject.state, "planned")
                self.assertIn(task.proposal, texts)
                self.assertNotIn(task.legal_text, texts)

    def test_every_implemented_event_is_counted_once(self):
        result = staff_reviews.overview([])
        implemented = [event for event in events().values() if event["state"] == "implemented"]
        self.assertEqual(sum(sum(area["counts"].values()) for area in result["areas"]), len(implemented))
        self.assertEqual({task["area"] for task in result["tasks"]} - {area["id"] for area in result["areas"]}, set())


class OrderTests(Case):
    """Die Beispielgesetze enthalten nur § 28 VVG. Die übrigen Vorschriften ersetzt der Test."""
    def staff(self, user=USERS["technical"]):
        answer = request("/api/technical/staff-tasks", user=user)
        return answer.status, answer.json()

    def order(self, body, user=USERS["internal"]):
        answer = request("/api/internal/legal/automation-reviews", body, user)
        return answer.status, answer.json()

    def reviews_of(self):
        return {task["code"]: task["review"] for task in self.staff()[1]["tasks"] if task["review"]}

    def test_overview_is_technical_and_orders_are_internal(self):
        for user in (USERS["customer"], USERS["internal"], None):
            self.assertIn(self.staff(user)[0], (401, 403))
        for user in (USERS["customer"], USERS["technical"], None):
            self.assertIn(self.order({}, user)[0], (401, 403))
        self.assertEqual(request("/api/internal/staff-tasks", user=USERS["internal"]).status, 404)

    def test_reviews_name_the_state_of_every_proposal(self):
        listed = self.send("reviews")[1]["automations"]
        self.assertEqual({item["code"]: item["state"] for item in listed}, {staff_reviews.PREFIX + code: item["state"] for code, item in self.reviews_of().items()})

    def test_missing_provisions_create_nothing(self):
        status, answer = self.order({})
        self.assertEqual(status, 400, answer)
        self.assertIn("nicht im Bestand", str(answer))
        self.assertEqual(self.send("reviews")[1]["reviews"], [])

    def test_orders_once_and_shows_the_released_finding(self):
        tasks = tuple(dataclasses.replace(task, provisions="§ 28 VVG") for task in staff_tasks.TASKS)
        with patch.object(staff_tasks, "TASKS", tasks):
            before = self.reviews_of()
            self.assertEqual({item["state"] for item in before.values()}, {"missing"})
            self.assertEqual(self.order({"x": 1})[0], 400)
            status, answer = self.order({})
            self.assertEqual((status, len(answer["created"])), (200, len(before)))
            self.assertEqual(self.order({})[1], {"created": []})
            number = self.reviews_of()["claim-decision"]["review_id"]
            self.approved(number, point="", provisions=[{"act": "vvg", "key": "p28", "quote": WORDING}])
            self.assertEqual(self.reviews_of()["claim-decision"]["state"], "released")
            self.change(("workflow", staff_reviews.PREFIX + "claim-decision"), points=(("proposal", "Vorschlag", "Andere Grenze"),))
            self.assertEqual((self.reviews_of()["claim-decision"]["state"], self.reviews_of()["claim-decision"]["orderable"]), ("recheck", True))
            self.assertEqual(len(self.order({})[1]["created"]), 1)


if __name__ == "__main__":
    unittest.main()
