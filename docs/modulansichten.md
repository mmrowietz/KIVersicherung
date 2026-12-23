# Modulansichten

## Abnahme

- Der technische Arbeitsplatz enthält einen durchsuchbaren Modulkatalog mit Kategorien.
- Jede Modulansicht beschreibt Zweck, Funktionen und Verbindungen zu anderen Modulen.
- Modulverweise aus Architektur und Prozesswegen öffnen technische Beschreibungen.
- Die interne Steuerung zeigt operative Einstiege. Bestehende Bearbeitungsfunktionen für Kunden, Produkte und Compliance bleiben erreichbar.
- Bestehende Modul-URLs führen zur technischen Ansicht.

## Aufbau

Der Katalog liegt unter `/technik#/modules`, einzelne Beschreibungen unter `/technik#/module/{id}`. Die API liefert die Angaben aus `backend/modules/registry.py` und `backend/modules/function_descriptions.py`. Die Funktionsbeschreibungen umfassen auch geplante Funktionen und sind keine Bestätigung ihrer Implementierung.

Die operative Steuerung unter `/intern` enthält die verfügbaren Bearbeitungsansichten. Für Kunden, Produkte und Compliance verlinkt die technische Beschreibung zusätzlich auf die interne Ansicht.

Strukturierte Prozesse, Objekte und Rollenregeln beschreibt [Modulprofile](modulprofile.md).
