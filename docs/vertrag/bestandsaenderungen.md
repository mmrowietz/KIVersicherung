# Bestandsänderungen

## Umfang und Abnahme

- Storno, Familienstandswechsel, Kinderzahl und Umzug werden mit Begründung, Erfassungszeit und fachlichem Wirksamkeitsdatum gespeichert.
- Die gebundene Produktversion entscheidet über eine neue Beitragsberechnung. Regelversion, Gründe und Berechnung bleiben erhalten.
- Familienstandswechsel ändern den Vertrag. Anschriftsänderungen ändern die Kundenversion und berücksichtigen zugehörige Verträge.
- Rückwirkende Änderungen schreiben geplante spätere Stände fort. Frühere technische Sichten bleiben lesbar.
- Storno und Rücknahme bleiben historisiert. Vertragsgrenzen werden bei der Rücknahme erneut geprüft.

## Produktregeln

Jede Produktversion benötigt `change_pricing_rules`. Die Regel klassifiziert alle unterstützten Änderungsmerkmale und besitzt eine Versionskennung. Im fiktiven Privathaftpflichttarif lösen Familienstand, Kinderzahl, Postleitzahl und ein berichtigtes Geburtsdatum eine Neuberechnung aus. Straße, Hausnummer und Ort allein behalten den Beitrag. Name und E-Mail sind keine Tarifparameter. Die Berechnung verwendet die Produktversion, die der Vertrag am Wirksamkeitsdatum hat. Sie ändert sich nur durch einen [Tarifwechsel](tarifwechsel.md). Eine Neuberechnung speichert die Eingaben und das Ergebnis separat in `policy_premium_calculations`. `policy_change_evaluations` protokolliert auch Entscheidungen ohne Neuberechnung.

## Zeitmodell

Die Erfassungszeit ist ein UTC-Zeitstempel. Fachliche Daten haben Tagesauflösung. Alle Intervalle sind halboffen. `policy_changes` enthält die ursprünglichen Vorgänge. Das Vertragsjournal und seine Intervallprojektion bilden den jeweils bekannten Stand ab. Bei rückwirkenden Änderungen werden spätere Änderungen aus ihren ursprünglichen Eingaben erneut abgeleitet. Bereits gespeicherte Berechnungen und technische Sichten bleiben erhalten. Ein geplantes Storno unterdrückt spätere Vertragsänderungen. Bei seiner Rücknahme können diese wieder wirksam werden. Anschriftsänderungen bleiben auch bei einem geplanten Storno gespeichert.

Änderungen an Kunden und betroffenen Verträgen erfolgen in einer lokalen Transaktion. Vertragsereignisse und Outbox-Einträge werden gemeinsam mit dem Stand gespeichert. Korrekturen und Ereignisse ohne Folgeregel gehen im lokalen Worker zur Prüfung. Es erfolgt kein Versand.

## Bedienung und API

Unter **Neuanträge** stehen bei Policen Storno, Familienänderung und die Anzeige der Preisentscheidungen bereit. Unter **Kunden** wird ein Umzug über die Anschriftsfelder erfasst.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| POST | `/api/internal/policies/{id}/cancel` | `effective_at`, `reason` |
| POST | `/api/internal/policies/{id}/withdraw-cancellation` | Leeres JSON-Objekt |
| POST | `/api/internal/policies/{id}/changes` | `changes` mit `family` und/oder `children`, `effective_at`, `reason` |
| POST | `/api/internal/customers/{id}/changes` | `changes` mit Kundenmerkmalen, `effective_at`, `reason` |
| POST | `/api/internal/customers/{id}/birth-date` | `birth_date`, `reason`, siehe [Kundenidentität](../kunden/kundenidentitaet.md) |
| GET | `/api/internal/policies/{id}/changes` | Vorgänge, Preisentscheidungen und Berechnungen |
| GET | `/api/internal/policies/{id}/at` | `effective_at`, optional `known_at` |

Jede Änderung wird abgerechnet und dokumentiert, siehe [Abrechnung bei Vertragsänderungen](aenderungsabrechnung.md). Die Demo erzeugt keine rechtsverbindlichen Erklärungen, Abrechnungen, Erstattungen oder Schreiben. Fachliche Stornogründe, Fristen, Beitragsabgrenzung und Dokumentversand benötigen vor einem produktiven Einsatz eigene Regeln und Prozesse.
