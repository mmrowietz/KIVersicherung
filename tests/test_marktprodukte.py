"""Marktprodukte: Versichererverzeichnis, Seiten je Tarif, Vorschläge, Suche und regelmäßiger Abruf."""
import json
import threading
import unittest
import urllib.error
import urllib.parse
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from api_client import USERS, request
from backend.database import clock, market_store
from backend.database.own_files import OwnDatabase
from backend.jobs import market_fetch, market_refresh, market_register
from backend.modules.market import page_text, providers, register_file
from test_marktkatalog import LEGAL, REVIEW, STAFF, URL, MarketCase

HEADER = ("International Name", "Name of NCA", "Home Country", "Identification code", "LEI", "Official name of the entity", "Cross border status",
          "EU Country where the entity operates", "Local/Commercial name", "Registration start date", "Registration end date", "Website address", "Operation Start Date", "Operation End Date")


def row(name, number, access="Domestic undertaking", home="DE", active="DE", ended="", website="", commercial=""):
    return (name, "Aufsicht", home, str(number), "", name, access, active, commercial, "01/02/2001", "", website, "01/02/2001", ended)


def table(*rows, delimiter=","):
    return "\r\n".join(delimiter.join('"' + cell.replace('"', '""') + '"' for cell in line) for line in (HEADER, *rows)).encode("utf-8-sig")


BASIC = (row("Alpha Versicherung AG", 1, website="www.alpha.example"), row("Beta Forsikring", 2, "EEA FPS", "DK"), row("Gamma Assurance", 3, "EEA branch", "FR", commercial="Gamma 100%"))


class RegisterCase(MarketCase):
    def register(self, approved=True):
        market_store.import_captures("anna")
        source = market_store.register_source()["id"]
        if approved:
            market_store.review_source(source, {**REVIEW, "max_per_day": 50}, "berta")
        return source

    def take(self, *rows):
        return market_store.import_register_file(table(*rows), "anna")

    def names(self, text="", access=""):
        return [item["name"] for item in market_store.insurers(text, access, 1)["insurers"]]

    def later(self, **span):
        stamp = (datetime.fromisoformat(clock.utc_now()) + timedelta(**span)).isoformat(timespec="microseconds")
        return patch.object(clock, "utc_now", lambda: stamp)


class RegisterFileTests(unittest.TestCase):
    def test_only_active_insurers_in_germany(self):
        rows = (*BASIC, row("Nur Lettland", 4, home="LV", active="LV"), row("Beendet", 5, ended="31/12/2020"), row("Endet später", 6, ended="31/12/2030"))
        for delimiter in ",;\t":
            found = register_file.insurers(table(*rows, delimiter=delimiter), "2026-12-26")
            self.assertEqual(set(found), {"DE:1:domestic", "DK:2:services", "FR:3:branch", "DE:6:domestic"})
        self.assertEqual((found["DE:1:domestic"]["website"], found["DE:1:domestic"]["started"]), ("https://www.alpha.example", "2001-02-01"))
        self.assertEqual(set(register_file.insurers(table(row("Alpha", 1)).decode("utf-8-sig").encode("utf-16"), "2026-12-26")), {"DE:1:domestic"})

    def test_unreadable_files_are_refused(self):
        broken = table(*BASIC) + b'\r\n"Halbe Zeile","x"'
        for content in (b"", b"<html>Fehler</html>", b"a,b\n1,2", b"\x00\xff", table(), broken, table(row("x", 1, "Neue Art")), table(row("x", "")), table(row("x", 1, ended="bald")), table(row("x", 1, ended="31/12/2030 23:59"))):
            with self.subTest(content[:30]), self.assertRaises(ValueError):
                register_file.insurers(content, "2026-12-26")

    def test_website_is_only_a_plain_address(self):
        for value in ("javascript:alert(1)", "www.a.example\" onclick", "https://user:pw@a.example", "n/a", "ftp://a.example", "keine", "https://a.example:99999"):
            with self.subTest(value):
                self.assertIsNone(register_file._website(value))
        self.assertEqual(register_file._website("http://www.a.example/de/"), "https://www.a.example/de/")


