# Automatische Auswertung von Schadenangaben (geplant)

**Stand: Entwurf vom 24. Dezember 2026, nicht umgesetzt.** Es gibt dafür keinen Code, keine Tabellen und keine Anbindung an einen KI-Dienst. Dieses Dokument legt die Schnittstellen fest, auf die Teil 1 der [Schadenbearbeitung](schadenmeldung.md) vorbereitet ist.

## Ziel

Auf den Angaben des Kunden laufen automatische Auswertungen. Ihre Ergebnisse werden für die Sachbearbeitung aufbereitet.

- **Informationsextraktion:** strukturierte Angaben aus dem Freitext, etwa Hergang, Ort, Beteiligte, beschädigte Gegenstände und Beträge.
- **Modellierung:** Einschätzungen aus diesen Angaben, etwa Schadenart, erwartete Höhe, Vollständigkeit oder Prüfbedarf.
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
  -> Extraktion -> Modellierung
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
| `statements` | Liste aus `statement_id`, `kind`, `text`, `location`, `claimant`, `estimated_amount`, `recorded_at` |
| `assignment` | `assignment_id`, `occurred_on`, `damage_kind`, `product_id`, `product_version`, `coverage_limit` |
| `damage_kinds` | Zulässige Schadenarten der Produktversion |
| `input_sha256` | Prüfsumme über den Inhalt |

### Verfahren

| Schnittstelle | Aufruf | Ergebnis |
| --- | --- | --- |
| `ClaimExtractor` | `extract(input)` | `ExtractionResult` mit Befunden |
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

### Aufbereitung

`GET /api/internal/claims/{id}/analysis` liefert Zusammenfassung, Befunde, Einschätzungen, offene Fragen, Verfahren und Zeitpunkt. `POST /api/internal/claims/{id}/analysis/reviews` speichert je Befund `accepted`, `corrected` oder `rejected` mit Person und Begründung. Im Kundenbereich gibt es keine dieser Routen.

## Geplante Daten

| Tabelle | Inhalt |
| --- | --- |
| `claim_analysis_runs` | Schaden, Verfahren, Version, Eingabe mit Prüfsumme, Ergebnis (`completed`, `failed`, `rejected_output`), Dauer, Kosten, Fehlergrund |
| `claim_analysis_findings` | Befunde und Einschätzungen eines Laufs |
| `claim_analysis_reviews` | Entscheidung der Sachbearbeitung je Befund |

Ein Ergebnis je Prüfsumme, Verfahren und Version ist eindeutig, ein wiederholter Lauf wertet nichts doppelt aus. Fehlversuche werden begrenzt wiederholt. Alle Tabellen werden nur ergänzt und gehören mit ihren Texten in den [Personenbezugskatalog](auskunft-loeschung.md).

## Was Teil 1 bereits vorbereitet

- Kundenangaben sind unveränderlich und haben je Eintrag eine eigene Kennung (`claim_statements.id`). Ein Befund kann genau darauf verweisen.
- Feststellungen stehen getrennt davon (`claim_assignments`). Ein übernommener Vorschlag wird eine neue, begründete Zuordnung.
- Schadenarten sind je Sparte ein fester Katalog und taugen als Zielwerte.
- Prozessdefinition und Datenbankspezifikation führen den Schritt `analysis` als geplant. Kein anderer Schritt hängt davon ab.

## Abnahmetests für die Umsetzung

- Ausfall, Zeitüberschreitung und ungültige Ausgabe verändern keinen Schaden und bleiben im Protokoll.
- Anweisungen im Kundentext ändern weder Schema noch Verfahren und lösen nichts aus.
- Wiederholte und parallele Läufe speichern je Eingabe, Verfahren und Version ein Ergebnis.
- Jeder angezeigte Befund verweist auf eine vorhandene Textstelle.
- Nach der Löschung enthält keine Auswertung mehr Kundentext.
- Die Trefferquote wird auf fiktiven, von Hand bewerteten Meldungen gemessen, bevor ein Verfahren angezeigt wird.

## Architekturentscheidung

Die Schnittstellen sind geplant, aber nicht als leere Klassen angelegt. Ohne ein erstes Verfahren ließe sich nicht prüfen, ob sie passen. Als erste Umsetzung bietet sich ein lokales, regelbasiertes Verfahren an. Es kostet nichts, gibt keine Daten weiter und dient später als Vergleich für einen KI-Dienst.

| Thema | Lokal zuerst | Ziel |
| --- | --- | --- |
| Verfahren | Regeln im Projekt | KI-Dienst oder selbst betriebenes Modell hinter demselben Adapter |
| Ausführung | Lauf über `python3 -m backend.jobs` | Eigener Worker, sobald Laufzeit oder Menge den Tageslauf stören |
| Auslöser des Wechsels | – | Entscheidung E13 und ein messbar besseres Ergebnis als die Regeln |
| Datenmigration | – | Keine, Ergebnisse tragen Verfahren und Version |

## Offene Entscheidungen (E13)

- Welche Angaben sollen zuerst extrahiert und welche Einschätzungen modelliert werden?
- Darf Kundentext an einen externen Dienst gehen, und in welcher Region muss er verarbeitet werden? Personenschäden enthalten oft Gesundheitsdaten.
- Welches Budget und welche Bearbeitungszeit gelten?
- Wer verantwortet Freigabe, Überwachung und Abschaltung eines Verfahrens?
- Welche Pflichten folgen aus Datenschutzrecht und KI-Verordnung? Das ist rechtlich zu prüfen.
