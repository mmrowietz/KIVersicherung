# Bitemporale Gültigkeitsintervalle

## Abnahme

- Technische Gültigkeit beginnt mit dem serverseitigen Erfassungszeitpunkt und endet exklusiv, sobald die dargestellte Sicht durch eine spätere Erfassung abgelöst wird.
- Fachliche Gültigkeit beginnt mit dem Wirksamkeitsdatum und endet exklusiv am nächsten wirksamen Vertragsstand.
- Offene Enden werden als `null` ausgegeben.
- Eine zukünftige Änderung kann vor ihrem Wirksamwerden zurückgenommen werden. Frühere Kenntnisstände zeigen sie weiterhin.
- Korrekturen und Rücknahmen bleiben als eigene Vorgänge erhalten. Zeitabfragen berücksichtigen beide Achsen.
- Bestehende lokale Datenbanken bleiben lesbar. Tests decken Rücknahme, Korrektur und Intervallgrenzen ab.

## Darstellung

Alle Intervalle sind halboffen `[von, bis)`. Ein offenes Ende ist `null`. Das technische Intervall beschreibt, wann eine bestimmte fachliche Sicht bekannt war. Wird beispielsweise ein zukünftiges Storno erfasst, erhält der zuvor offene aktive Stand ein fachliches Ende. Die neue Sicht beginnt technisch mit dem `recorded_at` des Stornovorgangs. Die ursprüngliche Erfassungszeit des aktiven Standes bleibt als `source_recorded_at` erhalten.

Das Änderungsjournal speichert `recorded_at`, `effective_at` und die Operation `upsert` oder `withdraw`. Die Intervallprojektion wird in `policy_time_intervals` mit allen vier Grenzen gespeichert. Bei Änderungen wird sie gemeinsam mit dem Journal und der Outbox in derselben Transaktion aktualisiert. Eine Rücknahme entfernt die Änderung aus der jeweils neuen Sicht. Frühere technische Sichten bleiben erhalten. Bei gleichen fachlichen Startdaten gewinnt die zuletzt erfasste Änderung. Bei identischen Erfassungszeitpunkten entscheidet die höhere Versions-ID.

Jede Zeitscheibe nennt mit `change_code` die Änderung, durch die sie entstanden ist, siehe [Änderungsschlüssel](aenderungsschluessel.md).

## Beispiel

Ein Vertrag beginnt am 1. Januar. Am 2. Dezember wird ein Storno zum 1. Juni erfasst. Am 3. Dezember wird das Storno zurückgenommen.

| Technisch von | Technisch bis | Fachlich von | Fachlich bis | Stand |
| --- | --- | --- | --- | --- |
| 1. Dezember | 2. Dezember | 1. Januar | offen | aktiv |
| 2. Dezember | 3. Dezember | 1. Januar | 1. Juni | aktiv |
| 2. Dezember | 3. Dezember | 1. Juni | offen | storniert |
| 3. Dezember | offen | 1. Januar | offen | aktiv |

Die Datumsangaben sind beispielhaft. Technische Zeitpunkte werden tatsächlich als UTC-Zeitstempel gespeichert.

## Zugriff

Unter **Neuanträge** zeigt **Gültigkeitsintervalle anzeigen** beide Achsen. `GET /api/internal/policies/{id}/intervals` liefert die Projektion. `GET /api/internal/policies/{id}/at` wählt mit `effective_at` und optional `known_at` eine Sicht aus. `POST /api/internal/policies/{id}/withdraw-cancellation` nimmt eine Stornoänderung mit leerem JSON-Objekt zurück.

Die Rücknahme ist in der Demo auf Stornoänderungen begrenzt. Sie erzeugt ein eigenes Ereignis zur fachlichen Prüfung. Es erfolgt kein Versand. Bestehende Datenbanken werden beim Öffnen um die Operationsspalte erweitert und ihre Intervallprojektionen werden nachgezogen.