class InsurerTests(RegisterCase):
    def test_changes_are_kept_as_history(self):
        self.register()
        self.assertEqual(self.take(*BASIC), {"entries": 3, "added": 3, "changed": 0, "ended": 0})
        self.assertEqual(self.take(*BASIC), {"entries": 3, "added": 0, "changed": 0, "ended": 0})
        self.assertEqual(self.take(row("Alpha SE", 1), BASIC[1]), {"entries": 2, "added": 0, "changed": 1, "ended": 1})
        self.assertEqual(self.names(), ["Alpha SE", "Beta Forsikring"])
        self.assertEqual(self.take(*BASIC)["added"], 1)
        self.assertEqual(self.rows("market_insurers"), 7)

    def test_a_shrunken_register_changes_nothing(self):
        self.register()
        self.take(*BASIC)
        with self.assertRaisesRegex(ValueError, "weniger als die Hälfte"):
            self.take(BASIC[0])
        self.assertEqual((len(self.names()), self.rows("market_register_imports")), (3, 1))

    def test_search_pages_and_wildcards(self):
        self.register()
        self.take(*BASIC, *(row(f"Versicherer {number:03}", 100 + number) for number in range(60)))
        first, second = (market_store.insurers("Versicherer", "", page) for page in (1, 2))
        self.assertEqual((first["total"], first["pages"], len(first["insurers"]), len(second["insurers"])), (60, 2, 50, 10))
        self.assertEqual((self.names("100%"), self.names("%"), self.names("_")), (["Gamma Assurance"], ["Gamma Assurance"], []))
        self.assertEqual(self.names(access="services"), ["Beta Forsikring"])

    def test_product_of_a_listed_insurer(self):
        self.register()
        self.take(*BASIC)
        market_store.add_product({"provider": "Alpha Versicherung AG", "name": "Basis", "line": "hausrat", "insurer": "DE:1:domestic"}, "anna")
        self.assertEqual(market_store.insurers("Alpha", "", 1)["insurers"][0]["products"], 1)
        with self.assertRaises(ValueError):
            market_store.add_product({"provider": "x", "name": "y", "insurer": "DE:99:domestic"}, "anna")

    def test_without_source_there_is_no_import(self):
        with self.assertRaises(LookupError):
            self.take(*BASIC)


class _Register(BaseHTTPRequestHandler):
    """Seite mit Formular wie beim Register. Ohne die Felder der Seite gibt es keinen Export."""
    page = ('<form><input type="hidden" name="__VIEWSTATE" value="a&amp;b"><input type="hidden" name="__EVENTTARGET" value=""><input type="submit" name="s" value="Search">'
            '<select name="land"><option value="All">Alle</option><option value="DE">DE</option></select>'
            '''<a href='javascript:X(new Y("ctl00$g_1$lkbtnExport", "", true))'>CSV</a></form>''')
    answer, seen = table(*BASIC), []

    def _send(self, content, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        self._send(self.page.encode(), "text/html")

    def do_POST(self):
        fields = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode(), keep_blank_values=True))
        self.seen.append(fields)
        self._send(self.answer, "application/octet-stream")

    def log_message(self, *args):
        pass


class RegisterFetchTests(RegisterCase):
    def setUp(self):
        super().setUp()
        server = HTTPServer(("127.0.0.1", 0), _Register)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.load = lambda url, host: market_register.load(f"http://127.0.0.1:{server.server_port}/", "127.0.0.1")
        _Register.seen.clear()

    def test_export_of_the_page_is_requested_and_imported(self):
        self.register()
        self.assertEqual(market_register.fetch("anna", self.load), {"outcome": "new", "counts": {"entries": 3, "added": 3, "changed": 0, "ended": 0}})
        self.assertEqual(_Register.seen, [{"__VIEWSTATE": "a&b", "__EVENTTARGET": "ctl00$g_1$lkbtnExport", "land": "All", "__EVENTARGUMENT": ""}])
        with self.later(minutes=1):
            self.assertEqual(market_register.fetch("anna", self.load)["outcome"], "unchanged")

    def test_error_page_or_block_is_not_imported(self):
        self.register()
        for answer, outcome in ((b"<html>Fehler</html>", "failed"), (b"<html>Captcha</html>", "blocked")):
            with self.subTest(outcome), patch.object(_Register, "answer", answer), self.later(minutes=len(outcome)):
                self.assertEqual(market_register.fetch("anna", self.load), {"outcome": outcome, "counts": None})
        self.assertEqual(self.rows("market_insurers"), 0)

    def test_approval_is_needed(self):
        self.register(approved=False)
        with self.assertRaisesRegex(ValueError, "nicht für Abrufe freigegeben"):
            market_register.fetch("anna", self.load)
        self.assertEqual(_Register.seen, [])


