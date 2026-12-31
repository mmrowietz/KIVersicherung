# Datenarchitektur

Das Backend erhält eine gemeinsame Datenzugriffsschicht. Die fachlichen Module bleiben für ihre Daten und Regeln verantwortlich. SQLite ist für die lokale Entwicklung vorgesehen, PostgreSQL für einen späteren Betrieb mit mehreren Nutzern.

## Umfang und Akzeptanzkriterien

- Die vorgesehenen Verzeichnisse für Datenbank, Migrationen und fachlichen Datenzugriff sind angelegt und beschrieben.
- Die Webapp bietet über die Navigation eine Architekturübersicht und ein grafisches Datenmodell.
- Das Datenmodell zeigt Kunden, Produkte, Tarife, Angebote, Policen, Schäden und Policenversionen samt Beziehungen.
- Die Übersicht kennzeichnet geplante Strukturen und unterscheidet optionale Beziehungen.
- Lokale SQLite-Anbindungen für Berechnungen, Anträge, Kunden, Policen und Ereignisse sind umgesetzt. Das übergreifende Zielmodell bleibt in Teilen ein Entwurf.

## Geplante Umsetzung

SQLAlchemy soll den Datenzugriff über eine konfigurierbare `DATABASE_URL` ermöglichen. Alembic soll Schemaänderungen versionieren. Die lokale Datenbankdatei liegt später unter `data/`. Ein Wechsel zu PostgreSQL erfordert eine gesonderte Datenübernahme und Tests mit beiden Datenbanken. Der aktuelle Zugriff nutzt direktes SQLite-SQL und lokale Startmigrationen. SQLAlchemy und Alembic sind noch nicht angebunden.

Ein Angebot kann zu einer Police führen. Die Angebotsreferenz einer Police ist optional. Eine Police kann mehrere Schäden und mehrere versionierte Stände haben. Geldbeträge sollen exakt mit Währung gespeichert werden.

## Prozesshistorie

Von Prozessen erzeugte Informationen werden strukturiert und historisiert gespeichert. Änderungen erzeugen neue Einträge. Für jede Beitragsberechnung werden Eingaben, Produktversion, Zeitpunkt, Strangwerte und Ergebnis erfasst. Bei einer späteren Antragsverwaltung wird der Eintrag zusätzlich mit der Antrags-ID verknüpft.

Der Beispultarif speichert Berechnungen derzeit in `data/calculations.db` über SQLite. Die Tabelle `premium_calculations` enthält einzelne Berechnungsereignisse. Die Datei wird nicht in Git aufgenommen. Aufbewahrungsfristen und der Umgang mit personenbezogenen Daten müssen vor dem Einsatz mit Echtdaten festgelegt werden.

Die Zielarchitektur und Wechselabsicht sind in [skalierbarkeit-bewertung.md](../plaene/skalierbarkeit-bewertung.md) dokumentiert.
