# Rechtsdatenbank

Sie speichert Gesetze und EU-Rechtsakte im Wortlaut der Anbieter, je Paragraph, Artikel oder Anhang und mit allen abgerufenen Fassungen. Umgesetzt ist Teil 1 aus dem [Entwicklungsplan](compliance-entwicklungsplan.md). Urteile, Aufsichtspositionen, der tägliche Abruf und Interpretationen folgen. Die Inhalte sind keine Rechtsberatung, die Einordnung ist **nicht juristisch geprüft**.

## Abnahme

- Ein zweiter Abruf ohne Änderung erzeugt keine neue Fassung, auch wenn der Anbieter die Datei neu erzeugt hat.
- Eine geänderte Vorschrift erzeugt genau einen neuen Wortlaut. Unveränderte Vorschriften werden geteilt.
- Jeder frühere Kenntnisstand bleibt abrufbar, künftige Fassungen sind gekennzeichnet.
- Ein gescheiterter Abruf wird festgehalten und hält die übrigen Rechtsakte nicht auf.

## Abruf

```bash
python3 -m backend.jobs.legal_import
```

Ohne Angabe werden alle Rechtsakte abgerufen, mit Kürzeln nur einzelne, etwa `vvg dsgvo`. Der erste Abruf dauert rund zwei Minuten und braucht etwa 10 MB. Er läuft nur auf Befehl, die tägliche Ausführung ist Teil 4. Gesendet werden Adressen und Kennungen der Rechtsakte, keine eigenen Daten. Verweise auf andere als die eingetragenen Anbieter werden abgelehnt, der Abruf ist immer verschlüsselt.

## Bestand

Das Quellenregister `legal/register.py` nennt Anbieter, Nutzungsbedingungen, Lücken und Verbindlichkeit.

| Rechtsraum | Rechtsakte | Quelle |
| --- | --- | --- |
| Deutschland | VVG, VVG-InfoV, VAG, VersVermV, VersStG, BDSG, BGB in Auszügen (§§ 104 bis 218, 241 bis 432, 823 bis 853) | Gesetze im Internet |
| EU | Solvency II und delegierte Verordnung, IDD, Klauselrichtlinie, DSGVO, DORA, KI-Verordnung | Amt für Veröffentlichungen der EU |

Der [Rechtshinweis von EUR-Lex](https://eur-lex.europa.eu/content/legal-notice/legal-notice.html?locale=de) erlaubt die Weiterverwendung der Rechtsdokumente, auch kommerziell (geprüft am 24. Dezember 2026). Einzelne Dokumente können besondere Bedingungen haben.

Ein weiterer Rechtsakt dieser Anbieter braucht nur einen Eintrag im Register. Die Auswahl der BGB-Abschnitte ist ein Vorschlag und fachlich zu bestätigen.

## Fassungen und Zeit

- **Gültigkeit:** Bei der EU gilt das Datum der konsolidierten Fassung. Gespeichert werden die heute geltende und alle veröffentlichten künftigen Fassungen. Einzelne Vorschriften können später anzuwenden sein, etwa bei DORA und der KI-Verordnung.
- **Deutsche Gesetze:** Der Anbieter führt nur die geltende Fassung ohne Datum. `valid_from` ist deshalb der Tag des ersten Abrufs (`valid_from_basis = observed`). Was davor galt, ist nicht belegt.
- **Kenntnisstand:** `recorded_at` hält fest, seit wann eine Fassung bekannt ist. Berichtigt der Anbieter eine Fassung, kommt eine neue mit gleicher Gültigkeit hinzu. Die alte heißt „Berichtigt“.
- Gespeicherte Fassungen und Abrufe sind per Trigger unveränderlich.

Erwägungsgründe, Fußnoten der EU-Texte und Bilder fehlen. Formeln stehen als „[Abbildung in der Quelle]“, das betrifft vor allem die delegierte Verordnung zu Solvency II.

## Aufbau

| Baustein | Aufgabe |
| --- | --- |
| `modules/law_compliance_reporting/legal/register.py` | Anbieter, Rechtsakte, Verbindlichkeit |
| `modules/law_compliance_reporting/legal/formats.py` | Zerlegung der Formate. Unbekannter Aufbau führt zu einem Fehler statt zu unvollständigem Text |
| `modules/law_compliance_reporting/legal/repository.py` | SQL und Auswertung der Fassungen |
| `database/legal_store.py` | Datei `data/legal.db`, Schema, Transaktionen |
| `jobs/legal_import.py` | Netzabruf und Kommandozeile |
| `webapp/internal-workspace/legal.mjs` | Ansicht **Rechtsdatenbank** unter `/intern` |

Ändert sich die Zerlegung, ist `formats.VERSION` zu erhöhen. Dann wird auch eine unveränderte Quelle neu gelesen. Ergibt sich dabei ein anderer Text, entsteht eine neue Fassung.

| Tabelle | Inhalt |
| --- | --- |
| `legal_acts` | Rechtsakt mit Quelle und Kennung |
| `legal_act_versions` | Fassung mit Titel, Stand, Gültigkeit, Prüfsumme, Adresse |
| `legal_provision_versions` | Wortlaut einer Vorschrift, je Inhalt einmal |
| `legal_act_version_provisions` | Reihenfolge der Vorschriften einer Fassung |
| `legal_fetches` | Jeder Abruf mit Ergebnis `new`, `unchanged` oder `failed` |

## Schnittstelle

Nur lesend, für die Rolle `internal`:

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/internal/legal/acts` | Alle Rechtsakte mit Stand, letztem Abruf und Quellen |
| GET | `/api/internal/legal/acts/{id}` | Fassungen und Vorschriften. `on` wählt den Tag, `known` den Kenntnisstand mit Zeitzone |
| GET | `/api/internal/legal/acts/{id}/provisions/{key}` | Alle Wortlaute einer Vorschrift, etwa `vvg` und `p28` oder `dsgvo` und `art22` |

## Entscheidung und Zielsystem

Die Rechtsdaten liegen getrennt vom Vertragsbestand, weil sie keine Kundendaten enthalten und andere Laufzeiten haben. SQLite reicht lokal aus.

- **Ziel:** eigenes Schema in PostgreSQL.
- **Auslöser:** Umzug des Vertragsbestands nach PostgreSQL, mehrere Server oder eine Volltextsuche, die SQLite messbar nicht mehr schafft.
- **Betroffen:** `legal_store.py`, `legal/repository.py` und der Datenbank-Explorer. Abruf, Zerlegung und API bleiben.
- **Migration:** Tabellen mit Kennungen und Zeitstempeln unverändert übernehmen, Prüfsummen neu berechnen und vergleichen.
- **Abnahme:** `tests/test_rechtsdatenbank.py` läuft gegen das Zielsystem, Zahl und Prüfsummen der Fassungen stimmen überein.
