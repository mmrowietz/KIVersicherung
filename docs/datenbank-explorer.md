# Datenbank-Explorer

## Abnahme

- Die Webapp zeigt die verfügbaren lokalen Datenbanken und ihre Tabellen.
- Tabellen zeigen Spalten, Datentypen, Primärschlüssel und Fremdschlüssel.
- Datensätze lassen sich seitenweise anzeigen und innerhalb einer Tabelle filtern.
- JSON-Inhalte und bitemporale Intervalle bleiben lesbar.
- Fehlende Datenbanken werden angezeigt, ohne sie durch den Explorer anzulegen.
- Der Explorer bietet ausschließlich lesenden Zugriff auf die bekannten lokalen Datenbanken.
- Tests prüfen Katalog, Seitennavigation, Filter und fehlende Dateien.

## Nutzung

Die Webapp starten und in der Seitenleiste **Datenbank-Explorer** öffnen. Eine vorhandene Datenbank und anschließend eine Tabelle auswählen. Die Tabellenstruktur enthält Spaltentypen, Primärschlüssel und Fremdschlüssel. Die Datensatzsuche durchsucht die Spalten der ausgewählten Tabelle. Ergebnisse werden in Seiten mit je 25 Zeilen angezeigt.

JSON-Felder lassen sich aufklappen. In `policy_time_intervals` stehen die vier technischen und fachlichen Intervallgrenzen. Ein leeres SQL-Feld erscheint als `NULL`. Die Vertragsansicht unter **Neuanträge** bietet zusätzlich eine fachliche Zeitabfrage.

## API

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/technical/database` | Bekannte Datenbanken und Verfügbarkeit |
| GET | `/api/technical/database/{id}/tables` | Tabellen, Spalten, Beziehungen und Zeilenzahlen |
| GET | `/api/technical/database/{id}/tables/{name}` | Datensätze mit `page`, `size` und `q` |

`page` beginnt bei 1. `size` liegt zwischen 1 und 100. `q` erlaubt bis zu 200 Zeichen. Die Groß- und Kleinschreibung der SQLite-Suche folgt den SQLite-Standardfunktionen.

## Lokaler Umfang

Der Explorer kennt `data/automation.db` und `data/calculations.db`. Fehlende Dateien werden nicht erzeugt. Die Datenbanken werden im Lesemodus geöffnet. Änderungen erfolgen weiterhin über die fachlichen Prozesse. Es gibt keine freie SQL-Eingabe.

Der lokale Arbeitsplatz kann gespeicherte Fachdaten anzeigen. Für einen Einsatz mit echten Kundendaten sind Berechtigungen und ein geeignetes Betriebskonzept noch zu klären.

Alle Anwendungstabellen enthalten technische und fachliche Zeitgrenzen. Die Bedeutung je Tabelle steht in [temporalitaet-tabellen.md](temporalitaet-tabellen.md).
