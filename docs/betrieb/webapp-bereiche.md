# Bereiche der Webapp

## Abnahme

- `/` öffnet den öffentlichen Auftritt mit Produktübersicht, [Antragsstrecke](oeffentlicher-auftritt.md), [Angebot](../vertrag/angebote.md) und [Widerruf](../zahlung/widerruf-fristen.md).
- `/kundenportal` öffnet die lokale Kundenperspektive mit Policen, Schäden und Kundendaten.
- `/intern` bündelt die operative Bearbeitung von Anträgen, Policen, Schäden, Kunden, Produkten und Compliance sowie die [Rechtsdatenbank](../recht/rechtsdatenbank.md) die [Aufsicht über automatische Abläufe](aufsicht-automatik.md), die [Quartalsberichte](../recht/quartalsbericht.md), den [Zahlungsverkehr](../zahlung/zahlungsverkehr.md) und den [Arbeitskorb](arbeitskorb.md).
- `/technik` bündelt Modulkatalog, Architektur, Datenbank-Explorer, Automatisierung, die [Mitarbeiterbeteiligung](../kunden/mitarbeit-automatisierung.md) und die [KI-Modelle](../ki/modellzugang.md#schalter). Nur die Seite KI-Modelle ändert etwas, alle anderen lesen. Datenbankspezifikationen bleiben in den Prozessdetails erreichbar.
- Direkte Aufrufe und Neuladen der Einstiege funktionieren. Bisherige interne Hash-Links bleiben erreichbar.
- Die Fachlogik bleibt gemeinsam. Bereichsspezifische API-Pfade verwenden dieselben Fachservices.

Kundenportal, interne Steuerung und technischer Arbeitsplatz benötigen eine Anmeldung mit passender Rolle, siehe [Zugriff und Konten](../kunden/zugriff-und-konten.md). Die Kontenverwaltung unter `/verwaltung` ist der Rolle `admin` vorbehalten. Produktive Kundenidentität und Freigaben sind noch offen.

## Struktur

Die öffentliche Website liegt in `webapp/public-site/`, das Kundenportal in `webapp/customer-portal/`. Die interne Navigation steht unter `webapp/internal-workspace/`, die technische Navigation unter `webapp/technical-workspace/`. Gemeinsame Routen liegen in `webapp/shared/areas.mjs`, die Menüs für Kunden in `public-site/navigation.mjs` und `customer-portal/navigation.mjs`. Bedienelemente der Kundensicht stehen im [Elementkatalog](../vertrag/elementkatalog.md).

Die API-Bereiche unter `backend/api/channels/` ordnen Namen den gemeinsamen Fachschnittstellen zu. Beispielsweise verwendet `POST /api/public/applications` die bestehende Antragslogik. `GET /api/customer/policies` nutzt die Policenübersicht. `GET /api/technical/database-specifications` liefert die Prozessspezifikationen. Die bisherigen API-Pfade bleiben verfügbar.

Die Auswahl **Lokale Ansichten** dient dem Wechsel während der Entwicklung. Das Kundenportal zeigt den Kunden des angemeldeten Kontos. Für den produktiven Betrieb sind eine Selbstregistrierung mit Identitätsprüfung, feinere Rollenfreigaben und die fachliche Festlegung der Selbstbedienungsaktionen erforderlich. Die Bereichspfade bilden derzeit keine getrennten Betriebsumgebungen.

Bisherige Links wie `/#/applications` und `/#/database` werden auf den passenden Bereich weitergeleitet. Technische Prozessdetails zeigen weiterhin das Datenbankverhalten. Fachliche Bearbeitung und Datenhaltung bleiben im gemeinsamen Backend.

Erklärungen hinter dem „i“ beschreibt [Hinweistexte](hinweistexte.md).

Siehe [Modulansichten](modulansichten.md).
