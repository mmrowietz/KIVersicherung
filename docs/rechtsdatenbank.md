# Rechtsdatenbank

Sie speichert Gesetze und EU-Rechtsakte im Wortlaut der Anbieter, je Paragraph, Artikel oder Anhang und mit allen abgerufenen Fassungen. Dazu kommen Entscheidungen der Bundesgerichte und des Gerichtshofs der EU, verknüpft mit den Vorschriften, die sie nennen. Umgesetzt sind Teil 1 und 2 aus dem [Entwicklungsplan](compliance-entwicklungsplan.md). Aufsichtspositionen, der tägliche Abruf und Interpretationen folgen. Die Inhalte sind keine Rechtsberatung, die Einordnung ist **nicht juristisch geprüft**.

## Abnahme

- Ein zweiter Abruf ohne Änderung erzeugt keine neue Fassung, auch wenn der Anbieter die Datei neu erzeugt hat.
- Eine geänderte Vorschrift erzeugt genau einen neuen Wortlaut. Unveränderte Vorschriften werden geteilt.
- Jeder frühere Kenntnisstand bleibt abrufbar, künftige Fassungen sind gekennzeichnet.
- Ein gescheiterter Abruf wird festgehalten und hält die übrigen Rechtsakte nicht auf.
- Eine Entscheidung ist nur einmal gespeichert, auch wenn mehrere Suchbegriffe sie finden.
- Zitate wie „§ 28 Abs. 2 VVG“ oder „Art. 22 DSGVO“ führen zur richtigen Vorschrift. Zweifelhafte Treffer nennen ihren Grund.
- Zieht die Quelle eine Entscheidung zurück, ist ihr Text gelöscht. Kennung, Prüfsumme und Zeitpunkt bleiben.

## Abruf

```bash
python3 -m backend.jobs.legal_import
```

```bash
python3 -m backend.jobs.legal_decisions
```

Der erste Befehl holt die Rechtsakte, mit Kürzeln nur einzelne, etwa `vvg dsgvo`. Der zweite holt Entscheidungen, mit `ris` nur die der Bundesgerichte, mit `eu` nur die des Gerichtshofs. Der erste Abruf dauert rund zwei Minuten für die Rechtsakte und fünf für die Entscheidungen, zusammen etwa 60 MB. Beide laufen nur auf Befehl, die tägliche Ausführung ist Teil 4. Gesendet werden Adressen, Kennungen und Suchbegriffe aus dem Quellenregister, keine eigenen Daten. Verweise auf andere als die eingetragenen Anbieter werden abgelehnt, der Abruf ist immer verschlüsselt.

## Bestand

Das Quellenregister `legal/register.py` nennt Anbieter, Nutzungsbedingungen, Lücken und Verbindlichkeit.

| Rechtsraum | Rechtsakte | Quelle |
| --- | --- | --- |
| Deutschland | VVG, VVG-InfoV, VAG, VersVermV, VersStG, BDSG, BGB in Auszügen (§§ 104 bis 218, 241 bis 432, 823 bis 853) | Gesetze im Internet |
| EU | Solvency II und delegierte Verordnung, IDD, Klauselrichtlinie, DSGVO, DORA, KI-Verordnung | Amt für Veröffentlichungen der EU |