class PageCase(RegisterCase):
    def setUp(self):
        super().setUp()
        self.source_id = self.source(decision="approved", max_per_day=50)
        self.product = market_store.add_product({"provider": "Beispiel AG", "name": "Basis"}, "anna")
        self.page = market_store.add_page(self.product, {"source_id": self.source_id, "url": URL, "kind": "product_page"}, "anna")
        self.minutes = 0

    def fetch(self, content, media_type="text/html"):
        self.minutes += 1
        with self.later(minutes=self.minutes):
            return market_fetch.fetch(self.source_id, URL, "anna", lambda *_: (content, media_type))

    def current(self):
        return market_store.product_history(self.product)["pages"][0]


class PageTests(PageCase):
    def test_new_text_waits_for_a_person(self):
        self.assertEqual(self.current()["state"], "registered")
        self.fetch(b"<p>Schutz weltweit</p>")
        first = self.current()
        self.assertEqual(first["state"], "to_check")
        self.assertEqual(market_store.catalogue("", "", "", True, 1)["total"], 1)
        market_store.check_page(self.page, first["snapshot_id"], "anna")
        self.assertEqual(self.current()["state"], "checked")
        self.fetch(b"<p>Schutz weltweit</p><script>nonce=123</script>")  # Nur Technik geändert
        self.assertEqual(self.current()["state"], "checked")
        self.fetch(b"<p>Schutz in Europa</p>")
        self.assertEqual(self.current()["state"], "to_check")
        with self.assertRaisesRegex(ValueError, "neuerer Inhalt"):
            market_store.check_page(self.page, first["snapshot_id"], "anna")
        self.fetch(b"<p>Schutz weltweit</p>")  # Zurück auf dem geprüften Stand
        self.assertEqual(self.current()["state"], "checked")
        self.assertEqual(market_store.catalogue("", "", "", True, 1)["total"], 0)

    def test_page_belongs_to_the_source(self):
        for change in ({"url": "https://andere.example/"}, {"url": URL}, {"kind": "calculator"}, {"source_id": True}, {"source_id": 99}, {"mehr": 1}):
            with self.subTest(change), self.assertRaises((ValueError, LookupError)):
                market_store.add_page(self.product, {"source_id": self.source_id, "url": f"{URL}/2", "kind": "ipid", **change}, "anna")

    def test_free_benefits_for_other_lines(self):
        product = market_store.add_product({"provider": "Beispiel AG", "name": "Basis", "line": "hausrat"}, "anna")
        value = {"source_id": self.source_id, "topic": "Fahrraddiebstahl", "state": "insured", "limit": "500", "url": URL, "location": "Tabelle", "read_on": clock.today()}
        market_store.add_value(product, value, "anna")
        market_store.add_value(product, {**value, "topic": " fahrraddiebstahl ", "limit": "900"}, "anna")
        found = market_store.product_history(product)
        self.assertEqual([(item["label"], item["limit"]) for item in found["values"]], [("Fahrraddiebstahl", "900")])
        self.assertEqual(len(found["history"]), 2)
        self.assertEqual([item["id"] for item in market_store.catalogue("fahrrad", "", "", False, 1)["products"]], [product])
        self.assertEqual([item["id"] for item in market_store.overview()["products"]], [self.product])  # Nicht im Vergleich
        with self.assertRaises(ValueError):
            market_store.add_value(self.product, value, "anna")

    def test_filters(self):
        market_store.import_captures("anna")
        count = lambda text="", line="", benefit="": market_store.catalogue(text, line, benefit, False, 1)["total"]
        self.assertEqual((count(), count("adac"), count(line="hausrat"), count(line="privathaftpflicht")), (6, 2, 0, 6))
        insured = sum(item["values"].get("borrowed", {}).get("state") == "insured" for item in market_store.overview()["products"])
        self.assertEqual(count(benefit="borrowed"), insured)


