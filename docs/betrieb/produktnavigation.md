# Produktnavigation

Die Produktnavigation zeigt Sparten, Produkte und Produktversionen. Sie gilt für den öffentlichen Auftritt und den technischen Arbeitsplatz. Die fachlichen Daten stammen aus dem Backend-Produktkatalog, die Darstellung und die Pfade liegen in der Webapp.

## Abnahme

- Öffentlicher Auftritt und technischer Arbeitsplatz zeigen Sparten mit zugehörigen Produkten und Produktversionen.
- Technische Details zeigen auch historische Versionen mit Leistungen, Beitragsmodell und Regeln.
- Öffentlich erscheinen nur für Neuanträge vorgesehene Versionen. Auswahl und Antrag beziehen sich auf dieselbe Version.
- Direkte Links funktionieren auch bei mehreren Produkten und Sparten. Leere und unbekannte Einträge werden verständlich behandelt.
- Der lokale Privathaftpflicht-Tarif bleibt nutzbar. Neue produktspezifische Eingabeformulare werden bei Bedarf ergänzt.

## Aufbau

- `backend/modules/products/catalog.py` enthält die Produktversionen, Leistungen, Gültigkeiten und Annahmeregeln. Dort wird auch entschieden, welche Versionen für Neuanträge offen sind (`NEW_BUSINESS_VERSIONS`).
- `backend/modules/products/presentation.py` baut daraus die hierarchischen Ansichten. Die Ansichtslogik trennt Katalogdaten von HTTP-Routen.
- `backend/api/channels/` gibt je Bereich die zulässigen Routen ausdrücklich frei.
- `webapp/shared/product-navigation.mjs` parst und erzeugt die Pfade `#/produkte/...` und `#/antrag/...` und sucht Sparte, Produkt und Version.
- `webapp/shared/product-catalog-view.mjs` rendert Übersicht, Produkt, Version und Details als HTML. Nutzerbezogene Texte werden über `escapeText` maskiert.

## Routen der Webapp

| Pfad | Inhalt |
| --- | --- |
| `/#/produkte` | Öffentliche Sparten |
| `/#/produkte/{sparte}` | Produkte einer Sparte |
| `/#/produkte/{sparte}/{produkt}` | Versionen eines Produkts |
| `/#/produkte/{sparte}/{produkt}/{version}` | Leistungen der Version und, falls zulässig, der Tarifrechner |
| `/#/antrag/{sparte}/{produkt}/{version}` | Neuantrag für genau diese Version |
| `/technik#/produkte/...` | Gleiche Hierarchie im technischen Arbeitsplatz, mit Details zu allen Versionen |

Der Antragslink erscheint nur, wenn die Version für Neuanträge offen ist und das Produkt ein Antragsformular besitzt. Derzeit ist dies `phv-demo` (Privathaftpflicht). Die Parser lehnen Segmente mit anderen Zeichen als Buchstaben, Ziffern, `.`, `_` und `-` ab. Ein Antrag braucht genau drei Segmente.

## API

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/public/product-catalog` | Nur Versionen für Neuanträge, mit [Leistungen und Bedingungen](../vertrag/leistungen-bedingungen.md) |
| GET | `/api/technical/product-catalog` | Alle Versionen mit Historie |
| GET | `/api/internal/product-catalog` | Alle Versionen für die interne Produktverwaltung |
| GET | `/api/technical/product-catalog/{sparte}/{produkt}/{version}` | Details einer Version (Rolle `technical`) |
| POST | `/api/public/products/quote` | Beitragsberechnung für `product`, `version` und `inputs`, optional `effective_at`. Mit Beginn zählt das Alter an diesem Tag, sonst das heutige. Die Berechnung wird gespeichert |
| POST | `/api/public/applications` | Antrag mit `product`, `version`, `customer`, `effective_at` und `inputs` |

Die Berechnung prüft, dass die Version für Neuanträge offen ist, und speichert Eingaben, Version und Ergebnis in der Berechnungshistorie. Der Antrag verwendet dieselbe Produktversion wie die Auswahl.

## Grenzen

- Das Antragsformular ist nur für `phv-demo` vorgesehen. Für weitere Produkte fehlt ein eigenes Eingabeformular.
- Die Tarife und Leistungen sind fiktiv. Für einen produktiven Einsatz sind fachliche und rechtliche Prüfungen nötig.
- Versionsdetails und historische Versionen sind nur angemeldet abrufbar. Der Bereich `public` liefert ausschließlich Versionen für Neuanträge.

## Tests

- `node --test tests/product-catalog.test.mjs` prüft Routen, Pfade, Suche und Ansichten.
- `node --test tests/*.test.mjs` führt alle Oberflächentests aus.
- `python3 -m unittest discover -s tests` prüft das Backend.
