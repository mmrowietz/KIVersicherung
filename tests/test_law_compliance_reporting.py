import unittest

from backend.modules.law_compliance_reporting.assessment import RULES, RULESET_ID, assess


class AssessmentTests(unittest.TestCase):
    def test_creates_preliminary_report_with_missing_and_unknown_findings(self):
        report = assess({
            "process": "Beispielprozess",
            "jurisdiction": "Beispielrechtsraum",
            "answers": {
                "description": {"status": "yes", "reference": "Beispieldokument"},
                "responsibility": {"status": "no"},
            },
        })
        self.assertEqual(report["ruleset"], RULESET_ID)
        self.assertEqual(report["assessment"], "professional_review_required")
        self.assertEqual([item["result"] for item in report["findings"]], ["documented", "missing", "unknown"])
        self.assertEqual(len(report["findings"]), len(RULES))

    def test_rejects_missing_process_or_jurisdiction(self):
        for payload in ({}, {"process": "Beispiel"}, {"process": "", "jurisdiction": "Beispiel"}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                assess(payload)

    def test_requires_reference_for_positive_answer(self):
        with self.assertRaisesRegex(ValueError, "Nachweisreferenz"):
            assess({"process": "Beispiel", "jurisdiction": "Beispiel", "answers": {"description": {"status": "yes"}}})

    def test_rejects_invalid_answers(self):
        for answers in ([], {"description": {"status": "invalid"}}, {"description": None}):
            with self.subTest(answers=answers), self.assertRaises(ValueError):
                assess({"process": "Beispiel", "jurisdiction": "Beispiel", "answers": answers})


if __name__ == "__main__":
    unittest.main()
