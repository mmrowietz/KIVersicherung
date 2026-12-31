# Historisierte Kundenidentität

## Abnahme

- Kunden behalten eine dauerhafte ID. Name, Anschrift und E-Mail besitzen bitemporale Versionen mit flachen Spalten.
- Eindeutige vollständige Treffer können einem bestehenden Kunden zugeordnet werden. Für Teiltreffer und mehrdeutige Treffer gelten die Regeln des [automatischen Abschlusses](../vertrag/automatischer-abschluss.md).
- Eine interne Entscheidung speichert Auswahl, systemseitigen Entscheidungsgrund und Zeitpunkt. Bis zur Klärung wird nicht policiert.
- Änderungen können mit einem fachlichen Datum erfasst werden. Frühere technische Sichten bleiben abrufbar.
- Bestätigte Zusammenführungen bleiben nachvollziehbar. Vertragsgrenzen berücksichtigen zusammengeführte IDs.
- Das Geburtsdatum gehört zur Kundenversion. Fehlende Altwerte bleiben als fehlend erkennbar, ein abweichendes Datum verhindert die automatische Zuordnung.
- Eine Berichtigung des Geburtsdatums verlangt eine Begründung und berechnet betroffene Verträge neu.
- Bestandsdaten werden übernommen. Tests prüfen Umzug, Namens- und E-Mail-Änderung, Mehrdeutigkeit und Vertragsgrenzen.

## Ablauf

Die Kunden-ID bleibt unverändert. `customer_versions` enthält Namen, Anschrift und E-Mail in einzelnen Spalten. `customer_time_intervals` hält die vier Gültigkeitsgrenzen. Änderungen werden mit Wirksamkeitsdatum und Begründung gespeichert. Bei rückwirkenden Änderungen werden geerbte Merkmale in späteren Versionen fortgeschrieben. Explizit abweichende spätere Werte bleiben erhalten.

Die Suche berücksichtigt aktuelle, frühere und geplante Kundenstände. Ein eindeutiger aktueller Volltreffer wird automatisch zugeordnet. Für Teiltreffer, historische und mehrdeutige Volltreffer entscheidet der [automatische Abschluss](../vertrag/automatischer-abschluss.md): Nachweis durch den Kunden oder eine feste Folge nach 14 Tagen. Mitarbeitende können im Einzelfall selbst entscheiden. Ohne Treffer vergibt das System eine neue Kunden-ID. Eine Neuanlage bei vollständigem historischem Treffer wird abgewiesen.

Die Auswahl und Regelversion werden in `identity_decisions` gespeichert. Nach der Zuordnung läuft die Produktprüfung einschließlich Vertragsgrenze. Eine Policierung vor der Klärung wird abgewiesen. Neuanträge enthalten keine Kunden-ID, Policenreferenz oder manuelle Begründung. Details stehen in [Neuantragszuordnung](../vertrag/neuantragszuordnung.md).

## Geburtsdatum

Das Geburtsdatum ändert sich nicht mit der Zeit. Es gilt deshalb immer ab der ersten Kundenversion, auch nach einer Berichtigung. Der frühere Kenntnisstand bleibt über `known_at` abrufbar.

| Fall | Verhalten |
| --- | --- |
| Neuer Kunde | Datum aus dem Antrag |
| Volltreffer, Datum gleich | Automatische Zuordnung |
| Volltreffer, Datum fehlt beim Kunden | Automatische Zuordnung, Datum wird aus dem Antrag ergänzt |
| Volltreffer, Datum weicht ab | Trefferart `conflict`, kein Nachweis möglich. Es entsteht ein eigener Kunde, bei der Antwort „bereits Kunde“ nach 14 Tagen |
| Datum fehlt, frühere Anträge widersprechen sich | Wie eine Abweichung. Das Datum bleibt fehlend, bis es jemand berichtigt |
| Zusammenführung mit abweichendem Datum | Abgelehnt, bis eines der Daten berichtigt ist |

