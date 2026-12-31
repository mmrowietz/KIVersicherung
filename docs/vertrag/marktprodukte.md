# Marktprodukte erkunden und abrufen

Stand 26. Dezember 2026. Schritte 36 und 37, Einträge `AP-39` und `AP-40`, Grundlage für `AP-38` im [Projektstand](../projektstand.md). Baut auf dem [Marktkatalog](marktkatalog.md) auf.

## Ergebnis der Prüfung

| Frage | Befund |
| --- | --- |
| Gibt es ein Verzeichnis aller Anbieter? | Ja. Das [Register der EIOPA](https://register.eiopa.europa.eu/registers/register-of-insurance-undertakings) nennt Versicherer je Land der Tätigkeit, wird wöchentlich erneuert und bietet einen CSV-Export. Sparten nennt es nicht. |
| Gibt es ein Verzeichnis aller Tarife mit Leistungen? | Keines gefunden. Produktinformationsblätter und Bedingungen veröffentlicht jeder Anbieter selbst. |
| Gibt es die Websites der Anbieter? | Ja, bei den Verbänden: [GDV](https://www.gdv.de/gdv/service/wer-versichert-was) mit Produktarten (laut Seite Stand Mai 2023, ohne Anspruch auf Vollständigkeit) und [PKV-Verband](https://www.pkv.de/verband/ueber-uns/mitglieder-pkv-verband/). Im Register der EIOPA fehlt die Website bei deutschen Versicherern. |
| Folge | Anbieter lassen sich ohne Agenten vollständig führen, Tarife nicht. Für Tarife gilt der Ersatzweg aus AP-39: einzelne Seiten aus der Webapp abrufen. |

## Akzeptanzkriterien

1. Die Anbieterliste entsteht ohne Agenten aus dem amtlichen Register. Sie enthält, wer in Deutschland tätig ist, mit Sitzland und Zugangsart. Frühere Stände bleiben erhalten.
2. Ein unvollständiges oder unlesbares Verzeichnis ändert nichts am Bestand.
3. Anbieter, Tarife und Leistungen lassen sich in der internen Steuerung suchen und filtern. Die Suche arbeitet seitenweise.
4. Tarife jeder Sparte lassen sich eintragen. Ohne eigene Vergleichsthemen erhalten sie frei benannte Leistungen, die nicht im Vergleich der Privathaftpflicht erscheinen.
5. Seiten eines Tarifs lassen sich aus der Webapp abrufen. Freigabe, Tagesgrenze und Abstand der Quelle gelten unverändert.
6. Seiten freigegebener Quellen ruft der Server regelmäßig ab. Neuer Text markiert den Tarif zur Prüfung, bis eine Person sie bestätigt.
7. Feste Regeln schlagen Textstellen und Dokumente vor. Eine Angabe entsteht nur, wenn eine Person sie speichert.

## Anbieter und Fundstellen

Akzeptanzkriterien zu Schritt 37:

1. Jeder Anbieter aus der Liste des GDV steht mit Website im Marktkatalog. Fehlt die Website, ist das sichtbar.
2. Je Anbieter sind die gefundenen Seiten mit Leistungen hinterlegt: Dokumentseiten und Produktseiten je Sparte.
3. Ohne Fundstelle nennt die Seite den Ersatzweg.
4. Eine neue Datei ersetzt den Stand. Frühere Einträge bleiben gespeichert.
5. Eine Fundstelle ist keine Freigabe. Abrufe brauchen weiterhin eine geprüfte Quelle.

| Weg zu den Leistungen | Anbieter | Davon mit gemeldeten Produktarten |
| --- | ---: | ---: |
| Dokumentseite mit Bedingungen oder Informationsblättern | 190 | 128 |
| Nur Produktseite je Sparte | 94 | 77 |
| Keine Seite gefunden: Websuche oder Anfrage beim Anbieter | 172 | 38 |
| **Gesamt** | **456** | **243** |

- 455 Anbieter stammen vom GDV, einer vom PKV-Verband. Enthalten sind auch Rückversicherer, Pensionskassen und Dienstleister, die keine Tarife für Privatkunden anbieten.
- „Aus Websuche, nicht geöffnet“ heißt: Die Website hat automatische Abrufe abgelehnt oder nicht geantwortet. Die Adresse stammt aus einer Suchmaschine, der Inhalt ist ungeprüft.
- Dokumentseiten gelten für die ganze Website, auch wenn sich mehrere Gesellschaften eine teilen. Produktseiten erscheinen nur bei Gesellschaften mit passender Produktart. Ohne gemeldete Produktart nur dann, wenn die Website einem einzigen Anbieter gehört.
- Die Seiten wurden nach festen Suchwörtern ausgewählt und in Stichproben gelesen. Einzelne Treffer können falsch sein.
- Die Datei enthält nur Namen, Adressen, Sparten und Anzahl der Dokumente, keine Seitentexte und keine Kontaktdaten.

**Aktualisieren:** Eine neue Datei `backend/modules/market/provider_lists/anbieter-JJJJ-MM-TT.json` mit dem vollständigen Stand ablegen und unter **Marktvergleich** die mitgelieferten Angaben übernehmen. Jeder Dateiname zählt einmal.

## Regeln

| Thema | Regel |
| --- | --- |
| Verzeichnis | `anbieterverzeichnis-v1`: Zeilen mit Tätigkeitsland DE und ohne abgelaufenes Ende. Ein Eintrag je Sitzland, Kennung und Zugangsart. |
| Schutz des Bestands | Ohne die erwarteten Spalten, mit unvollständigen Zeilen oder mit weniger als der Hälfte der bekannten Versicherer wird nichts übernommen. |
| Sparten | Siebzehn feste Sparten. Nur die Privathaftpflicht hat Vergleichsthemen, die übrigen erhalten frei benannte Leistungen (`freie-leistungen-v1`). |
| Neuer Inhalt | Verglichen wird der sichtbare Text einer Seite, bei PDF die ganze Datei. Technische Kennungen im Quelltext zählen nicht. |
| Bestätigung | Gilt für genau den angezeigten Inhalt. Kommt ein neuer hinzu, ist die Seite wieder offen. |
| Textstellen | `textstellen-v1`: feste Suchwörter je Vergleichsthema, höchstens drei Stellen mit je 300 Zeichen, Beträge in EUR. PDF nur mit `pdftotext`. |
| Dokumente | Verweise beim selben Anbieter, die nach Informationsblatt, Bedingungen oder Tarif klingen |
| Regelmäßiger Abruf | Verzeichnis alle 7 Tage, Seiten alle 30 Tage, nach einem Fehler am nächsten Tag. Je Stunde höchstens eine Adresse je Quelle. `KIV_MARKET_UPDATES=0` schaltet ihn ab. |

Zeigt eine Quelle Preise oder Leistungen erst nach einer Eingabe oder per JavaScript, findet der Abruf sie nicht. Dann bleibt das Erfassen von Hand.

## Bedienung

`/intern#/market-products` zeigt Tarife, Anbieter mit Fundstellen und das amtliche Register, jeweils mit Suche. Ein Klick auf einen Tarif öffnet Leistungen, Verlauf, Seiten und das Formular zum Erfassen.

### Privathaftpflicht im Überblick (`/intern#/market-landscape`)

Schritt 38. Reine Auswertung des Marktkatalogs, sie speichert nichts. Erreichbar über den Link auf der Seite Marktprodukte.

- **Teilnehmer:** Anbieter, die Privathaftpflicht im Verzeichnis des GDV angeben (`lines` enthält `privathaftpflicht`), und Anbieter mit einem eingetragenen Tarif. Ein Tarif gehört zum verknüpften Anbieter, sonst zum Anbieter mit genau gleichem Namen. Passt keiner, steht er als eigener Teilnehmer ohne Verzeichnisbezug.
- **Stand der Erfassung** je Teilnehmer: der nächste offene Schritt von der Quelle bis zum Tarif, siehe [Tarife automatisch vorschlagen](tarifvorschlaege.md).
- **Produktinformationen** je Teilnehmer, bestes Ergebnis: Bedingungen oder Informationsblätter (Fundstelle des Verzeichnisses, Sparte leer) > Produktseite (Fundstelle je Sparte Privathaftpflicht, oder Quelle eines erfassten Tarifs) > keine Fundstelle.
- **Leistungen** je Tarif: vollständig, wenn alle elf Vergleichsthemen mit „versichert“ oder „nicht versichert“ erfasst sind; teilweise bei weiteren Angaben, auch bei „nicht bekannt“; sonst nicht erfasst. Ein Teilnehmer gilt mit seinem besten Tarif.
- Schnittstelle: `GET /api/internal/market/landscape`, Auswertung in `backend/modules/market/landscape.py`.

Grenze: Ohne Verknüpfung ist die Zuordnung nur ein Namensvergleich. Verknüpfen lässt sich ein Tarif auf seiner Seite. Anbieter ohne Privathaftpflicht-Angabe erscheinen nicht. Die Zahl der Anbieter mit Angabe steht als `declared`.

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
| `backend/modules/market/providers.py` | Anbieter und Fundstellen prüfen, übernehmen und suchen |
| `backend/modules/market/provider_lists/` | Mitgelieferte Dateien |
| `backend/jobs/market_register.py` | Export des Registers holen oder Datei übernehmen |
| `backend/jobs/market_refresh.py` | Regelmäßiger Abruf im Server |
| `webapp/internal-workspace/market-explorer.mjs` | Seite |

| Methode | Pfad unter `/api/internal/market` | Wirkung |
| --- | --- | --- |
| GET | `/insurers?q=&access=&page=` | Versicherer suchen, 50 je Seite |
| GET | `/providers?q=&line=&found=&page=` | Anbieter und Fundstellen suchen, 50 je Seite |
| GET | `/catalogue?q=&line=&benefit=&to_check=1&page=` | Tarife suchen, 50 je Seite |
| GET | `/products/{id}` | Tarif mit Leistungen, Verlauf und Seiten |
| POST | `/products/{id}/pages` | Seite eintragen |
| GET | `/pages/{id}/content` | Textstellen und Dokumente des neuesten Inhalts |
| POST | `/pages/{id}/fetches` | Seite abrufen |
| POST | `/pages/{id}/checks` | Inhalt als geprüft bestätigen |
| POST | `/register/fetches` | Verzeichnis abrufen und übernehmen |

Neue Tabellen in `market.db`: `market_register_imports`, `market_insurers`, `market_pages`, `market_page_checks`, `market_provider_imports`, `market_providers`, `market_places`. Alle werden nur ergänzt.

## Übergangslösung

| Punkt | Festlegung |
| --- | --- |
| Heute | Thread im Server, Abruf in der Anfrage der Webapp, jeder geänderte Export des Registers als Ganzes in SQLite |
| Ziel | Gemeinsamer Auftragsdienst, Originalinhalte im Objektspeicher, Volltextsuche in PostgreSQL |
| Fundstellen | Heute von Hand recherchierte Datei. Ziel ist ein regelmäßiger Lauf, der freigegebene Quellen auf tote und neue Adressen prüft. Auslöser: erste freigegebene Quellen. Schnittstelle: `providers.import_file()` |
| Auslöser | Mehrere Serverinstanzen, mehr als 24 fällige Seiten je Quelle und Tag oder mehr als 1 GB Originalinhalte |
| Schnittstelle | `market_store.due()` und `market_refresh.run_due()` |
| Migration | Wie beim [Marktkatalog](marktkatalog.md#übergangslösung) |
| Abnahme | `tests/test_marktprodukte.py` gegen das Zielsystem |

## Offen

- **Leistungen aus Bedingungen:** Der regelmäßige Abruf holt bisher nur Produktseiten. Den Ausbau beschreibt der [Plan zu den Marktleistungen](../plaene/marktleistungen-plan.md) (`AP-48`, Vorschlag).
- **Rechtsprüfung je Quelle:** unverändert nötig, siehe [Marktplanung](produktkatalog-markt.md#rechtliche-fragen-zu-prüfen). Keine Quelle ist freigegeben.
- **Erster echter Abruf:** Das Format des CSV-Exports folgt den Spalten der Registerseite. Mit einer echten Datei ist es noch nicht geprüft.
- **Vergleichsthemen weiterer Sparten** (`AP-38`): je Sparte Merkmale und Fälle festlegen. Zurückgestellt, vorerst beginnt keine weitere Sparte (Entscheidung vom 26. Dezember 2026).
- **Grenze beim Register:** Beim Blättern auf der Seite der EIOPA hat deren Schutz den Zugriff nach wenigen Seiten abgelehnt (403). Der Abruf aus der App kann daran scheitern, dann bleibt der von Hand geladene Export.
- **Rechte an den Listen:** Ob die Übernahme der ganzen Anbieterliste das Datenbankrecht berührt (§ 87b UrhG), ist zu prüfen.
- **Alter der Produktarten:** Stand Mai 2023. Neue oder eingestellte Sparten fehlen.
- **Verknüpfung:** Die fünf mitgelieferten Tarife sind noch keinem Versicherer im Verzeichnis zugeordnet.
- **Vergleichstabelle:** Sie zeigt alle Tarife der Privathaftpflicht nebeneinander. Ab etwa zehn Tarifen braucht sie eine Auswahl.