class TextTests(unittest.TestCase):
    PAGE = """<html><head><title>Tarif</title><style>x{}</style></head><body><table><tr><th>Versicherungssumme</th><td>50 Mio. <b>Euro</b></td></tr><tr><td>Schlüssel</td><td>bis 1.500,50 €</td></tr></table>
      <p>Schäden durch deliktunf&auml;hige Kinder</p><p>Ausland: weltweit bis zu 5 Jahre</p><script>var x = "geliehene"</script>
      <a href="/docs/ipid.pdf">Informationsblatt</a> <a href="/docs/ipid.pdf#2">Nochmal</a><a href="https://andere.example/avb.pdf">Bedingungen</a>
      <a href="javascript:tarif()">Tarif</a><a href="avb-2026.pdf"> </a><a href="/kontakt">Kontakt</a></body></html>""".encode()

    def test_passages_with_amounts(self):
        found = page_text.passages(page_text.blocks(self.PAGE))
        self.assertEqual(found["property"], [{"text": "Versicherungssumme 50 Mio. Euro", "amounts": ["50000000"]}])
        self.assertEqual(found["private_key"][0]["amounts"], ["1500.50"])
        self.assertEqual(found["abroad"][0]["amounts"], [])
        self.assertIn("young_child", found)
        self.assertNotIn("borrowed", found)

    def test_amounts(self):
        for text, expected in (("10.000.000 EUR", ["10000000"]), ("2,5 Mio. €", ["2500000"]), ("150 Euro", ["150"]), ("24 Monate", []), ("0 €", []), ("Europa 12", []), ("1.50 €", [])):
            with self.subTest(text):
                self.assertEqual(page_text.amounts(text), expected)

    def test_long_text_is_cut_around_the_word(self):
        excerpt = page_text.passages(["a " * 400 + "weltweit bis 100 EUR " + "b " * 400])["abroad"][0]
        self.assertLessEqual(len(excerpt["text"]), page_text.MAX_LENGTH + 4)
        self.assertEqual(excerpt["amounts"], ["100"])

    def test_documents_only_of_the_same_provider(self):
        self.assertEqual([(item["url"], item["kind"]) for item in page_text.documents(self.PAGE, "https://markt.example/tarif/")],
                         [("https://markt.example/docs/ipid.pdf", "ipid"), ("https://markt.example/tarif/avb-2026.pdf", "terms")])

    def test_broken_pages_do_not_fail(self):
        for content in (b"", b"<p", b"</a></p></script>x", b"\xff\xfe<p>\xe4</p>", b'<a href="https://[">tarif</a>'):
            with self.subTest(content):
                self.assertIsNotNone(market_fetch.suggestions(content, "text/html", URL))
        self.assertIsNone(market_fetch.suggestions(b"%PDF-kaputt", "application/pdf", URL))
        self.assertIsNone(market_fetch.suggestions(b"GIF89a", "image/gif", URL))


class RefreshTests(PageCase):
    def run_due(self, load=lambda *_: (b"<p>weltweit</p>", "text/html"), **span):
        with self.later(**span):
            return [(item["url"], item["outcome"]) for item in market_refresh.run_due(load, lambda *_: (table(*BASIC), "text/csv"))]

    def test_one_address_per_source_and_pass(self):
        second = f"{URL}/2"
        market_store.add_page(self.product, {"source_id": self.source_id, "url": second, "kind": "terms"}, "anna")
        self.assertEqual([self.run_due(hours=hour) for hour in (0, 1, 2)], [[(URL, "new")], [(second, "unchanged")], []])
        self.assertEqual(self.run_due(days=29), [])
        self.assertEqual(self.run_due(days=31), [(URL, "unchanged")])

    def test_failures_are_repeated_the_next_day(self):
        def fail(*_):
            raise urllib.error.URLError("weg")
        self.assertEqual(self.run_due(fail), [(URL, "failed")])
        self.assertEqual(self.run_due(hours=2), [])
        self.assertEqual(self.run_due(hours=25), [(URL, "new")])

    def test_register_weekly(self):
        market_store.review_source(self.source_id, {**REVIEW, "decision": "manual"}, "berta")
        self.register()
        self.assertEqual([len(self.run_due(days=day)) for day in (0, 6, 8)], [1, 0, 1])
        self.assertEqual(len(self.names()), 3)

    def test_nothing_without_approval_or_after_a_block(self):
        self.assertEqual(self.run_due(lambda *_: (b"captcha", "text/html")), [(URL, "blocked")])
        self.assertEqual(self.run_due(days=40), [])
        market_store.review_source(self.source_id, {**REVIEW, "decision": "manual"}, "berta")
        self.register(approved=False)
        self.assertEqual(self.run_due(days=40), [])

    def test_switch(self):
        with patch.dict("os.environ", {"KIV_MARKET_UPDATES": "0"}):
            self.assertFalse(market_refresh.enabled())


