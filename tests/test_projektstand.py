"""Projektstand: eine widerspruchsfreie Quelle, aktuelles Dokument und Pläne ohne abweichende Angaben."""
import re
import tempfile
import unittest
from pathlib import Path

from api_client import USERS, request
from backend import project_status
from backend.project_status.document import TARGET, render

GENERAL = '[[steps]]\nid = 1\ntitle = "Eins"\narea = "A"\nstate = "done"\n[[decisions]]\nid = "E1"\nquestion = "Wie?"\nstate = "open"\n'
OTHER_NUMBERS = {"rechtsfragen-ki-chatbot.md", TARGET.name}  # Die Fragenliste nummeriert ihre eigenen Abschnitte mit E1 bis E3.


def step(number, state, extra=""):
    return f'[[steps]]\nid = {number}\ntitle = "Schritt"\narea = "A"\nstate = "{state}"\n{extra}\n'


class SourceTests(unittest.TestCase):
    def read(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "stand.toml"
            path.write_text(GENERAL + text, encoding="utf-8")
            return project_status.load(path)

    def test_contradictions_are_named(self):
        entry = '[[entries]]\nid = "AP-1"\narea = "A"\ntitle = "Idee"\nsource = "Test"\n'
        for text, problem in ((step(1, "done"), "mehrfach"), (step(2, "ready"), "unbekannter Zustand"), (step(2, "approved", "needs = [9]"), "unbekannter Schritt 9"),
                              (step(2, "approved", 'decisions = ["E9"]'), "unbekannte Entscheidung E9"), (step(2, "done", 'decisions = ["E1"]'), "E1 offen"),
                              (step(2, "partly"), "ohne offenen Rest"), (step(2, "approved") + step(3, "done", "needs = [2]"), "nicht begonnen"),
                              (step(2, "approved", "needs = [3]") + step(3, "approved", "needs = [2]"), "warten aufeinander: 2, 3"),
                              (step(2, "approved", 'status = "x"'), "unbekanntes Feld"), (entry, "Schritte oder einen eigenen"),
                              (entry + 'steps = [1]\nstate = "done"\n', "Schritte oder einen eigenen"),
                              ('[[decisions]]\nid = "E2"\nquestion = "Was?"\nstate = "decided"\n', "ohne Antwort")):
            with self.subTest(problem=problem), self.assertRaisesRegex(ValueError, problem):
                self.read(text)

    def test_groups_blockers_and_entries_are_derived(self):
        entry = '[[entries]]\nid = "AP-{0}"\narea = "A"\ntitle = "Idee"\nsource = "Test"\nsteps = {1}\n'
        data = project_status.overview(self.read(step(2, "approved", "needs = [1]") + step(3, "approved", 'needs = [2]\ndecisions = ["E1"]\nexternal = "Freigabe"')
                                                 + step(4, "proposed") + entry.format(1, [1]) + entry.format(2, [1, 4]) + entry.format(3, [4])))
        groups = {group["id"]: [item["id"] for item in group["steps"]] for group in data["groups"]}
        self.assertEqual(groups, {"next": [2], "blocked": [3], "proposed": [4], "postponed": [], "done": [1]})
        self.assertEqual([item["ref"] or item["text"] for item in data["groups"][1]["steps"][0]["blockers"]], ["Schritt 2", "E1", "Freigabe"])
        self.assertEqual((data["open_decisions"][0]["id"], data["open_decisions"][0]["holds"]), ("E1", [3]))
        self.assertEqual([item["state"]["id"] for item in data["entries"]], ["done", "partly", "proposed"])


class RepositoryTests(unittest.TestCase):
    def test_document_is_current_and_every_linked_file_exists(self):
        data = project_status.overview()
        self.assertEqual(TARGET.read_text(encoding="utf-8"), render(data), "python3 -m backend.project_status --write ausführen")
        named = {name for group in data["groups"] for item in group["steps"] for name in item["docs"]}
        named |= {name for kind in ("decisions", "entries") for item in data[kind] for name in item["docs"]}
        self.assertEqual([name for name in sorted(named) if not (project_status.DOCS / name).is_file()], [])

    def test_every_relative_link_in_the_documents_leads_to_a_file(self):
        for path in sorted(project_status.DOCS.rglob("*.md")):
            text = path.read_text(encoding="utf-8")
            targets = {target.split("#")[0] for target in re.findall(r"\]\(([^)\s]+)\)", text) if not target.startswith(("http", "mailto"))} - {""}
            with self.subTest(file=path.relative_to(project_status.DOCS).as_posix()):
                self.assertEqual([target for target in sorted(targets) if not (path.parent / target).exists()], [])
                self.assertNotRegex(text, r"\]\([^)\s]*\.md[^)\s]*\s", "Link ohne schließende Klammer")

    def test_plans_do_not_contradict_the_decisions(self):
        states = {item["id"]: item["state"] for item in project_status.load()["decisions"]}
        for path in sorted(project_status.DOCS.rglob("*.md")):
            if path.name in OTHER_NUMBERS:
                continue
            text = path.read_text(encoding="utf-8")
            for code, rest in re.findall(r"^\| (E\d+[a-e]?) \|(.*)$", text, re.M):
                with self.subTest(file=path.name, decision=code):
                    self.assertIn(code, states)
                    if states[code] == "open":
                        self.assertNotRegex(rest, r"\*\*(?:Entschieden|Ja)")
                    else:
                        self.assertNotRegex(rest, r"\| (?:\*\*)?Offen\b")
            for first, last in re.findall(r"\bE(\d+) (?:bis|und) E(\d+)(?: sind| bleiben)? offen", text):
                with self.subTest(file=path.name, range=(first, last)):
                    self.assertTrue(all(states.get(f"E{number}") == "open" for number in range(int(first), int(last) + 1)))


class ApiTests(unittest.TestCase):
    def test_only_the_technical_area_reads_the_status(self):
        answer = request("/api/technical/project-status", user=USERS["technical"])
        self.assertEqual(answer.status, 200)
        self.assertEqual(answer.json()["total"], len(project_status.load()["steps"]))
        self.assertEqual(request("/api/technical/project-status", user=USERS["internal"]).status, 403)
        self.assertEqual(request("/api/technical/project-status").status, 401)


if __name__ == "__main__":
    unittest.main()
