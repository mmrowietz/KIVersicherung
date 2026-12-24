# Historisierte Kundenidentität

## Abnahme

- Kunden behalten eine dauerhafte ID. Name, Anschrift und E-Mail besitzen bitemporale Versionen mit flachen Spalten.
- Eindeutige vollständige Treffer können einem bestehenden Kunden zugeordnet werden. Teiltreffer und mehrdeutige Treffer gehen zur Prüfung.
- Eine interne Entscheidung speichert Auswahl, systemseitigen Entscheidungsgrund und Zeitpunkt. Bis zur Klärung wird nicht policiert.
- Änderungen können mit einem fachlichen Datum erfasst werden. Frühere technische Sichten bleiben abrufbar.
- Bestätigte Zusammenführungen bleiben nachvollziehbar. Vertragsgrenzen berücksichtigen zusammengeführte IDs.
- Bestandsdaten werden übernommen. Tests prüfen Umzug, Namens- und E-Mail-Änderung, Mehrdeutigkeit und Vertragsgrenzen.

## Ablauf

Die Kunden-ID bleibt unverändert. `customer_versions` enthält Namen, Anschrift und E-Mail in einzelnen Spalten. `customer_time_intervals` hält die vier Gültigkeitsgrenzen. Änderungen werden mit Wirksamkeitsdatum und Begründung gespeichert. Bei rückwirkenden Änderungen werden geerbte Merkmale in späteren Versionen fortgeschrieben. Explizit abweichende spätere Werte bleiben erhalten.

Die Suche berücksichtigt aktuelle, frühere und geplante Kundenstände. Ein eindeutiger aktueller Volltreffer wird automatisch zugeordnet. Teiltreffer, historische und mehrdeutige Volltreffer gehen in die interne Identitätsprüfung. Ohne Treffer vergibt das System eine neue Kunden-ID. Eine Neuanlage bei vollständigem historischem Treffer wird abgewiesen.

Die Auswahl und Regelversion werden in `identity_decisions` gespeichert. Nach der Zuordnung läuft die Produktprüfung einschließlich Vertragsgrenze. Eine Policierung vor der Klärung wird abgewiesen. Neuanträge enthalten keine Kunden-ID, Policenreferenz oder manuelle Begründung. Details stehen in [Neuantragszuordnung](neuantragszuordnung.md).

## Zusammenführungen

`customer_merges` hält Quell-ID, Ziel-ID und Begründung. Bestehende Policen behalten ihre ursprünglichen IDs. Die aktuelle Vertragsgrenzenprüfung berücksichtigt alle IDs einer Zusammenführungsgruppe. Eine Zusammenführung mit kollidierenden Vertragsintervallen wird abgelehnt. `customer_merge_reversals` hält Rücknahmen fest. Bereits während einer Zusammenführung ausdrücklich dem Ziel zugeordnete Policen bleiben dort.

Die Demo trifft keine automatische Ähnlichkeitsentscheidung. Haben sich alle Merkmale geändert und fehlt eine Referenz, kann die Identität nicht zuverlässig erkannt werden. Die Neuanlage kann deshalb einen weiteren Datensatz erzeugen. Zusammenführungen sind bewusste Bearbeitungsschritte.

## Bedienung und API

Unter **Neuanträge** können intern vorgeschlagene Identitätskandidaten geprüft werden. Unter **Kundenverwaltung** können Merkmale mit Wirksamkeitsdatum geändert, Zeitverläufe angezeigt sowie Zusammenführungen und Rücknahmen erfasst werden.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/internal/applications/{id}/identity` | Kandidaten und Entscheidungen |
| POST | `/api/internal/applications/{id}/identity` | `candidate_index` oder `create_new: true` |
| GET | `/api/internal/customers/{id}/versions` | Zeitverlauf, optional `effective_at` und `known_at` |
| POST | `/api/internal/customers/{id}/changes` | `changes`, `effective_at`, `reason` |
| GET / POST | `/api/internal/customers/merges` | Historie bzw. `source_id`, `target_id`, `reason` |
| POST | `/api/internal/customers/merges/{id}/reverse` | `reason` |

Die lokale Demo enthält keine Benutzerrollen oder Nachweisprüfung. Für reale Identitätsentscheidungen sind fachliche Nachweise und ein geregelter Bearbeitungsprozess erforderlich.
