# Prozessschicht

Fachmodule besitzen ihre Daten und Geschäftsregeln. Die Prozessschicht beschreibt modulübergreifende Abläufe und ihre Abhängigkeiten. Sie nutzt fachliche Schnittstellen der Module.

## Akzeptanzkriterien

- Abschluss, Schadenbearbeitung, Vertragsänderung, Kündigung, Verlängerung und [Quartalsbericht](../recht/quartalsbericht.md) besitzen getrennte Definitionen.
- Schritte benennen beteiligte Fachmodule und vorausgehende Schritte.
- Die Webapp zeigt eine Prozessauswahl, einen grafischen Ablauf und Details zum ausgewählten Schritt mit Links zu den Fachmodulen.
- Definitionen werden auf gültige Modulreferenzen, eindeutige Schritte und zyklusfreie Abhängigkeiten geprüft.
- Die Prozessausführung kann später fachliche Schrittbehandlungen aufrufen. Ohne angebundene Fachservices werden keine Geschäftsvorgänge ausgeführt.

## Aufbau

`backend/processes/` enthält gemeinsame Definitionstypen, Prüfung und Ausführungshilfen. Jeder Prozess besitzt eine eigene Definition. `GET /api/technical/processes` liefert die Definitionen für die Webapp.

Der Prozessrunner benötigt bereitgestellte Schrittbehandlungen. Er prüft Voraussetzungen und meldet einen Schritt erst nach erfolgreicher Behandlung als abgeschlossen. Speicherung, Transaktionen und die Anbindung der Fachservices werden mit der Datenbankimplementierung ergänzt.

Die Webapp lädt den Katalog unter **Prozesswege**. Jede Prozesskarte öffnet eine eigene Ansicht mit Abhängigkeiten und anklickbaren Schritten. Die Detailansicht zeigt die beteiligten Fachmodule und die direkten Voraussetzungen. Die Ansicht dient der Planung und startet keine Geschäftsvorgänge.

Unter den Prozesskarten stehen alle Vorgänge mit ihren Zustandspfaden, siehe [Vorgangskatalog](vorgangskatalog.md). Jede Detailansicht nennt die Vorgänge ihres Prozesses. Die Zuordnung steht in `backend/processes/event_catalog.py`.

Neue Prozesse erhalten einen Ordner unter `backend/processes/` mit einer `definition.py`. Die Definition wird in `catalog.py` registriert. Die Prüfung kontrolliert Modulreferenzen, Schritt-IDs und zyklusfreie Abhängigkeiten.

Das Datenbankverhalten je Schritt wird in der [Datenbankspezifikationsbibliothek](prozess-datenbankspezifikation.md) beschrieben und in den Schrittdetails angezeigt.
