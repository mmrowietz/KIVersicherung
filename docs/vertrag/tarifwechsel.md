# Tarifwechsel

Ein Vertrag wechselt zu einem Datum auf eine andere Produktversion desselben Produkts.

## Abnahmekriterien

1. Nur Wechsel, die die bisherige Produktversion zulässt, sind möglich. Das neue Angebot muss zum Datum gültig sein.
2. Vor der Bestätigung sind bisheriger und neuer Jahresbeitrag sowie alle Leistungsunterschiede sichtbar. Ändert sich der Beitrag bis zur Bestätigung, wird der Wechsel nicht ausgeführt.
3. Es gelten die Annahmeregeln der neuen Version und das Alter am Wechseltag. Eine Ablehnung wird mit Grund und Regelversion gespeichert, der bisherige Tarif gilt weiter.
4. Bei Annahme entstehen Vertragsstand, Nachtrag und taggenauer Beitragsausgleich gemeinsam oder gar nicht.
5. Die frühere Version bleibt für die Zeit vor dem Wechsel maßgeblich, auch bei einer späteren rückwirkenden Berichtigung.
6. Spätere Vorgänge verwenden Regeln, Fristen und Beitrag der Version, die dann gilt. Das betrifft Änderungen, Kündigung, Versicherungsnehmerwechsel und Verlängerung.
7. Kunden wechseln nur eigene Verträge und nur für ihre Zeit. Ein früherer Versicherungsnehmer sieht den Wechsel nicht.

## Regeln

| Regel | Festlegung |
| --- | --- |
| Zulässige Wechsel | `tariff_change_rules` der Produktversion. `demo-1` nach `demo-2`, `demo-3` oder `demo-4`, die drei neueren untereinander in jede Richtung. |
| Vereinbarkeit | Beide Versionen haben dasselbe Produkt, dieselbe Sparte, Vertragsgrenze und Zahlweisenregel. Sieht die alte eine Verlängerung vor, muss es auch die neue. Der Katalog prüft das beim Start. |
| Datum | Ab heute und während eines aktiven Vertrags. |
| Fristen | Für eine Kündigung gelten die Fristen des Tarifs am Tag ihrer Erfassung. Der Widerruf des Antrags folgt weiter der Version bei Antragstellung. |
| Weiterer Wechsel | Ist später schon ein Tarifwechsel erfasst, ist ein weiterer erst ab dessen Datum möglich. |
| Versicherungsnehmerwechsel | Ist einer für später geplant, kann der Tarif erst ab dessen Datum gewechselt werden, weil die neue Person sonst nicht geprüft wäre. Ein später erfasster Versicherungsnehmerwechsel hebt Tarifwechsel nach seinem Datum auf. Fallen beide auf denselben Tag, wird die neue Person für den neuen Tarif geprüft. |
| Beitrag | Neuberechnung mit dem Alter am Wechseltag. Ohne Geburtsdatum gilt das bisherige Alter. |

`demo-3` ist fiktiv: 20 statt 10 Millionen EUR Deckung, zusätzlich Schlüsselverlust, höhere Grundbeiträge und sonst dieselben Faktoren und Regeln wie `demo-2`. Er ist auch für Neuanträge verfügbar, Voreinstellung bleibt `demo-2`. `demo-4` gliedert die [Leistungen](leistungen-bedingungen.md) fein. Aufgeteilte Leistungen nennt der Vergleich als aufgeteilt.

Der Vorgang `tariff_change` mit seinen Folgen steht im [Vorgangskatalog](../betrieb/vorgangskatalog.md).

## Umsetzung

- `backend/modules/products/tariff_change.py`: Wechselregel, Prüfung der Vereinbarkeit und Leistungsunterschiede.
- `backend/modules/policies/tariffs.py`: gültige Produktversion eines Vertrags zu einem Tag. Alle Abläufe im Bestand lesen sie dort, nicht aus dem Antrag.
- `backend/database/tariff_store.py`: Vergleich, Prüfung und Ausführung. `tariff_requests.py` führt das Protokoll.
- Ein Tarifwechsel ist eine Vertragsänderung (`policy_changes`, Art `tariff`, mit `tariff_version`). Der Vertragsstand enthält ab dann `tariff_version`.
- Beiträge im Vergleich enthalten die [Anpassungen](beitragsanpassung.md), die der Vertrag im Zieltarif schon hatte.
- [`change_reviews`](aenderungspruefungen.md) hält jede Anfrage mit beiden Versionen, Beiträgen und Ergebnis. Migration v027 hat `policy_tariff_requests` dorthin übernommen.
- `webapp/tariff-change.mjs`: Vergleich und Bestätigung in Policenverwaltung und Kundenportal. Bei einer Ablehnung lässt sich der Antrag trotzdem stellen, damit sie gespeichert wird. Der Vergleich allein speichert nichts.

## Schnittstellen

- `GET /api/{internal|customer}/policies/{id}/tariff?effective_at=` liefert den heutigen Tarif und je Ziel Ergebnis (`accepted`, `rejected`, `unavailable`), Beitrag, Leistungsunterschiede und Grund, dazu frühere Anfragen. Dabei wird nichts gespeichert.
- `POST /api/{internal|customer}/policies/{id}/tariff` mit `version`, `effective_at`, `expected_premium` und optional `reason`

## Architekturentscheidung

Die Tarifberechnung des Antrags bleibt unverändert. Die geltende Version folgt aus dem bitemporalen Vertragsstand wie Alter oder Anschrift. Eine zweite Zuordnungstabelle mit eigenen Zeiträumen könnte davon abweichen und entfällt.

## Grenzen

- Ein geplanter Tarifwechsel lässt sich nicht zurücknehmen. Am selben Tag kann zurückgewechselt werden, sofern der Tarif das zulässt.
- Ist die Verlängerung schon erfasst, bleibt sie bei einem Wechsel davor bestehen. Der neue Tarif gilt dann ohne weitere Prüfung auch im neuen Zeitraum.
- Die Ansicht der Neuanträge zeigt weiter den beantragten Tarif, die Policenübersicht den geltenden.
- Ein Wechsel zu einem anderen Produkt oder in eine andere Sparte ist nicht möglich.
- Tarife und Regeln sind fiktiv. Beratung, Widerrufsrecht und Pflichtinformationen zu einem Wechsel sind nicht umgesetzt und rechtlich zu prüfen.
