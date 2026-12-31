# Zeitstruktur aller Tabellen

## Abnahme

- Jede persistierte Anwendungstabelle besitzt die vier Spalten `technical_valid_from`, `technical_valid_to`, `business_valid_from` und `business_valid_to`.
- Bestehende Datenbanken werden beim Öffnen erweitert. Vorhandene Zeitangaben bilden die Grundlage der Migration.
- Änderungen am Bearbeitungsstand der Outbox bleiben historisch abrufbar.
- Die Vertragsprojektion behält ihre vollständigen bitemporalen Intervalle.
- Neue Datensätze erhalten Zeitgrenzen automatisch. Tests prüfen Migration, neue Einträge und Zustandswechsel.

## Zeitquellen

| Tabelle | Technisch von | Fachlich von |
| --- | --- | --- |
| `customers` | Kundenanlage | Tag der Kundenanlage |
| `customer_assignments` | Zuordnung | Antragsbeginn |
| `application_calculations` | Berechnungserfassung | gewünschter Beginn |
| `application_decisions` | Entscheidung | beantragter Zeitraum |
| `applications` | Antragserfassung | gewünschter Beginn |
| `issued_policies` | Policenerstellung | Versicherungsbeginn |
| `policy_versions` | Erfassung der Änderung | Wirksamkeitsdatum der Änderung |
| `policy_time_intervals` | Erfassung der jeweiligen Sicht | Beginn des wirksamen Vertragsstands |
| `change_cases` | Erfassung des Vorgangs | Todestag oder Tag der Rücknahme |
| `change_reviews` | Erfassung der Prüfung | Wirksamkeitsdatum der geprüften Änderung |
| `policy_snapshots` | Erfassung des Snapshots | Wirksamkeitsdatum im Snapshot |
| `domain_events` | Ereigniserfassung | Ereignisdatum |
| `event_outbox` und `event_outbox_history` | Erfassung bzw. Bearbeitungswechsel | Datum des zugehörigen Ereignisses |
| `action_decisions` | Entscheidungszeitpunkt | Datum des zugehörigen Ereignisses |
| `premium_calculations` | Berechnungszeitpunkt | Kalendertag der Berechnung |

Technische Zeitpunkte sind UTC-Zeitstempel. Fachliche Zeitpunkte haben Tagesauflösung und sind Kalendertage in Deutschland, siehe [fachlicher-tag.md](../betrieb/fachlicher-tag.md). Intervalle sind halboffen. `null` als Ende bedeutet, dass kein Ende bekannt ist.

## Historisierung

Unveränderliche Fakten erhalten grundsätzlich offene Enden. Bei `policy_versions` endet die technische Gültigkeit einer Änderung mit der nächsten Revision desselben Änderungsschlüssels. Die tatsächlichen fachlichen Vertragsintervalle samt früheren technischen Sichten stehen in `policy_time_intervals`. Sie können sich durch spätere Erfassungen aufteilen.

Beim Verarbeiten eines Outbox-Eintrags wird der vorherige Bearbeitungsstand mit geschlossenem technischem Intervall in `event_outbox_history` abgelegt. Der aktuelle Stand verbleibt in `event_outbox`. Beide beziehen sich fachlich auf das Ereignisdatum. Entscheidung und Wechsel werden gemeinsam gespeichert.

## Migration

Beim Serverstart werden vorhandene lokale Datenbanken erweitert. Fehlende Datenbankdateien werden nicht angelegt. Bestehende Zeitangaben werden übernommen und technische Zeitstempel in UTC normalisiert. Bei fehlendem fachlichem Datum verwendet die Migration den Tag der Erfassung. Wenn eine technische Zeitangabe unlesbar ist, verwendet sie den Migrationszeitpunkt. Solche Ersatzwerte erlauben keine Rekonstruktion des ursprünglichen Zeitpunkts.

Für bereits verarbeitete Outbox-Einträge wird der vorherige offene Stand aus Ereigniserfassung und `processed_at` rekonstruiert. Nicht gespeicherte frühere Zustände lassen sich nicht nachträglich ermitteln. Die Migration ist wiederholbar.

Der Datenbank-Explorer zeigt die Spalten in den jeweiligen Tabellen. Die fachliche Vertragsabfrage ist unter **Neuanträge** verfügbar.
