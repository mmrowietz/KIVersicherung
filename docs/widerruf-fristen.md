# Antragswiderruf und Stornofristen

## Abnahme und Annahmen

- Die gebundene Produktversion definiert Widerrufsfrist, Stornovorfrist und zulässige Rückdatierung.
- Fristen werden anhand des serverseitigen Eingangs und fachlicher Kalenderdaten geprüft. Grenztage sind getestet.
- Ein zulässiger Antragswiderruf verhindert die Policierung. Bei bereits policierten Anträgen wird die Police ab Versicherungsbeginn als widerrufen historisiert.
- Abgelehnte Fristprüfungen bleiben mit Regelversion und Begründung nachvollziehbar. Historische Kenntnisstände bleiben erhalten.
- Die Webapp zeigt die Produktfristen und ermöglicht den Widerruf.

## Produktregeln

Der fiktive Privathaftpflichttarif verwendet `phv-termination-demo-v1`. Der Widerruf ist bis einschließlich des 14. Kalendertags nach Antragseingang möglich. Maßgeblich ist der serverseitige Eingang des Widerrufs. Es zählen Kalendertage in Deutschland, siehe [fachlicher-tag.md](fachlicher-tag.md). Die Stornovorfrist beträgt 14 Kalendertage zwischen Eingang und gewünschtem Wirksamkeitsdatum. Rückdatierungen um höchstens 30 Kalendertage sind in dieser Demo möglich. Eine Stornierung am Eingangstag erfüllt die Vorfrist nicht.

Die Fristen sind fiktive Produktregeln. Gesetzliche Widerrufsrechte, Fristbeginn bei Dokumentenzugang und abweichende Vertragsbedingungen benötigen vor einem produktiven Einsatz eine eigene fachliche und rechtliche Prüfung. Die Demo erstellt keine Erstattungen oder Schreiben.

Die zulässigen Begründungen sind in [beendigungsgruende.md](beendigungsgruende.md) beschrieben.

## Historisierung

[`change_reviews`](aenderungspruefungen.md) speichert Eingangszeit, Wirksamkeitsdatum, Fristgrenze, Produktregelversion, Ergebnis und Begründungen. Ein verspäteter Widerruf ändert den Antragsstatus nicht. Ein erfolgreicher Widerruf erzeugt eine Antragsentscheidung. Bei einer bestehenden Police werden spätere Vertragsänderungen und Stornos in der neuen technischen Sicht zurückgenommen. Die Police ist ab Beginn widerrufen. Frühere Sichten bleiben abrufbar. Die Vertragsgrenze berücksichtigt nur aktive Zeiträume.

Nach einer Beitragserhöhung gilt statt der Stornofrist ein befristetes Sonderkündigungsrecht, siehe [Beitragsanpassung](beitragsanpassung.md).

## Bedienung und API

Unter **Neuanträge** beim Antrag **Neugeschäftsantrag widerrufen** öffnen. Über **Fristprüfungen anzeigen** sind auch abgelehnte Prüfungen sichtbar. Das Stornodatum wird anhand der Produktvorfrist vorgeschlagen.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/internal/products/versions` | Produktversionen mit Fristen |
| POST | `/api/internal/applications/{id}/revoke` | `reason` |
| GET | `/api/internal/applications/{id}/terminations` | Historie der Fristprüfungen |
| POST | `/api/internal/policies/{id}/cancel` | `effective_at`, `reason` |
