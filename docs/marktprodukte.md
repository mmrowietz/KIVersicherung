# Marktprodukte erkunden und abrufen

Stand 26. Dezember 2026. Schritt 36, Einträge `AP-39` und Grundlage für `AP-38` in der [Änderungsplanung](aenderungsplanung.md). Baut auf dem [Marktkatalog](marktkatalog.md) auf.

## Ergebnis der Prüfung

| Frage | Befund |
| --- | --- |
| Gibt es ein Verzeichnis aller Anbieter? | Ja. Das [Register der EIOPA](https://register.eiopa.europa.eu/registers/register-of-insurance-undertakings) nennt Versicherer je Land der Tätigkeit, wird wöchentlich erneuert und bietet einen CSV-Export. Sparten nennt es nicht. |
| Gibt es ein Verzeichnis aller Tarife mit Leistungen? | Keines gefunden. Produktinformationsblätter und Bedingungen veröffentlicht jeder Anbieter selbst. |
| Folge | Anbieter lassen sich ohne Agenten vollständig führen, Tarife nicht. Für Tarife gilt der Ersatzweg aus AP-39: einzelne Seiten aus der Webapp abrufen. |

## Akzeptanzkriterien

1. Die Anbieterliste entsteht ohne Agenten aus dem amtlichen Register. Sie enthält, wer in Deutschland tätig ist, mit Sitzland und Zugangsart. Frühere Stände bleiben erhalten.
2. Ein unvollständiges oder unlesbares Verzeichnis ändert nichts am Bestand.
3. Anbieter, Tarife und Leistungen lassen sich in der internen Steuerung suchen und filtern. Die Suche arbeitet seitenweise.
4. Tarife jeder Sparte lassen sich eintragen. Ohne eigene Vergleichsthemen erhalten sie frei benannte Leistungen, die nicht im Vergleich der Privathaftpflicht erscheinen.
5. Seiten eines Tarifs lassen sich aus der Webapp abrufen. Freigabe, Tagesgrenze und Abstand der Quelle gelten unverändert.
6. Seiten freigegebener Quellen ruft der Server regelmäßig ab. Neuer Text markiert den Tarif zur Prüfung, bis eine Person sie bestätigt.
7. Feste Regeln schlagen Textstellen und Dokumente vor. Eine Angabe entsteht nur, wenn eine Person sie speichert.

## Regeln

| Thema | Regel |
| --- | --- |
| Verzeichnis | `anbieterverzeichnis-v1`: Zeilen mit Tätigkeitsland DE und ohne abgelaufenes Ende. Ein Eintrag je Sitzland, Kennung und Zugangsart. |
| Schutz des Bestands | Ohne die erwarteten Spalten, mit unvollständigen Zeilen oder mit weniger als der Hälfte der bekannten Versicherer wird nichts übernommen. |
| Sparten | Fünfzehn feste Sparten. Nur die Privathaftpflicht hat Vergleichsthemen, die übrigen erhalten frei benannte Leistungen (`freie-leistungen-v1`). |
| Neuer Inhalt | Verglichen wird der sichtbare Text einer Seite, bei PDF die ganze Datei. Technische Kennungen im Quelltext zählen nicht. |
| Bestätigung | Gilt für genau den angezeigten Inhalt. Kommt ein neuer hinzu, ist die Seite wieder offen. |
| Textstellen | `textstellen-v1`: feste Suchwörter je Vergleichsthema, höchstens drei Stellen mit je 300 Zeichen, Beträge in EUR. PDF nur mit `pdftotext`. |
| Dokumente | Verweise beim selben Anbieter, die nach Informationsblatt, Bedingungen oder Tarif klingen |
| Regelmäßiger Abruf | Verzeichnis alle 7 Tage, Seiten alle 30 Tage, nach einem Fehler am nächsten Tag. Je Stunde höchstens eine Adresse je Quelle. `KIV_MARKET_UPDATES=0` schaltet ihn ab. |

Zeigt eine Quelle Preise oder Leistungen erst nach einer Eingabe oder per JavaScript, findet der Abruf sie nicht. Dann bleibt das Erfassen von Hand.

## Bedienung

`/intern#/market-products` zeigt Tarife und Versicherer mit Suche. Ein Klick auf einen Tarif öffnet Leistungen, Verlauf, Seiten und das Formular zum Erfassen.

Erste Schritte:

1. Unter **Marktvergleich** die mitgelieferten Angaben übernehmen. Damit steht das Register der EIOPA als Quelle bereit.
2. Die Rolle `legal` prüft die Quelle und gibt sie frei.
3. Unter **Marktprodukte** das Verzeichnis abrufen. Danach hält der Server es aktuell.

Ohne Freigabe lässt sich ein von Hand geladener CSV-Export übernehmen:

```bash
python3 -m backend.jobs.market_register DATEI
```

## Aufbau

| Ort | Inhalt |
| --- | --- |
| `backend/modules/market/register_file.py` | Verzeichnis lesen und begrenzen |
| `backend/modules/market/page_text.py` | Text, Textstellen, Beträge und Dokumente |
| `backend/modules/market/lines.py` | Sparten |
| `backend/modules/market/directory.py` | Zeilen zu Versicherern, Seiten, Suche und fälligen Abrufen |
| `backend/jobs/market_register.py` | Export des Registers holen oder Datei übernehmen |
| `backend/jobs/market_refresh.py` | Regelmäßiger Abruf im Server |
| `webapp/internal-workspace/market-explorer.mjs` | Seite |

| Methode | Pfad unter `/api/internal/market` | Wirkung |
| --- | --- | --- |
| GET | `/insurers?q=&access=&page=` | Versicherer suchen, 50 je Seite |
| GET | `/catalogue?q=&line=&benefit=&to_check=1&page=` | Tarife suchen, 50 je Seite |
| GET | `/products/{id}` | Tarif mit Leistungen, Verlauf und Seiten |
| POST | `/products/{id}/pages` | Seite eintragen |
| GET | `/pages/{id}/content` | Textstellen und Dokumente des neuesten Inhalts |
| POST | `/pages/{id}/fetches` | Seite abrufen |
| POST | `/pages/{id}/checks` | Inhalt als geprüft bestätigen |
| POST | `/register/fetches` | Verzeichnis abrufen und übernehmen |

Neue Tabellen in `market.db`: `market_register_imports`, `market_insurers`, `market_pages`, `market_page_checks`. Alle werden nur ergänzt.

## Übergangslösung

| Punkt | Festlegung |
| --- | --- |
| Heute | Thread im Server, Abruf in der Anfrage der Webapp, jeder geänderte Export des Registers als Ganzes in SQLite |
| Ziel | Gemeinsamer Auftragsdienst, Originalinhalte im Objektspeicher, Volltextsuche in PostgreSQL |
| Auslöser | Mehrere Serverinstanzen, mehr als 24 fällige Seiten je Quelle und Tag oder mehr als 1 GB Originalinhalte |
| Schnittstelle | `market_store.due()` und `market_refresh.run_due()` |
| Migration | Wie beim [Marktkatalog](marktkatalog.md#übergangslösung) |
| Abnahme | `tests/test_marktprodukte.py` gegen das Zielsystem |

## Offen

- **Rechtsprüfung je Quelle:** unverändert nötig, siehe [Marktplanung](produktkatalog-markt.md#rechtliche-fragen-zu-prüfen). Keine Quelle ist freigegeben.
- **Erster echter Abruf:** Das Format des CSV-Exports folgt den Spalten der Registerseite. Mit einer echten Datei ist es noch nicht geprüft.
- **Vergleichsthemen weiterer Sparten** (`AP-38`): je Sparte Merkmale und Fälle festlegen. Die Reihenfolge der Sparten ist offen.
- **Verknüpfung:** Die fünf mitgelieferten Tarife sind noch keinem Versicherer im Verzeichnis zugeordnet.
- **Vergleichstabelle:** Sie zeigt alle Tarife der Privathaftpflicht nebeneinander. Ab etwa zehn Tarifen braucht sie eine Auswahl.