Der [Rechtshinweis von EUR-Lex](https://eur-lex.europa.eu/content/legal-notice/legal-notice.html?locale=de) erlaubt die Weiterverwendung der Rechtsdokumente, auch kommerziell (geprüft am 24. Dezember 2026). Deutsche Entscheidungen und amtliche Leitsätze sind nach § 5 UrhG nicht geschützt. Einzelne Dokumente können besondere Bedingungen haben.

Ein weiterer Rechtsakt dieser Anbieter braucht nur einen Eintrag im Register. Die Auswahl der BGB-Abschnitte ist ein Vorschlag und fachlich zu bestätigen.

## Entscheidungen

| Quelle | Auswahl | Bestand am 24. Dezember 2026 |
| --- | --- | --- |
| Rechtsinformationen des Bundes | Suchbegriffe in `DECISION_SEARCHES`, vor allem VVG, Haftpflichtversicherung und Datenschutz | 1333, davon 1285 BGH, 26 BVerfG, 22 BFH |
| Amt für Veröffentlichungen der EU | Urteile und Beschlüsse, die einen beobachteten EU-Rechtsakt auslegen | 285, davon 42 ohne deutschen Text |

- **Auswahl:** Entscheidungen ab 2010 (Bund) und 2000 (EU). Oberlandes- und Landgerichte fehlen. Die Suchbegriffe sind ein Vorschlag und fachlich zu bestätigen.
- **Zuordnung:** Normangaben des Gerichts oder Amts (`source`) und im Text erkannte Zitate (`text`) sind getrennt gespeichert. Zugeordnet wird nur, wenn der Rechtsakt beim Zitat steht. „§ 28 Abs. 2“ ohne Gesetz und Kommentarstellen wie „Prölss/Martin, VVG § 28 Rn. 5“ zählen nicht.
- **Unklar** sind Zitate bestimmter, meist früherer Fassungen (`old`), Entscheidungen vor Inkrafttreten des heutigen Gesetzes (`before`) und in EuGH-Verfahren aus anderen Staaten deutsche Gesetzesnamen (`foreign`). So kann „Bürgerliches Gesetzbuch“ dort das slowakische meinen.
- **Güte:** In 266 geprüften Entscheidungen fand die Texterkennung 363 von 398 Normangaben des Gerichts wieder (91 %). Eine Stichprobe von 36 Treffern war richtig zugeordnet. Das ersetzt keine juristische Prüfung.
- **Regeln:** Jedes Zitat trägt die Regelversion `citations.VERSION`. Nach einer Änderung wertet der nächste Lauf alle gespeicherten Texte neu aus, ohne sie erneut abzurufen.
- **Änderungen:** Der Bund führt ein Änderungsprotokoll. Der Lauf liest es tageweise ab dem letzten vollständigen Lauf, weil der Anbieter längere Zeiträume nicht zuverlässig beantwortet. Bei der EU zeigt der Bearbeitungsstand eine Änderung. Scheitert ein Dokument, bleibt der Beginn stehen und der nächste Lauf holt den Zeitraum nach.
- **Rückruf:** Der Text aller Fassungen wird gelöscht und in der Datei überschrieben (`secure_delete`). Sicherungskopien von `data/legal.db` sind davon nicht erfasst und gesondert zu behandeln.
- **Grenzen:** Rechtskraft und Überholung durch spätere Entscheidungen werden nicht geprüft. Für die EU gibt es noch keinen Rückruf, weil das Verzeichnis keine Löschungen meldet.
- **Anbieter:** Der Bund erlaubt etwa 600 Abrufe je Minute, der Lauf bleibt bei höchstens 400 und wartet nach Status 429. Der Dienst ist im Testbetrieb. Adresse, Format und Lizenz können sich ändern.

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
| `modules/law_compliance_reporting/legal/decisions.py` | Zerlegung von Entscheidungen in Abschnitte und Randnummern |
| `modules/law_compliance_reporting/legal/citations.py` | Erkennung und Zuordnung zitierter Vorschriften |
| `modules/law_compliance_reporting/legal/decision_repository.py` | SQL für Entscheidungen, Zitate und Rückrufe |
| `jobs/legal_web.py` | Netzabruf, erlaubte Anbieter, Abrufgrenze |
| `jobs/legal_import.py` | Abruf der Rechtsakte |
| `jobs/legal_decisions.py` | Abruf der Entscheidungen, Änderungen und Rückrufe |
| `webapp/internal-workspace/legal.mjs`, `legal-decisions.mjs` | Ansicht **Rechtsdatenbank** unter `/intern` |

Ändert sich die Zerlegung, ist `formats.VERSION` oder `decisions.VERSION` zu erhöhen. Dann wird auch eine unveränderte Quelle neu gelesen. Ergibt sich dabei ein anderer Text, entsteht eine neue Fassung.

| Tabelle | Inhalt |
| --- | --- |
| `legal_acts` | Rechtsakt mit Quelle und Kennung |
| `legal_act_versions` | Fassung mit Titel, Stand, Gültigkeit, Prüfsumme, Adresse |
| `legal_provision_versions` | Wortlaut einer Vorschrift, je Inhalt einmal |
| `legal_act_version_provisions` | Reihenfolge der Vorschriften einer Fassung |
| `legal_fetches` | Jeder Abruf mit Ergebnis `new`, `unchanged` oder `failed` |
| `legal_decisions` | Entscheidung mit Quelle und Stand des letzten Abrufs |
| `legal_decision_versions` | Fassung mit Gericht, Datum, Aktenzeichen, ECLI und Prüfsumme |
| `legal_decision_passages` | Text je Abschnitt und Randnummer |
| `legal_decision_norms` | Normangaben der Quelle, unverändert |
| `legal_citation_runs`, `legal_citations` | Auswertung je Regelversion mit zugeordneten Vorschriften |
| `legal_decision_withdrawals` | Rückrufe |
| `legal_decision_runs` | Jeder Lauf mit Ergebnis `complete`, `partial` oder `failed` |

## Schnittstelle

Nur lesend, für die Rolle `internal`:

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/internal/legal/acts` | Alle Rechtsakte mit Stand, letztem Abruf und Quellen |
| GET | `/api/internal/legal/acts/{id}` | Fassungen und Vorschriften. `on` wählt den Tag, `known` den Kenntnisstand mit Zeitzone |
| GET | `/api/internal/legal/acts/{id}/provisions/{key}` | Alle Wortlaute einer Vorschrift, etwa `vvg` und `p28` oder `dsgvo` und `art22` |
| GET | `/api/internal/legal/acts/{id}/provisions/{key}/decisions` | Entscheidungen zu einer Vorschrift, angegebene vor zitierten, unklare zuletzt. `page` blättert |
| GET | `/api/internal/legal/decisions` | Suche mit `q` in Aktenzeichen, ECLI, Titel und Leitsatz, dazu `court` und `page` |
| GET | `/api/internal/legal/decisions/{id}` | Entscheidung mit Randnummern und genannten Vorschriften |

## Entscheidung und Zielsystem

Die Rechtsdaten liegen getrennt vom Vertragsbestand, weil sie keine Kundendaten enthalten und andere Laufzeiten haben. SQLite reicht lokal aus.

- **Ziel:** eigenes Schema in PostgreSQL.
- **Auslöser:** Umzug des Vertragsbestands nach PostgreSQL, mehrere Server oder eine Volltextsuche, die SQLite messbar nicht mehr schafft.
- **Betroffen:** `legal_store.py`, `legal/repository.py`, `legal/decision_repository.py` und der Datenbank-Explorer. Abruf, Zerlegung und API bleiben.
- **Migration:** Tabellen mit Kennungen und Zeitstempeln unverändert übernehmen, Prüfsummen neu berechnen und vergleichen.
- **Abnahme:** `tests/test_rechtsdatenbank.py` und `tests/test_entscheidungen.py` laufen gegen das Zielsystem, Zahl und Prüfsummen der Fassungen stimmen überein.
