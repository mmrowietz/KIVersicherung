# Kundenzuordnung und Vertragsgrenzen

## Anforderung: Kein Vertrag ohne Kunde

Jeder Vertrag ist zu jedem Zeitpunkt genau einem vorhandenen Kunden zugeordnet. Kein Prozess darf diesen Zustand aufheben. Ein Antrag ist noch kein Vertrag und darf bis zur Identitätsklärung ohne Kunden sein.

Abnahmekriterien:

1. Policierung ist nur mit geklärter Kundenidentität möglich; andernfalls entsteht kein einziger Datensatz zum Vertrag.
2. Die Datenbank weist jedes Anlegen oder Ändern eines Vertrags ohne vorhandenen Kunden ab, auch bei abgeschalteter Fremdschlüsselprüfung.
3. Ein Kunde mit Vertrag kann weder gelöscht noch auf eine andere ID umgeschrieben werden.
4. Scheitert die Policierung an irgendeiner Stelle, wird nichts gespeichert.
5. Änderung, Umzug, Storno, Rücknahme, Widerruf, Zusammenführung und deren Rücknahme erhalten die Zuordnung. Nur ein [Versicherungsnehmerwechsel](versicherungsnehmerwechsel.md) ändert sie, ab seinem Datum und lückenlos. Das gilt auch für die Fortführung nach einem [Todesfall](todesfall.md) und deren Rücknahme.
6. Ein Bestand mit Verträgen ohne Kunden wird nicht übernommen: Die Migration bricht mit Meldung ab und ändert keine Zuordnung.

Umsetzung: Trigger und Bestandsprüfung in `backend/database/migrations/v004_contract_customer.py`, Tests in `tests/test_vertrag_kundenzuordnung.py`. Ein späteres Zielsystem muss dieselbe Regel als `NOT NULL` mit Fremdschlüssel abbilden.

## Abnahme

- Ein Antrag erfasst Vorname, Nachname, Straße, Hausnummer, Postleitzahl, Ort und E-Mail.
- Gleiche normalisierte Merkmale ergeben dieselbe Kunden-ID. Eine Datenbank-Eindeutigkeitsregel verhindert doppelte Kunden auch bei parallelen Anträgen.
- Jede neue Police besitzt eine Kunden-ID. Die Tarif-PLZ entspricht der Anschrift.
- Privathaftpflicht erlaubt höchstens einen gleichzeitig fachlich aktiven Vertrag pro Kunde. Beginn inklusive, Ende exklusiv.
- Antrag und Policierung prüfen die zeitliche Überschneidung. Ablehnungen bleiben mit Regelversion und Grund gespeichert.
- Rückwirkende und zukünftige Stornos werden anhand der aktuell bekannten Vertragsintervalle berücksichtigt.
- Altanträge ohne Kundenidentität bleiben erkennbar unzugeordnet und können gezielt zugeordnet werden. Es werden keine Identitäten erfunden.

## Identität

Die Kundenzuordnung verwendet alle sieben Felder gemeinsam. Leerraum wird vereinheitlicht, Unicode normalisiert und Groß- und Kleinschreibung für den Vergleich ignoriert. Straße und Hausnummer sowie Postleitzahl und Ort bilden die strukturierte Anschrift. Bei möglichen Treffern wird die Identität geprüft. Kundenmerkmale können historisiert geändert werden. Details stehen in [kundenidentitaet.md](kundenidentitaet.md).

Die dauerhafte Kunden-ID wird unabhängig von den normalisierten, veränderlichen Merkmalen geführt. `applications.customer_id` verweist auf den Kunden, `issued_policies.customer_id` auf den ersten Versicherungsnehmer. `customer_assignments` protokolliert die Zuordnung. Unter **Kundenverwaltung** zeigt die Webapp Kunden und zugehörige Policen.

## Vertragsgrenze

`backend/modules/policies/limits.py` ermittelt die Sparte und Höchstzahl aus den Regeln der verwendeten Produktversion. Für Privathaftpflicht gilt eins. Die Prüfung betrachtet die aktuell bekannten fachlich aktiven Vertragsintervalle. Ein Ende am selben Tag wie der nächste Beginn erzeugt keine Überschneidung. Ohne angegebenes Ende gilt der beantragte Zeitraum als offen.

Bei Antragstellung und Policierung erfolgt eine Prüfung. Die Policierung prüft innerhalb einer Schreibtransaktion erneut. Auch Stornokorrekturen und Rücknahmen dürfen keine Überschneidung erzeugen. `application_decisions` hält Ergebnis, Begründung, Regelversion und Höchstzahl fest.

## API

`POST /api/internal/applications` erwartet zusätzlich zu `inputs` und `effective_at` ein Objekt `customer` mit `first_name`, `last_name`, `street`, `house_number`, `postal_code`, `city` und `email`. `effective_until` ist optional und exklusiv. Die Tarif-PLZ muss der Anschrift entsprechen. Ein fachlich abgelehnter Antrag wird mit `status: rejected` gespeichert.

`GET /api/internal/customers` liefert Kunden und Policen-IDs. `POST /api/internal/applications/{id}/customer` ordnet einem unzugeordneten Altantrag ein Kundenobjekt zu.

## Altbestand

Anträge ohne Identitätsdaten werden nicht automatisch einer Person zugeordnet und erscheinen in der Neuantragsansicht zur manuellen Zuordnung. Policen ohne Kunden sind nicht zulässig: Ein solcher Altbestand (etwa eine wiederhergestellte Sicherung) verhindert den Start und muss vorher mit dem früheren Softwarestand zugeordnet werden.
