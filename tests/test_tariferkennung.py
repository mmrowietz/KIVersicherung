"""Regeln tariferkennung-v1 an nachgebauten Seiten erfundener Anbieter."""
import unittest

from backend.modules.market import tariff_rules
from backend.modules.market.tariff_rules import name_of, tariffs, topics_of, verdict

TABLE = """<html><head><title>Tarif Seitentitel</title></head><body><h1>Privathaftpflicht</h1><table>
<tr><th>Leistungen</th><th><h3>Basis</h3><p>ab 3,99 € im Monat</p><button>Jetzt berechnen</button></th><th><p>Empfehlung</p>Tarif Komfort</th><th>Pre&shy;mium</th></tr>
<tr><td>Versicherungssumme</td><td>10 Mio. €</td><td>50 Mio. €</td><td>50 Mio. €</td></tr>
<tr><td colspan="4">Mietsachsch&auml;den</td></tr>
<tr><td>Mietsachschäden an Räumen</td><td>nein</td><td>bis 1 Mio. €</td><td><img src="h.svg" alt="Haken"></td></tr>
<tr><td>Schlüsselverlust beruflich</td><td>&ndash;</td><td><svg aria-label="enthalten"><path/></svg></td><td><svg><title>ja</title></svg></td></tr>
<tr><td>Gefälligkeitsschäden</td><td><img src="x.svg"></td><td>gegen Aufpreis</td><td>ja, außer im Ausland</td></tr>
<tr><td>Selbstbeteiligung Forderungsausfall</td><td>150 €</td><td>150 €</td><td>150 €</td></tr>
</table></body></html>"""


def states(found, name):
    return {topic: (item["state"], item["limit"]) for topic, item in next(item for item in found if item["name"] == name)["benefits"].items()}


class TableTests(unittest.TestCase):
    def test_columns_are_tariffs_and_cells_are_benefits(self):
        found = tariffs(TABLE.encode())
        self.assertEqual([(item["name"], item["basis"]) for item in found], [("Basis", "table"), ("Komfort", "table"), ("Premium", "table")])
        self.assertEqual(states(found, "Basis"), {"property": ("insured", "10000000"), "injury": ("insured", "10000000"), "rented_room": ("not_insured", None),
                                                  "work_key": ("not_insured", None), "favour": ("unknown", None)})
        self.assertEqual(states(found, "Komfort")["rented_room"], ("insured", "1000000"))
        self.assertEqual(states(found, "Komfort")["work_key"], ("insured", None))
        self.assertEqual(states(found, "Komfort")["favour"], ("unknown", None))
        self.assertEqual([states(found, "Premium")[topic] for topic in ("rented_room", "work_key", "favour")], [("insured", None), ("insured", None), ("unknown", None)])
        self.assertIn("Mietsachschäden an Räumen", found[0]["benefits"]["rented_room"]["location"])

    def test_tariffs_as_rows(self):
        page = b"<table><tr><th></th><th>Mietsachsch\xc3\xa4den</th><th>Forderungsausfall</th></tr><tr><th>Alpha S</th><td>ja</td><td>nein</td></tr><tr><th>Alpha L</th><td>ja</td><td>ja</td></tr></table>"
        found = tariffs(page)
        self.assertEqual(states(found, "Alpha S"), {"rented_room": ("insured", None), "bad_debt": ("not_insured", None)})
        self.assertEqual(states(found, "Alpha L")["bad_debt"], ("insured", None))

    def test_joined_cells_keep_their_columns(self):
        page = """<table><tr><th rowspan=2>Fall</th><th colspan=2>Unsere Tarife</th></tr><tr><th>Eins</th><th>Zwei</th></tr>
          <tr><td>Mietsachschäden</td><td colspan=2>ja</td></tr><tr><td>Forderungsausfall</td><td>nein</td><td>ja</td></tr></table>"""
        found = tariffs(page.encode())
        self.assertEqual([item["name"] for item in found], ["Eins", "Zwei"])
        self.assertEqual([states(found, name) for name in ("Eins", "Zwei")], [{"rented_room": ("insured", None), "bad_debt": ("not_insured", None)}, {"rented_room": ("insured", None), "bad_debt": ("insured", None)}])

    def test_contradicting_rows_are_unknown(self):
        page = """<table><tr><th></th><th>Eins</th><th>Zwei</th></tr><tr><td>Mietsachschäden Gebäude</td><td>ja</td><td>bis 100 €</td></tr>
          <tr><td>Mietsachschäden Hotel</td><td>nein</td><td>bis 200 €</td></tr></table>"""
        found = tariffs(page.encode())
        self.assertEqual((states(found, "Eins")["rented_room"], states(found, "Zwei")["rented_room"]), (("unknown", None), ("insured", None)))

    def test_other_tables_are_ignored(self):
        for page in ("<table><tr><th>Jahr</th><th>Umsatz</th><th>Gewinn</th></tr><tr><td>2025</td><td>1</td><td>2</td></tr><tr><td>2026</td><td>1</td><td>2</td></tr></table>",
                     "<table><tr><th></th><th>Eins</th></tr><tr><td>Mietsachschäden</td><td>ja</td></tr><tr><td>Forderungsausfall</td><td>ja</td></tr></table>",
                     "<table><tr><th></th><th>Eins</th><th>Zwei</th></tr><tr><td>Mietsachschäden</td><td>ja</td><td>ja</td></tr></table>"):
            with self.subTest(page):
                self.assertEqual(tariffs(page.encode()), [])


