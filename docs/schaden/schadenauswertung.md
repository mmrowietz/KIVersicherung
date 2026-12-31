# Automatische Auswertung von Schadenangaben (geplant)

**Stand: Entwurf vom 24. Dezember 2026, nicht umgesetzt.** Es gibt dafür keinen Code, keine Tabellen und keine Anbindung an einen KI-Dienst. Dieses Dokument legt die Schnittstellen fest, auf die Teil 1 der [Schadenbearbeitung](schadenmeldung.md) vorbereitet ist.

## Ziel

Auf den Angaben des Kunden laufen automatische Auswertungen. Ihre Ergebnisse werden für die Sachbearbeitung aufbereitet.

- **Informationsextraktion:** strukturierte Angaben aus dem Freitext, etwa Hergang, Ort, Beteiligte, beschädigte Gegenstände und Beträge.
- **Deckungseinschätzung:** je Teilschaden, ob der Tarif ihn deckt, welche Leistungsversprechen dafür relevant sind und warum sie ihn decken oder nicht.
- **Modellierung:** weitere Einschätzungen aus diesen Angaben, etwa Schadenart, erwartete Höhe, Aufteilung in Teilschäden, Vollständigkeit oder Prüfbedarf.
- **Aufbereitung:** Zusammenfassung, offene Fragen und Vorschläge mit Verweis auf die Textstelle.

Regelbasierte Verfahren, statistische Modelle und KI-Dienste nutzen dieselben Schnittstellen.

## Grundsätze

1. Eine Auswertung schlägt vor, ein Mensch entscheidet. Sie ändert weder Zuordnung noch Stand, Entscheidung oder Zahlung.
2. Schadenmeldung und Bearbeitung funktionieren auch ohne Auswertung, bei Ausfall, Verzögerung oder unbrauchbarem Ergebnis.
3. Jedes Ergebnis verweist auf Eingabe, Verfahren und Version. Frühere Ergebnisse bleiben erhalten.
4. Text des Kunden ist für ein Modell immer Inhalt, nie Anweisung. Ergebnisse werden gegen ein festes Schema geprüft und vor der Anzeige maskiert.
5. Übergeben wird nur, was das Verfahren braucht. Kundennummer, Name, Anschrift und Kontodaten gehören nicht dazu. Freitext kann trotzdem Angaben zu Personen enthalten.
6. Kunden sehen keine Ergebnisse. Ob und wie sie über den Einsatz informiert werden, ist vor der Umsetzung rechtlich zu klären.

## Ablauf

```text
Meldung oder Ergänzung gespeichert
  -> Lauf findet Angaben ohne Ergebnis für Verfahren und Version
  -> Eingabe zusammenstellen und Prüfsumme bilden
  -> Extraktion -> Deckungseinschätzung -> Modellierung
  -> Schema prüfen, Lauf und Befunde speichern
  -> Aufbereitung in der internen Schadenansicht
  -> Person übernimmt, berichtigt oder verwirft
  -> Übernahme läuft über den vorhandenen Vorgang, etwa die Zuordnung
```

Der Lauf arbeitet getrennt von der Meldung in eigenen Transaktionen. Während eines Aufrufs nach außen ist keine Datenbanktransaktion offen.

## Geplante Schnittstellen

Die Fachlogik kennt nur diese Verträge. Ein Anbieter wird in einem Adapter angebunden.

### Eingabe `ClaimAnalysisInput`

| Feld | Inhalt |
| --- | --- |
| `schema_version` | Version dieses Vertrags |
| `claim_id` | Interne Kennung, nicht die Schadennummer |
| `statements` | Liste aus `statement_id`, `kind`, `text`, `location`, `recorded_at` |
| `items` | Teilschäden aus `item_id`, `position`, `damage_kind`, `description`, `claimant`, `estimated_amount` |
| `assignment` | `assignment_id`, `occurred_on`, `product_id`, `product_version` |
| `assessments` | Ergebnis der regelbasierten Deckungsprüfung je Teilschaden, mit Grund |
| `coverage_terms` | Leistungsversprechen des Tarifs am Schadentag: `term_id`, `version`, `coverage_id`, `kind` (`promise`, `exclusion`, `condition`), `text`, `limit` |
| `damage_kinds` | Zulässige Schadenarten der Produktversion |
| `input_sha256` | Prüfsumme über den Inhalt |

### Verfahren

| Schnittstelle | Aufruf | Ergebnis |
| --- | --- | --- |
| `ClaimExtractor` | `extract(input)` | `ExtractionResult` mit Befunden |
| `CoverageAssessor` | `assess_coverage(input, extraction)` | `CoverageResult` mit einer Einschätzung je Teilschaden |
| `ClaimModel` | `assess(input, extraction)` | `ModelResult` mit Einschätzungen |