Die Regelversion ist `identity-v2`. Migration v010 übernimmt das Datum für Altkunden nur, wenn alle ihre Anträge dasselbe nennen (Entscheidung E3).

**Berichtigung:** `POST /api/internal/customers/{id}/birth-date` mit `birth_date` und `reason`. Kunden berichtigen es [im Portal](kundenportal-daten.md#geburtsdatum-geburtsdatum-demo-v1). Die Folgen stehen im [Vorgangskatalog](../betrieb/vorgangskatalog.md) unter `birth_date_correction`: Neuberechnung ab Versicherungsbeginn, Nachtrag, Beitragsausgleich. Kundenversion und alle Verträge ändern sich gemeinsam oder gar nicht.

- Widerrufene Verträge und Verträge, die das richtige Datum bereits verwenden, bleiben unverändert. Bei gekündigten Verträgen wird die Zeit bis zum Vertragsende neu berechnet.
- Liegt das berichtigte Alter außerhalb des Tarifs (18 bis 100), wird die interne Berichtigung abgelehnt. Im Portal wird nur das Datum am Kunden berichtigt, über den Vertrag entscheidet eine Person.
- Ein offener Antrag mit dem alten Datum wird abgelehnt. Er ist neu zu stellen.
- Annahmeregeln prüft nur das Portal erneut. Erfassen Mitarbeitende danach dasselbe Datum noch einmal, wirken nur die Folgen für die Verträge.
- Wird das Datum nur aus einem neuen Antrag ergänzt, bleiben bestehende Verträge unverändert.

## Zusammenführungen

`customer_merges` hält Quell-ID, Ziel-ID und Begründung. Bestehende Policen behalten ihre ursprünglichen IDs. Die aktuelle Vertragsgrenzenprüfung berücksichtigt alle IDs einer Zusammenführungsgruppe. Eine Zusammenführung mit kollidierenden Vertragsintervallen wird abgelehnt. `customer_merge_reversals` hält Rücknahmen fest. Bereits während einer Zusammenführung ausdrücklich dem Ziel zugeordnete Policen bleiben dort.

Kunden können einen zweiten Datensatz im Portal selbst [zuordnen](portalzugang.md), wenn Code, Vorname und Geburtsdatum passen. Sind Name, Geburtsdatum und Anschrift gleich, bietet das Portal den [Code von selbst an](kundenportal-daten.md#dubletten-dubletten-demo-v1). Sonst trifft die Demo keine automatische Ähnlichkeitsentscheidung. Haben sich alle Merkmale geändert und fehlt eine Referenz, kann die Identität nicht zuverlässig erkannt werden. Die Neuanlage kann deshalb einen weiteren Datensatz erzeugen. Zusammenführungen sind bewusste Bearbeitungsschritte.

## Bedienung und API

Unter **Neuanträge** können intern vorgeschlagene Identitätskandidaten geprüft werden. Unter **Kundenverwaltung** können Merkmale mit Wirksamkeitsdatum geändert, Zeitverläufe angezeigt sowie Zusammenführungen und Rücknahmen erfasst werden.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/internal/applications/{id}/identity` | Kandidaten und Entscheidungen |
| POST | `/api/internal/applications/{id}/identity` | `candidate_index` oder `create_new: true` |
| GET | `/api/internal/customers/{id}/versions` | Zeitverlauf, optional `effective_at` und `known_at` |
| POST | `/api/internal/customers/{id}/changes` | `changes`, `effective_at`, `reason` |
| POST | `/api/internal/customers/{id}/birth-date` | `birth_date`, `reason` |
| GET / POST | `/api/internal/customers/merges` | Historie bzw. `source_id`, `target_id`, `reason` |
| POST | `/api/internal/customers/merges/{id}/reverse` | `reason` |

Die lokale Demo enthält keine Benutzerrollen oder Nachweisprüfung. Für reale Identitätsentscheidungen sind fachliche Nachweise und ein geregelter Bearbeitungsprozess erforderlich.
