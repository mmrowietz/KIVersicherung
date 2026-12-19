# Datenarchitektur

Das Backend erhält eine gemeinsame Datenzugriffsschicht. Die fachlichen Module bleiben für ihre Daten und Regeln verantwortlich. SQLite ist für die lokale Entwicklung vorgesehen, PostgreSQL für einen späteren Betrieb mit mehreren Nutzern.

## Umfang und Akzeptanzkriterien

- Die vorgesehenen Verzeichnisse für Datenbank, Migrationen und fachlichen Datenzugriff sind angelegt und beschrieben.
- Die Webapp bietet über die Navigation eine Architekturübersicht und ein grafisches Datenmodell.
- Das Datenmodell zeigt Kunden, Produkte, Tarife, Angebote, Policen, Schäden und Policenversionen samt Beziehungen.
- Die Übersicht kennzeichnet geplante Strukturen und unterscheidet optionale Beziehungen.
- Die Datenbank bleibt in dieser Ausbaustufe ein Entwurf. Es gibt noch keine gespeicherten Fachdaten oder ausgeführten Migrationen.

## Geplante Umsetzung

SQLAlchemy soll den Datenzugriff über eine konfigurierbare `DATABASE_URL` ermöglichen. Alembic soll Schemaänderungen versionieren. Die lokale Datenbankdatei liegt später unter `data/`. Ein Wechsel zu PostgreSQL erfordert eine gesonderte Datenübernahme und Tests mit beiden Datenbanken.

Ein Angebot kann zu einer Police führen. Die Angebotsreferenz einer Police ist optional. Eine Police kann mehrere Schäden und mehrere versionierte Stände haben. Geldbeträge sollen exakt mit Währung gespeichert werden.