Jedes Verfahren beschreibt sich mit `analyzer_id`, `version`, `kind` (`rules`, `statistical`, `ai`) und `sends_data_externally`. Die Produktversion legt fest, welche Verfahren je Schadenart erlaubt sind.

### Befund und Einschätzung

| Feld | Inhalt |
| --- | --- |
| `code` | Kennung aus einem festen Katalog, etwa `incident_place` oder `expected_amount` |
| `value` | Wert im Typ des Katalogs. Beträge sind Dezimaltexte mit Währung. |
| `confidence` | 0 bis 1 oder leer, wenn das Verfahren keine Sicherheit angibt |
| `source` | `statement_id` mit Beginn und Ende der Textstelle, bei Einschätzungen die verwendeten Befunde |
| `explanation` | Kurze Begründung für die Sachbearbeitung |

Ein Befund ohne passende Textstelle wird verworfen. „Nicht angegeben“ ist ein gültiges Ergebnis und wird nicht geschätzt.

### Deckungseinschätzung

Vorgabe vom 24. Dezember 2026: Die Auswertung schätzt die Deckung ein, nennt die relevanten Leistungsversprechen und begründet, warum diese den Schaden decken.

| Feld | Inhalt |
| --- | --- |
| `item_id` | Bewerteter Teilschaden |
| `opinion` | `covered`, `partly_covered`, `not_covered` oder `unclear` |
| `terms` | Relevante Leistungsversprechen, Ausschlüsse und Bedingungen: `term_id`, `version`, wörtliche Textstelle, `effect` (`supports`, `limits`, `excludes`) und `reasoning` |
| `facts` | Verwendete Befunde und Textstellen aus den Angaben des Kunden |
| `reasoning` | Gesamtbegründung: Welche Tatsache erfüllt welche Zusage, und welcher Ausschluss greift nicht |
| `open_questions` | Fehlende Angaben, von denen das Ergebnis abhängt |
| `confidence` | 0 bis 1 oder leer |

- Genannt werden dürfen nur Leistungsversprechen aus `coverage_terms`. Eine unbekannte Kennung oder abweichende Textstelle macht die Ausgabe ungültig.
- `covered` ohne mindestens ein stützendes Leistungsversprechen ist ungültig, ebenso `not_covered` ohne Ausschluss oder Begründung, warum keine Zusage passt.
- Fehlen entscheidende Angaben, lautet das Ergebnis `unclear` mit offenen Fragen.
- Die regelbasierte Deckungsprüfung bleibt maßgeblich dafür, ob am Schadentag überhaupt Schutz bestand. Die Einschätzung kann ihr widersprechen, aber nichts daran ändern. Ein Widerspruch wird der Sachbearbeitung angezeigt.

### Aufbereitung

`GET /api/internal/claims/{id}/analysis` liefert Zusammenfassung, Befunde, Einschätzungen, offene Fragen und je Teilschaden die Deckungseinschätzung mit Leistungsversprechen, Kundenangabe und Begründung nebeneinander, dazu Verfahren und Zeitpunkt. `POST /api/internal/claims/{id}/analysis/reviews` speichert je Befund `accepted`, `corrected` oder `rejected` mit Person und Begründung. Im Kundenbereich gibt es keine dieser Routen.

## Geplante Daten

| Tabelle | Inhalt |
| --- | --- |
| `claim_analysis_runs` | Schaden, Verfahren, Version, Eingabe mit Prüfsumme, Ergebnis (`completed`, `failed`, `rejected_output`), Dauer, Kosten, Fehlergrund |
| `claim_analysis_findings` | Befunde und Einschätzungen eines Laufs |
| `claim_analysis_coverage_terms` | Je Deckungseinschätzung die genannten Leistungsversprechen mit Version, Wirkung und Begründung |
| `claim_analysis_reviews` | Entscheidung der Sachbearbeitung je Befund und Einschätzung |

Ein Ergebnis je Prüfsumme, Verfahren und Version ist eindeutig, ein wiederholter Lauf wertet nichts doppelt aus. Fehlversuche werden begrenzt wiederholt. Alle Tabellen werden nur ergänzt und gehören mit ihren Texten in den [Personenbezugskatalog](../recht/auskunft-loeschung.md).

## Was Teil 1 bereits vorbereitet

