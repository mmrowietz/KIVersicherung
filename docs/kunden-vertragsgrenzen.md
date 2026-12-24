# Kundenzuordnung und Vertragsgrenzen

## Abnahme

- Ein Antrag erfasst Vorname, Nachname, Straße, Hausnummer, Postleitzahl, Ort und E-Mail.
- Gleiche normalisierte Merkmale ergeben dieselbe Kunden-ID. Eine Datenbank-Eindeutigkeitsregel verhindert doppelte Kunden auch bei parallelen Anträgen.
- Jede neue Police besitzt eine Kunden-ID. Die Tarif-PLZ entspricht der Anschrift.
- Privathaftpflicht erlaubt höchstens einen gleichzeitig fachlich aktiven Vertrag pro Kunde. Beginn inklusive, Ende exklusiv.
- Antrag und Policierung prüfen die zeitliche Überschneidung. Ablehnungen bleiben mit Regelversion und Grund gespeichert.
- Rückwirkende und zukünftige Stornos werden anhand der aktuell bekannten Vertragsintervalle berücksichtigt.
- Altdaten ohne Kundenidentität bleiben erkennbar unzugeordnet und können gezielt zugeordnet werden. Es werden keine Identitäten erfunden.

## Identität

Die Kundenzuordnung verwendet alle sieben Felder gemeinsam. Leerraum wird vereinheitlicht, Unicode normalisiert und Groß- und Kleinschreibung für den Vergleich ignoriert. Straße und Hausnummer sowie Postleitzahl und Ort bilden die strukturierte Anschrift. Bei möglichen Treffern wird die Identität geprüft. Kundenmerkmale können historisiert geändert werden. Details stehen in [kundenidentitaet.md](kundenidentitaet.md).

Die dauerhafte Kunden-ID wird unabhängig von den normalisierten, veränderlichen Merkmalen geführt. `applications.customer_id` und `issued_policies.customer_id` verweisen auf den Kunden. `customer_assignments` protokolliert die Zuordnung. Unter **Kundenverwaltung** zeigt die Webapp Kunden und zugehörige Policen.

## Vertragsgrenze

`backend/modules/policies/limits.py` ermittelt die Sparte und Höchstzahl aus den Regeln der verwendeten Produktversion. Für Privathaftpflicht gilt eins. Die Prüfung betrachtet die aktuell bekannten fachlich aktiven Vertragsintervalle. Ein Ende am selben Tag wie der nächste Beginn erzeugt keine Überschneidung. Ohne angegebenes Ende gilt der beantragte Zeitraum als offen.

Bei Antragstellung und Policierung erfolgt eine Prüfung. Die Policierung prüft innerhalb einer Schreibtransaktion erneut. Auch Stornokorrekturen und Rücknahmen dürfen keine Überschneidung erzeugen. `application_decisions` hält Ergebnis, Begründung, Regelversion und Höchstzahl fest.

## API

`POST /api/internal/applications` erwartet zusätzlich zu `inputs` und `effective_at` ein Objekt `customer` mit `first_name`, `last_name`, `street`, `house_number`, `postal_code`, `city` und `email`. `effective_until` ist optional und exklusiv. Die Tarif-PLZ muss der Anschrift entsprechen. Ein fachlich abgelehnter Antrag wird mit `status: rejected` gespeichert.

`GET /api/internal/customers` liefert Kunden und Policen-IDs. `POST /api/internal/applications/{id}/customer` ordnet einem unzugeordneten Altantrag ein Kundenobjekt zu. Bei Konflikten mit einem bestehenden Vertrag bleibt ein Altvertrag zur fachlichen Klärung unzugeordnet.

## Altbestand

Vorhandene Anträge und Policen ohne Identitätsdaten werden nicht automatisch einer Person zugeordnet. Sie erscheinen in der Neuantragsansicht zur manuellen Zuordnung. Solange eine Zuordnung fehlt, kann der Altbestand keiner Kundenidentität sicher zugeordnet und daher bei der Überschneidungsprüfung nicht berücksichtigt werden. Vor Nutzung mit realen Verträgen muss dieser Bestand fachlich geklärt sein.
