# Policenverwaltung

## Umfang und Abnahme

Die lokale Demo bietet eine gemeinsame Policenverwaltung mit einer Versicherer- und einer Kundenperspektive. Die Kundenperspektive verwendet eine ausdrücklich ausgewählte Demo-Kunden-ID. Ein produktives Kundenportal und eine Anmeldung sind noch nicht umgesetzt.

- Die Versichereransicht zeigt alle Policen und deren fachlichen Stand.
- Die Kundenansicht zeigt die Policen des ausgewählten Kunden.
- Beide Ansichten zeigen Produktversion, Beitrag, Laufzeit und Status sowie historische Stände.
- Storno, Familienänderung und Umzug nutzen die bestehenden produktbezogenen Prüfungen und Historien. Der Umzug wird über die Kundenversion erfasst.
- Die bestehenden Ansichten für Neuanträge bleiben erhalten.

Für den produktiven Einsatz sind Identitätsprüfung, Rollen und Berechtigungen, Freigabeprozesse, Zustellung von Erklärungen und die fachliche Festlegung zulässiger Selbstbedienungsaktionen offen. Die Demo erzeugt keine rechtsverbindlichen Erklärungen.

## Bedienung

Backend mit `python3 -m backend` starten und in der Navigation **Policenverwaltung** öffnen. Unter **Versicherer** erscheint der gesamte Bestand. Unter **Kunde** wird ein Demo-Kunde ausgewählt. Der Stand zum gewählten Datum berücksichtigt geplante, aktive, stornierte, widerrufene und beendete Verträge. Historien und Preisentscheidungen können je Police geöffnet werden.

Familienänderungen und Stornos nutzen die vorhandenen Produktregeln. Eine Anschriftsänderung wird am Kunden erfasst und für dessen betroffene Verträge berücksichtigt. Die verfügbaren Aktionen sind in beiden Demo-Perspektiven gleich. Eine produktive Selbstbedienung benötigt eine fachliche Entscheidung über Freigaben und zulässige Aktionen.

## Schnittstellen

- `GET /api/policies` liefert die Übersicht. Optional sind `customer_id` und `effective_at` als Queryparameter.
- `GET /api/policies/{id}/at` liefert den Stand mit optionalem `known_at`.
- `GET /api/policies/{id}/history` und `GET /api/policies/{id}/changes` liefern Historie und Preisentscheidungen.
- `POST /api/policies/{id}/changes`, `POST /api/policies/{id}/cancel` und `POST /api/customers/{id}/changes` verwenden die bestehenden Änderungsprozesse.

Die Übersicht zeigt Kundennamen aus dem aktuellen Kenntnisstand. Die zeitliche Auswahl bezieht sich auf den Vertragsstand. Für sehr große Bestände sind serverseitige Seitennavigation und eine separate, messbar optimierte Leseprojektion vorgesehen.

Stornogründe werden aus dem Produktkatalog ausgewählt. Siehe [Beendigungsgründe](beendigungsgruende.md).
