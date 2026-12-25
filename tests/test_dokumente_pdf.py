"""PDF-Abruf der gespeicherten Dokumente."""
import hashlib
import importlib.util
import io
import os
import re
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import timedelta
from unittest.mock import patch

from business_time import today
from api_client import USERS, request
from demo_customers import DEMO_CUSTOMER
from holder_case import use_empty_store
from backend.database import applications as store
from backend.modules.documents import pdf
from backend.modules.products.demo_tariff import calculate_demo

SINGLE = {"postal_code": "10115", "age": 35, "family": "Single", "children": 0}
FOOTER = re.compile(r"PrüfsummedesTextes\(SHA-256\):[0-9a-f]{64}Seite\d+von\d+")
# In GitHub Actions müssen die Pakete vorhanden sein, dort wird nichts übersprungen.
AVAILABLE = os.environ.get("CI") or all(importlib.util.find_spec(name) for name in ("fpdf", "pypdf"))


def document(content, **more):
    return {"id": "0123456789", "kind": "payment_terms", "title": "Titel", "recorded_at": "2026-12-24T10:00:00.000000+00:00",
            "content": content, "sha256": hashlib.sha256(content.encode()).hexdigest(), **more}


def read(data):
    from pypdf import PdfReader
    return PdfReader(io.BytesIO(data))


def words(text):
    return "".join(text.split())


@unittest.skipUnless(AVAILABLE, "fpdf2 oder pypdf fehlt")
class RenderTests(unittest.TestCase):
    def test_text_checksum_and_metadata_are_complete(self):
        value = document("Titel\n\nŁukasz Çelik-Größe\nBeitrag: 50.00 €\n\n- **Punkt** & <b>\n")
        reader = read(pdf.render(value))
        text = reader.pages[0].extract_text()
        for part in value["content"].split():
            self.assertIn(part, text)
        self.assertIn(value["sha256"], text)
        self.assertIn("Seite 1 von 1", text)
        self.assertEqual((reader.metadata.title, reader.metadata.creation_date.year), ("Titel", 2026))

    def test_long_documents_continue_on_marked_pages(self):
        lines = [f"Zeile {n} " + "wort " * 40 for n in range(120)] + ["q" * 400]  # Kommt im übrigen Text nicht vor
        value = document("\n".join(["Titel", *lines]) + "\n")
        pages = [page.extract_text() for page in read(pdf.render(value)).pages]
        self.assertGreater(len(pages), 3)
        body = words("".join(pages))
        for n in (0, 60, 119):
            self.assertIn(words(f"Zeile {n} wort"), body)
        self.assertEqual(body.count("q"), 400)
        for number, page in enumerate(pages, 1):
            self.assertIn(value["sha256"], page)
            self.assertIn(f"Seite {number} von {len(pages)}", page)

    def test_same_document_gives_the_same_file(self):
        self.assertEqual(pdf.render(document("Titel\nText\n")), pdf.render(document("Titel\nText\n")))


class PdfRouteTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        env = patch.dict(os.environ, {"KIV_DATA_DIR": temp.name})
        env.start()
        self.addCleanup(env.stop)
        use_empty_store()
        self.pid, self.ada = self.policy("Ada")
        self.customer = dict(USERS["customer"], customer_id=self.ada)

    def policy(self, name):
        app = store.submit(SINGLE, calculate_demo(SINGLE), str(today() + timedelta(days=30)), customer=dict(
            DEMO_CUSTOMER, first_name=name, last_name=name, street=name, email=name.lower() + "@example.test"))
        return store.issue(app["id"])["policy_id"], app["customer_id"]

    def documents(self, pid=None):
        return request(f"/api/internal/policies/{pid or self.pid}/documents", user=USERS["internal"]).json()["documents"]

    def pdf(self, area, document_id, user, pid=None):
        return request(f"/api/{area}/policies/{pid or self.pid}/documents/{document_id}/pdf", user=user)

    def change(self, sql, *params):
        with closing(store.open_store()) as db, db:
            db.execute(sql, params)

    @unittest.skipUnless(AVAILABLE, "fpdf2 oder pypdf fehlt")
    def test_staff_and_customer_download_every_document(self):
        for area, user in (("internal", USERS["internal"]), ("customer", self.customer)):
            for item in self.documents():
                answer = self.pdf(area, item["id"], user)
                self.assertEqual(answer.status, 200)
                sent, body = dict(answer.sent), answer.wfile.getvalue()
                self.assertEqual((sent["Content-Type"], sent["Cache-Control"], sent["Content-Length"]),
                                 ("application/pdf", "no-store", str(len(body))))
                self.assertRegex(sent["Content-Disposition"], r'^attachment; filename="[a-z]+-\d{4}-\d\d-\d\d-[0-9a-f]{8}\.pdf"$')
                # Eine Zeile kann über den Seitenumbruch laufen, dann steht die Fußzeile dazwischen.
                text = "".join(FOOTER.sub("", words(page.extract_text())) for page in read(body).pages)
                for line in item["content"].splitlines():
                    self.assertIn(words(line), text)

    def test_foreign_unknown_and_internal_documents_stay_hidden(self):
        other, _ = self.policy("Berta")
        own, foreign = self.documents()[0]["id"], self.documents(other)[0]["id"]
        with patch.object(pdf, "render", return_value=b"%PDF"):
            self.assertEqual(self.pdf("customer", own, self.customer).status, 200)
            self.assertEqual(self.pdf("customer", foreign, self.customer, other).status, 404)
            self.assertEqual(self.pdf("customer", foreign, self.customer).status, 404)
            self.assertEqual(self.pdf("internal", foreign, USERS["internal"]).status, 404)
            self.assertEqual(self.pdf("internal", own, self.customer).status, 403)
            self.assertEqual(self.pdf("internal", "x", USERS["internal"], "x").status, 404)
            self.change("UPDATE documents SET kind = 'death' WHERE id = ?", own)
            self.assertEqual(self.pdf("customer", own, self.customer).status, 404)
            self.assertEqual(self.pdf("internal", own, USERS["internal"]).status, 200)

    def test_missing_library_only_affects_the_download(self):
        item = self.documents()[0]
        with patch.dict(sys.modules, {"fpdf": None}):
            answer = self.pdf("customer", item["id"], self.customer)
            self.assertEqual(answer.status, 503)
            self.assertIn("fpdf2", answer.json()["error"])
            self.assertEqual(len(self.documents()), 2)

    def test_text_that_does_not_match_its_checksum_is_refused(self):
        item = self.documents()[0]
        self.change("UPDATE documents SET sha256 = 'x' WHERE id = ?", item["id"])
        answer = self.pdf("internal", item["id"], USERS["internal"])
        self.assertEqual(answer.status, 503)
        self.assertIn("Prüfsumme", answer.json()["error"])


if __name__ == "__main__":
    unittest.main()