class ProviderTests(RegisterCase):
    PLACE = {"site": "a.example", "url": "https://a.example/avb", "kind": "documents", "line": None, "title": "Bedingungen", "documents": 4, "method": "visit"}

    def content(self, *providers, places=()):
        return json.dumps({"read_on": "2026-12-26", "sources": [], "providers": [
            {"entry": entry, "name": f"Anbieter {entry}", "website": website, "lines": list(lines)} for entry, website, lines in providers], "places": list(places)})

    def take_file(self, name, content):
        with market_store.writing() as db:
            return providers.import_file(db, name, content, "anna", clock.utc_now())

    def found(self, *arguments):
        return {item["entry"]: (item["found"], len(item["places"])) for item in market_store.provider_list(*(arguments or ("", "", "")), 1)["providers"]}

    def test_delivered_file(self):
        self.assertEqual(market_store.provider_list("", "", "", 1)["total"], 0)
        market_store.import_captures("anna")
        self.assertEqual(market_store.import_captures("anna"), 0)
        result = market_store.provider_list("", "", "", 1)
        self.assertEqual((result["total"], sum(result["counts"].values())), (456, 456))
        self.assertGreater(result["counts"]["documents"], 100)
        self.assertEqual(len(market_store.overview()["sources"]), 5)  # Fundstellen sind keine freigegebenen Quellen

    def test_product_pages_follow_the_reported_lines(self):
        hausrat = {**self.PLACE, "url": "https://a.example/hausrat", "kind": "product", "line": "hausrat"}
        self.take_file("1", self.content(("a", "https://a.example/", ["hausrat"]), ("b", "https://a.example/", ["kfz"]), ("c", "https://a.example/", []), places=[hausrat]))
        self.assertEqual(self.found(), {"a": ("product", 1), "b": ("none", 0), "c": ("none", 0)})
        self.assertEqual(self.found("", "hausrat", ""), {"a": ("product", 1)})
        self.assertEqual(set(self.found("", "", "none")), {"b", "c"})
        self.take_file("2", self.content(("c", "https://a.example/", []), places=[hausrat]))  # Jetzt der einzige Anbieter der Website
        self.assertEqual(self.found(), {"c": ("product", 1)})

    def test_only_changes_are_stored(self):
        first = self.content(("a", "https://a.example/", []), places=[self.PLACE])
        self.assertEqual([self.take_file("1", first), self.take_file("1", first), self.take_file("2", first)], [2, 0, 0])
        self.assertEqual(self.take_file("3", self.content(("a", "https://a.example/neu", []))), 2)
        self.assertEqual((self.found(), self.rows("market_providers"), self.rows("market_places")), ({"a": ("none", 0)}, 2, 2))

    def test_invalid_files_are_refused(self):
        entry = ("a", "https://a.example/", [])
        for content in (self.content(), self.content(entry, entry), self.content(("a", "http://a.example/", [])), self.content(("a", "https://a.example/", ["x"])),
                        *(self.content(entry, places=[{**self.PLACE, **change}]) for change in ({"site": "b.example"}, {"url": "javascript:alert(1)"}, {"line": "hausrat"}, {"kind": "product"}, {"documents": -1}, {"mehr": 1}))):
            with self.subTest(content[:200]), self.assertRaises(ValueError):
                self.take_file("1", content)

    def test_register_borrows_the_website(self):
        self.register()
        self.take(BASIC[1])
        self.take_file("1", self.content(("a", "https://beta.example/", [])).replace("Anbieter a", "BETA Forsikring"))
        self.assertEqual(market_store.insurers("", "", 1)["insurers"][0]["website"], "https://beta.example/")

    def test_route(self):
        self.assertEqual(request("/api/internal/market/providers", user=STAFF).json()["total"], 0)
        market_store.import_captures("anna")
        self.assertEqual(request("/api/internal/market/providers?q=debeka&found=documents", user=STAFF).json()["providers"][0]["site"], "www.debeka.de")
        self.assertEqual(request("/api/internal/market/providers?found=x", user=STAFF).status, 400)
        self.assertEqual(request("/api/internal/market/providers", user=USERS["customer"]).status, 403)


