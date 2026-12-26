# Datenbank-Explorer

Der Explorer zeigt die Datenbanken als Karte. 75 Tabellen der Vertragsdatenbank sind dafür in zehn fachliche Bereiche geteilt.

## Abnahme

- Die Webapp zeigt die verfügbaren lokalen Datenbanken und ihre Tabellen.
- Tabellen zeigen Spalten, Datentypen, Primärschlüssel und Fremdschlüssel.
- Eine Karte zeigt alle Datenbanken mit ihren Bereichen und den Beziehungen dazwischen.
- Jede Tabelle gehört zu genau einem Bereich. Neue Tabellen ohne Zuordnung bleiben sichtbar, und ein Test schlägt fehl.
- Ein Bereich zeigt seine Tabellen als Diagramm und nach Inhalt gruppiert.
- Karte und Diagramm sind mit Maus und Tastatur bedienbar.
- Datensätze lassen sich seitenweise anzeigen und innerhalb einer Tabelle filtern.
- JSON-Inhalte und bitemporale Intervalle bleiben lesbar.
- Fehlende Datenbanken werden angezeigt, ohne sie durch den Explorer anzulegen.
- Der Explorer bietet ausschließlich lesenden Zugriff auf die bekannten lokalen Datenbanken.
- Tests prüfen Katalog, Seitennavigation, Filter und fehlende Dateien.

## Bereiche

| Bereich | Inhalt | Tabellen |
| --- | --- | --- |
| Kunden | Kunde, Änderungen der Merkmale, Zusammenführung | 6 |
| Angebote und Anträge | Angebot, Antrag, Berechnung, Zuordnung zum Kunden | 9, dazu 1 in `calculations.db` |
| Verträge | Police, Versionen, Zeitintervalle, Beiträge, Zahlweise | 5 |
| Änderung und Beendigung | [Änderungsschlüssel](aenderungsschluessel.md), [Prüfungen](aenderungspruefungen.md), Vertragsänderungen, Beitragsanpassung, Kündigungsvorschläge, Todesfall | 12 |
| Rechnung und Zahlung | Rechnungen, Raten, Mandate, Zahlungen | 6 |
| Mahnung | Mahnverfahren, Stufen, Sperren | 6 |
| Schäden | Meldung, Prüfung, Reserve, Zahlung | 12 |
| Dokumente und Versand | Dokumente und Zustellung | 4 |
| Datenschutz | Auskunft, Sperre, Löschläufe | 7 |
| Ereignisse und Tageslauf | Vertragsereignisse, Auswertung, Läufe | 8 |
| Marktkatalog | [Quellen, Tarife anderer Versicherer und Abrufe](marktkatalog.md) | 11 in `market.db` |
| Aufsicht und Recht | [Rechtsakte](rechtsdatenbank.md), Fassungen, Abrufe, Entscheidungen mit Zitaten und Rückrufen, Aufsichtspositionen mit eigener Einordnung, Interpretationen mit Belegstellen, Prüfaufträge und Befunde, Aufträge und Messungen des [KI-Agenten](ki-agent.md) | 39 in `legal.db` |

Innerhalb eines Bereichs sind die Tabellen nach Datenbestand gruppiert. Die Zuordnung steht in `backend/database/specifications/areas.py`. Ein Bereich nennt Datenbestände aus `datasets.py`, keine einzelnen Tabellen. Konten, geplante Bestände und Produkte im Programmcode haben ebenfalls einen Bereich, erscheinen im Explorer aber nicht als Tabellen.

## Darstellung

- Linien stehen für Fremdschlüssel. In der Karte sind sie je Bereichspaar zusammengefasst, dickere Linien bedeuten mehr verweisende Tabellen.
- Im Diagramm steht eine Tabelle unter den Tabellen, auf die sie verweist. Verweise in andere Bereiche nennt sie als Text.
- Beziehungen ohne Fremdschlüssel fehlen, etwa die Vertragskennung in den Ereignissen.
- `auth.db` und `experiments.db` erscheinen nur mit Namen. Der Explorer öffnet sie nicht.

## Nutzung

Die Webapp starten und in der Seitenleiste **Datenbank-Explorer** öffnen. In der Karte einen Bereich und anschließend eine Tabelle auswählen. Die Suche findet Tabellen in allen Bereichen, auf Wunsch nur solche mit Daten. Die Tabellenstruktur enthält Spaltentypen, Primärschlüssel und Fremdschlüssel. Die Datensatzsuche durchsucht die Spalten der ausgewählten Tabelle. Ergebnisse werden in Seiten mit je 25 Zeilen angezeigt.

JSON-Felder lassen sich aufklappen. In `policy_time_intervals` stehen die vier technischen und fachlichen Intervallgrenzen. Ein leeres SQL-Feld erscheint als `NULL`. Die Vertragsansicht unter **Neuanträge** bietet zusätzlich eine fachliche Zeitabfrage.

## API

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/technical/database` | Bekannte Datenbanken und Verfügbarkeit, unter `closed` die nicht einsehbaren |
| GET | `/api/technical/database/{id}/tables` | Tabellen mit `area` und `dataset`, Spalten, Beziehungen und Zeilenzahlen, dazu die Bereiche |
| GET | `/api/technical/database/{id}/tables/{name}` | Datensätze mit `page`, `size` und `q` |

`page` beginnt bei 1. `size` liegt zwischen 1 und 100. `q` erlaubt bis zu 200 Zeichen. Die Groß- und Kleinschreibung der SQLite-Suche folgt den SQLite-Standardfunktionen.

## Lokaler Umfang

Der Explorer kennt `data/automation.db`, `data/calculations.db`, `data/legal.db` und `data/market.db`. Fehlende Dateien werden nicht erzeugt. Die Datenbanken werden im Lesemodus geöffnet. Änderungen erfolgen weiterhin über die fachlichen Prozesse. Es gibt keine freie SQL-Eingabe.

Der lokale Arbeitsplatz kann gespeicherte Fachdaten anzeigen. Für einen Einsatz mit echten Kundendaten sind Berechtigungen und ein geeignetes Betriebskonzept noch zu klären.

Alle Anwendungstabellen enthalten technische und fachliche Zeitgrenzen. Die Bedeutung je Tabelle steht in [temporalitaet-tabellen.md](temporalitaet-tabellen.md).
