# Historisierte Kundenidentität

## Abnahme

- Kunden behalten eine dauerhafte ID. Name, Anschrift und E-Mail besitzen bitemporale Versionen mit flachen Spalten.
- Eindeutige vollständige Treffer können einem bestehenden Kunden zugeordnet werden. Teiltreffer und mehrdeutige Treffer gehen zur Prüfung.
- Eine manuelle Entscheidung speichert Auswahl, Begründung und Zeitpunkt. Bis zur Klärung wird nicht policiert.
- Änderungen können mit einem fachlichen Datum erfasst werden. Frühere technische Sichten bleiben abrufbar.
- Bestätigte Zusammenführungen bleiben nachvollziehbar. Vertragsgrenzen berücksichtigen zusammengeführte IDs.
- Bestandsdaten werden übernommen. Tests prüfen Umzug, Namens- und E-Mail-Änderung, Mehrdeutigkeit und Vertragsgrenzen.

## Ablauf

Die Kunden-ID bleibt unverändert. `customer_versions` enthält Namen, Anschrift und E-Mail in einzelnen Spalten. `customer_time_intervals` hält die vier Gültigkeitsgrenzen. Änderungen werden mit Wirksamkeitsdatum und Begründung gespeichert. Bei rückwirkenden Änderungen werden geerbte Merkmale in späteren Versionen fortgeschrieben. Explizit abweichende spätere Werte bleiben erhalten.

Die Suche berücksichtigt aktuelle, frühere und geplante Kundenstände. Volltreffer, gleiche E-Mail, gleicher Name, gleiche Anschrift oder eine angegebene Policenreferenz liefern Kandidaten. Sobald Kandidaten bestehen, erhält der Antrag `identity_review`. Die Bearbeitung bestätigt eine Kunden-ID oder begründet die Anlage eines eigenständigen Kunden. Vollständige Treffer können nicht erneut angelegt werden. Ohne Treffer wird ein Kunde angelegt.

Die Auswahl und Regelversion werden in `identity_decisions` gespeichert. Nach der Zuordnung läuft die Produktprüfung einschließlich Vertragsgrenze. Eine Policierung vor der Klärung wird abgewiesen. Eine Policenreferenz dient als Kandidatenhinweis und benötigt eine bestätigte Entscheidung.

## Zusammenführungen

`customer_merges` hält Quell-ID, Ziel-ID und Begründung. Bestehende Policen behalten ihre ursprünglichen IDs. Die aktuelle Vertragsgrenzenprüfung berücksichtigt alle IDs einer Zusammenführungsgruppe. Eine Zusammenführung mit kollidierenden Vertragsintervallen wird abgelehnt. `customer_merge_reversals` hält Rücknahmen fest. Bereits während einer Zusammenführung ausdrücklich dem Ziel zugeordnete Policen bleiben dort.

Die Demo trifft keine automatische Ähnlichkeitsentscheidung. Haben sich alle Merkmale geändert und fehlt eine Referenz, kann die Identität nicht zuverlässig erkannt werden. Die Neuanlage kann deshalb einen weiteren Datensatz erzeugen. Zusammenführungen sind bewusste Bearbeitungsschritte.

## Bedienung und API

Unter **Neuanträge** lassen sich eine bestehende Policen-ID angeben und Identitätskandidaten prüfen. Unter **Kundenverwaltung** können Merkmale mit Wirksamkeitsdatum geändert, Zeitverläufe angezeigt sowie Zusammenführungen und Rücknahmen erfasst werden.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/applications/{id}/identity` | Kandidaten und Entscheidungen |
| POST | `/api/applications/{id}/identity` | `customer_id` oder `create_new: true`, dazu `reason` |
| GET | `/api/customers/{id}/versions` | Zeitverlauf, optional `effective_at` und `known_at` |
| POST | `/api/customers/{id}/changes` | `changes`, `effective_at`, `reason` |
| GET / POST | `/api/customers/merges` | Historie bzw. `source_id`, `target_id`, `reason` |
| POST | `/api/customers/merges/{id}/reverse` | `reason` |

`POST /api/applications` akzeptiert optional `policy_reference`. Die lokale Demo enthält keine Benutzerrollen oder Nachweisprüfung. Für reale Identitätsentscheidungen sind fachliche Nachweise und ein geregelter Bearbeitungsprozess erforderlich.
