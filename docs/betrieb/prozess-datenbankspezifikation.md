# Datenbankverhalten der Prozesse

## Abnahme

- Jeder Schritt jedes katalogisierten Prozesses besitzt eine maschinenlesbare Datenbankspezifikation.
- Die Spezifikation beschreibt gelesene und geschriebene Daten, Historisierung, Transaktionsgrenzen, fachliche Bedingungen und Ereignisse.
- Geplante und bereits umgesetzte Abläufe sind erkennbar. Die Bibliothek führt selbst keine Datenbankoperationen aus.
- Eine Prüfung erkennt fehlende Schritte und unbekannte Datenbestände. Die Prozessansicht zeigt die Spezifikation je Schritt.
- Weitere fachliche Abläufe außerhalb des Prozesskatalogs können mit derselben Bibliothek beschrieben werden.

## Aufbau

Die Bibliothek liegt unter `backend/database/specifications/`. `types.py` enthält die unveränderlichen Datentypen und die Funktion `step`. `datasets.py` verbindet fachliche Datenbestände mit den heutigen Tabellen. `catalog.py` prüft und veröffentlicht die Spezifikationen. Die Datenbanktabellen bleiben Eigentum der Fachmodule.

Jeder katalogisierte Prozess besitzt neben `definition.py` eine `database_spec.py`. Die dortige Konstante `SPEC` beschreibt dieselben Schritt-IDs. Operative Abläufe außerhalb der Prozessgrafik stehen in `operations.py`. Ihr Status zeigt, ob sie umgesetzt, teilweise umgesetzt oder geplant sind.

## Begriffe

| Angabe | Bedeutung |
| --- | --- |
| `read` | Fachlichen Datenstand lesen |
| `append` | Neues Faktum oder neue Version ergänzen |
| `revise` | Veränderlichen Bearbeitungsstand ändern |
| `project` | Abgeleitete Sicht aktualisieren oder neu aufbauen |
| `read_only` | Nur lesende Arbeit |
| `atomic` | Zusammengehörige Änderungen in einer Transaktion |
| `separate` | Separater Vorgang mit eigener Grenze |
| `planned` | Transaktion noch zu entwerfen |
| `implemented`, `partial`, `planned` | Umsetzungsstand des fachlichen Schritts |

Die Historienangabe am Datenbestand beschreibt seine Speicherung. `bitemporal` verwendet technische und fachliche Gültigkeit. `projection` bezeichnet eine daraus abgeleitete Sicht. `append` bewahrt frühere Fakten. `state` bezeichnet einen aktuellen Zustand mit gegebenenfalls separater Historie. `history` kennzeichnet einen Bestand mit Bearbeitungsverlauf. `code` verweist auf den Produktkatalog im Programm.

Schritte sind fachliche Beschreibungen. Mehrere Schritte können in derselben tatsächlichen Transaktion liegen. Bedingte Schreibvorgänge stehen in den Regeln. Die Spezifikation ersetzt keine Implementierung und erzwingt zur Laufzeit keine Transaktionsgrenzen.

## Beispiel

```python
from backend.database.specifications.types import WorkflowSpec, step

SPEC = WorkflowSpec("example", "1", (
    step("change", "implemented", "atomic", "Vertragsänderung gemeinsam speichern.",
         reads=("policy_intervals", "products"),
         appends=("policy_changes", "policy_versions", "events"),
         projects=("policy_intervals",),
         rules=("Produktversion entscheidet über Neuberechnung.",),
         events=("PolicyChanged",)),
))
```

Datenbestände müssen in `datasets.py` definiert sein und in `areas.py` zu genau einem Bereich gehören. Neue Prozesse erhalten eine `database_spec.py` und werden in `catalog.py` registriert. Die Schritt-IDs müssen mit der Prozessdefinition übereinstimmen. Änderungen am Datenmodell benötigen gegebenenfalls eine neue Zuordnung physischer Tabellen und passende Tests.

Für geplante Datenbestände bleiben die Tabellen zunächst leer und `planned` wird gesetzt. Die Prüfung verhindert die Verwendung solcher Bestände in als umgesetzt gekennzeichneten Schritten. Prozessübergreifende operative Abläufe können in `operations.py` mit `catalogued=False` ergänzt werden.

## Zugriff und Prüfung

Die Webapp zeigt das Datenbankverhalten unter **Prozesswege** beim ausgewählten Schritt. `GET /api/technical/database-specifications` liefert Datenbestände und sämtliche Prozessspezifikationen als JSON. Dazu zählen auch operative Abläufe außerhalb der Prozessgrafik.

`python3 -m unittest discover -s tests` prüft die Vollständigkeit des Prozesskatalogs, Zugriffsarten und physische Tabellennamen. `node --test tests/*.test.mjs` prüft die Darstellung. Für Änderungen an ausführbarem Verhalten sind weiterhin passende Fachtests erforderlich.