class MigrationTests(MarketCase):
    def test_existing_catalogue_is_extended_without_loss(self):
        current = market_store._DATABASE
        with patch.object(market_store, "_DATABASE", OwnDatabase(current.path, current.migrations[:1], current.name)):
            with market_store.writing() as db:
                db.execute("INSERT INTO market_products (provider, name, line, market, recorded_by, recorded_at) VALUES ('Alt AG', 'Basis', 'privathaftpflicht', 'DE', 'anna', '2026-01-01T00:00:00.000000+00:00')")
        self.assertEqual(market_store.catalogue("", "", "", False, 1)["products"][0]["provider"], "Alt AG")
        with market_store.reading() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], len(current.migrations))
        market_store.import_captures("anna")
        self.assertEqual(market_store.catalogue("", "", "", False, 1)["total"], 6)


class RouteTests(RegisterCase):
    def test_empty_catalogue_creates_no_file(self):
        for path in ("insurers", "catalogue"):
            self.assertEqual(request(f"/api/internal/market/{path}", user=STAFF).json()["total"], 0)
        self.assertEqual(request("/api/internal/market/pages/1/content", user=STAFF).status, 404)
        self.assertEqual(request("/api/internal/market/register/fetches", {}, STAFF).status, 404)

    def test_flow(self):
        base = "/api/internal/market"
        source = self.source(decision="approved")
        product = request(f"{base}/products", {"provider": "Beispiel AG", "name": "Basis"}, STAFF).json()["id"]
        page = request(f"{base}/products/{product}/pages", {"source_id": source, "url": URL, "kind": "product_page"}, STAFF).json()["id"]
        empty = request(f"{base}/pages/{page}/content", user=STAFF).json()
        self.assertEqual((empty["readable"], empty["snapshot_id"]), (False, None))
        with patch.object(market_fetch.fetch, "__defaults__", (lambda *_: (TextTests.PAGE, "text/html"),)):
            self.assertEqual(request(f"{base}/pages/{page}/fetches", {}, STAFF).json(), {"outcome": "new"})
            self.assertEqual(request(f"{base}/pages/{page}/fetches", {}, STAFF).status, 400)  # Mindestabstand
        found = request(f"{base}/pages/{page}/content", user=STAFF).json()
        self.assertEqual((found["passages"]["property"][0]["amounts"], len(found["documents"])), (["50000000"], 2))
        self.assertEqual(request(f"{base}/pages/{page}/checks", {"snapshot_id": "1"}, STAFF).status, 400)
        self.assertEqual(request(f"{base}/pages/{page}/checks", {"snapshot_id": found["snapshot_id"]}, STAFF).status, 200)
        self.assertEqual(request(f"{base}/products/{product}", user=STAFF).json()["product"]["pages"][0]["state"], "checked")
        for query in ("line=x", "benefit=x", "to_check=2", "page=0", "q=" + "a" * 101):
            with self.subTest(query):
                self.assertEqual(request(f"{base}/catalogue?{query}", user=STAFF).status, 400)
        for path, body in (("insurers", None), ("catalogue", None), (f"pages/{page}/content", None), (f"pages/{page}/fetches", {}), ("register/fetches", {})):
            with self.subTest(path):
                self.assertEqual(request(f"{base}/{path}", body, USERS["customer"]).status, 403)
        self.assertEqual(request(base, user=LEGAL).json()["options"]["access"]["domestic"], "Sitz in Deutschland")


if __name__ == "__main__":
    unittest.main()