- Kundenangaben sind unveränderlich und haben je Eintrag eine eigene Kennung (`claim_statements.id`). Ein Befund kann genau darauf verweisen.
- Feststellungen stehen getrennt davon (`claim_assignments`). Ein übernommener Vorschlag wird eine neue, begründete Zuordnung.
- Teilschäden sind eine eigene Ebene (`claim_items`). Einschätzungen beziehen sich genau auf einen Teilschaden, eine vorgeschlagene Aufteilung wird als Nachmeldung übernommen.
- Jede Deckungsprüfung hält Produktversion und Leistung fest (`claim_item_assessments`). Daraus ergeben sich die Leistungstexte, die am Schadentag galten.
- Seit Teil 2 entscheidet eine Person je Teilschaden mit Begründung ([Schadenentscheidung](schadenentscheidung.md)). Eine Einschätzung kann dort angezeigt werden, sie ersetzt die Entscheidung nicht.
- Schadenarten sind je Sparte ein fester Katalog und taugen als Zielwerte.
- Prozessdefinition und Datenbankspezifikation führen den Schritt `analysis` als geplant. Kein anderer Schritt hängt davon ab.

## Voraussetzung: Leistungstexte im Tarif

Umgesetzt für `demo-4`, siehe [Leistungen und Bedingungen](../vertrag/leistungen-bedingungen.md). Ältere Tarife enthalten je Leistung nur Titel, eine kurze Beschreibung und eine Grenze. Für sie lässt sich keine Deckung begründen. Vor der Deckungseinschätzung braucht jede Produktversion einzelne Leistungsversprechen, Ausschlüsse und Bedingungen mit eigener Kennung, Text und Bezug zur Leistung. Sie werden mit der Produktversion versioniert und danach nicht mehr geändert. Die Texte liefert die Produktverantwortung, sie werden nicht von der KI verfasst.

## Abnahmetests für die Umsetzung

- Jede Deckungseinschätzung nennt nur Leistungsversprechen, die am Schadentag galten, und zitiert sie wörtlich.
- Ein Ausschluss, der im Text greift, führt nicht zu `covered`. Fehlende Angaben führen zu `unclear`.
- Ausfall, Zeitüberschreitung und ungültige Ausgabe verändern keinen Schaden und bleiben im Protokoll.
- Anweisungen im Kundentext ändern weder Schema noch Verfahren und lösen nichts aus.
- Wiederholte und parallele Läufe speichern je Eingabe, Verfahren und Version ein Ergebnis.
- Jeder angezeigte Befund verweist auf eine vorhandene Textstelle.
- Nach der Löschung enthält keine Auswertung mehr Kundentext.
- Die Trefferquote wird auf fiktiven, von Hand bewerteten Meldungen gemessen, bevor ein Verfahren angezeigt wird. Maßstab sind auch hier [Frontier-Modelle](../ki/ki-agent.md#benchmark-mit-frontier-modellen), mit denselben fiktiven Meldungen.

## Architekturentscheidung

Die Schnittstellen sind geplant, aber nicht als leere Klassen angelegt. Ohne ein erstes Verfahren ließe sich nicht prüfen, ob sie passen. Als erste Umsetzung bietet sich ein lokales, regelbasiertes Verfahren an. Es kostet nichts, gibt keine Daten weiter und dient später als Vergleich für einen KI-Dienst.

| Thema | Lokal zuerst | Ziel |
| --- | --- | --- |
| Verfahren | Regeln im Projekt | KI-Dienst oder selbst betriebenes Modell hinter demselben Adapter |
| Ausführung | Lauf über `python3 -m backend.jobs` | Eigener Worker, sobald Laufzeit oder Menge den Tageslauf stören |
| Auslöser des Wechsels | – | Entscheidung E13 und ein messbar besseres Ergebnis als die Regeln |
| Datenmigration | – | Keine, Ergebnisse tragen Verfahren und Version |

## Entscheidung E13 vom 31. Dezember 2026

- KI wertet Schadenangaben in drei Stufen aus: Angaben aus dem Text ziehen, Deckung einschätzen, für die Sachbearbeitung aufbereiten.
- Die KI schlägt nur vor und belegt jeden Vorschlag mit der Textstelle. Eine Person entscheidet.
- Eigenes Modell, Messung vor dem Einsatz, zunächst nur erfundene Fälle. Kundendaten gehen an keinen externen Anbieter (E53). Gemietet wird vorerst nichts (E10d).
- Freigabe, Überwachung und Abschaltung verantwortet die Rolle `management`.

## Noch zu klären

- Welche weiteren Einschätzungen neben der Deckung modelliert werden und welche Bearbeitungszeit gilt.
- Welche Pflichten aus Datenschutzrecht und KI-Verordnung folgen. Das ist rechtlich zu prüfen. Fälle mit Gesundheitsdaten erhalten bis dahin keine KI-Aufbereitung (E36).