class HeadingTests(unittest.TestCase):
    def test_cards(self):
        page = """<h2>Unsere Tarife</h2><h3>Smart</h3><p>Für Einsteiger</p><ul><li>Deckungssumme 10 Mio. €</li></ul><h3>Best</h3><p>Mietsachschäden inklusive</p>
          <h2>Häufige Fragen</h2><h3>Was ist mit Schlüsseln?</h3><p>Schlüsselverlust ist versichert.</p>"""
        found = tariffs(page.encode())
        self.assertEqual([(item["name"], item["basis"], item["benefits"]) for item in found], [("Smart", "cards", {}), ("Best", "cards", {})])
        self.assertIn("Deckungssumme", found[0]["excerpt"])

    def test_benefit_headings_are_no_tariffs(self):
        page = "<h3>Mietsachschäden</h3><p>Mietsachschäden sind versichert.</p><h3>Im Ausland</h3><p>weltweit</p><h3>Für Familien</h3><p>deliktunfähige Kinder</p><h3>Für Singles</h3><p>Schlüssel</p>"
        self.assertEqual(tariffs(page.encode()), [])

    def test_single_tariff(self):
        self.assertEqual([item["name"] for item in tariffs("<h2>Tarif Rundum Plus</h2><p>Text</p><h2>Komfort-Tarif</h2>".encode())], ["Rundum Plus", "Komfort"])
        for text in ("Tarif berechnen", "Tarif Übersicht", "Tarife im Überblick", "Unser Tarif", "Den passenden Tarif finden", "Tarif Vergleich"):
            with self.subTest(text):
                self.assertEqual(tariffs(f"<h2>{text}</h2>".encode()), [])

    def test_page_without_tariff_or_broken(self):
        for content in (b"", "<h1>Privathaftpflicht</h1><p>Schäden an gemieteten Räumen</p>".encode(), b"<table><tr><td", b"<table><tr></table></td>", b"\xff\xfe<table>", b"<![x", b"<svg><title>ja"):
            with self.subTest(content):
                self.assertEqual(tariffs(content), [])


class WordTests(unittest.TestCase):
    def test_cells(self):
        for text, expected in (("ja", ("insured", None)), ("✓", ("insured", None)), ("✓ bis 500 €", ("insured", "500")), ("bis zur Versicherungssumme", ("insured", None)),
                               ("50 Mio. € pauschal", ("insured", "50000000")), ("Nein", ("not_insured", None)), ("–", ("not_insured", None)), ("nicht versichert", ("not_insured", None)),
                               ("", ("unknown", None)), ("x", ("unknown", None)), ("optional", ("unknown", None)), ("5 Jahre", ("unknown", None)), ("Nein, nur im Notfall", ("unknown", None)),
                               ("150 € Selbstbeteiligung", ("unknown", None)), ("€ 10.000", ("unknown", None)), ("bis", ("unknown", None))):
            with self.subTest(text):
                self.assertEqual(verdict(text), expected)

    def test_rows(self):
        for text, expected in (("Deckungssumme Mietsachschäden", ["rented_room"]), ("Personen-, Sach- und Vermögensschäden", ["property", "injury", "financial"]),
                               ("Private und berufliche Schlüssel", ["private_key", "work_key"]), ("Schlüsselverlust", ["private_key"]), ("Dienstschlüssel", ["work_key"]),
                               ("Selbstbeteiligung im Ausland", []), ("Drohnen", [])):
            with self.subTest(text):
                self.assertEqual(topics_of(text), expected)

    def test_names(self):
        self.assertEqual(name_of(["Empfehlung", "3,99 €", "PHV Exklusiv"]), "PHV Exklusiv")
        for text in ("Unsere Leistungen", "Was ist versichert?", "123", "ja", "Mietsachschäden", "x" * 61, "ein sehr langer Satz mit vielen Wörtern"):
            with self.subTest(text):
                self.assertIsNone(name_of([text]))
        self.assertEqual(tariff_rules.VERSION, "tariferkennung-v1")
