# Kündigung nach einem Schaden und Rücknahme der eigenen Kündigung

Schritt 20, Teil „Kündigung im Portal“ (Anforderungen A3 und A5). Beides läuft nach Regeln der Produktversion, ohne dass Mitarbeitende eingreifen. Weitere Wege aus dem Vertrag, etwa nach einer Anpassung oder beim Wegfall des Risikos, stehen unter [Falsche Angaben](../vertrag/anzeigepflicht.md).

## Abnahmekriterien

1. Nach jeder Entscheidung über einen Schaden kann der Kunde im Portal kündigen. Das Portal zeigt das Recht nur, solange es besteht, mit letztem Tag und zulässigen Terminen.
2. Der letzte Tag der Frist zählt noch, der Tag danach nicht mehr. Dasselbe gilt für den frühesten und den spätesten Termin.
3. Nur der heutige Versicherungsnehmer mit einem eigenen Schaden zu diesem Vertrag hat das Recht.
4. Der Kunde nimmt seine Kündigung bis zum Tag vor dem Vertragsende zurück. Die Kündigung des Versicherers, ein Todesfall oder ein anderer Vertrag für dieselbe Zeit schließen das aus.
5. Kündigung, Rücknahme, Beitragsausgleich und Schreiben entstehen gemeinsam oder gar nicht. Doppelte Anfragen ergeben einen Vorgang.
6. Jede Prüfung ist mit Regelversion, Frist und Grund gespeichert, auch eine abgelehnte.
7. Ein Produkt darf eine längere Frist nach einem Schaden festlegen, aber keine kürzere als das Gesetz.

## Kündigung nach einem Schaden

Vorgang `customer_after_claim` im [Vorgangskatalog](../betrieb/vorgangskatalog.md), Regeln `phv-termination-demo-v3`.

| Frage | Regel |
| --- | --- |
| Wann entsteht das Recht? | Mit jeder Entscheidung über einen Schaden: Leistung, Teilleistung oder Ablehnung. „Ohne Entscheidung geschlossen“ zählt nicht. Außerdem mit jeder [Klage gegen den Kunden](../schaden/abwehr-fuer-kunden.md), deren Verteidigung der Versicherer übernimmt |
| Wie lange? | `claim_cancellation_months` Monate ab Zugang, Demotarife ein Monat. Als zugegangen gilt die Mitteilung vier Tage nach der Entscheidung. Bei einer Klage während des Verfahrens und einen Monat nach seinem Ende |
| Zu welchem Tag? | Frühestens der Folgetag, spätestens das Ende des laufenden Versicherungsjahres |
| Wer? | Der heutige Versicherungsnehmer, wenn der Schaden von ihm stammt. Mitarbeitende erfassen einen Brief nach denselben Regeln |
| Vertrag schon gekündigt? | Eine eigene Kündigung lässt sich durch ein früheres Ende ersetzen. Kündigung des Versicherers und Todesfall gehen vor |

- Nach § 111 VVG besteht das Recht bei einer Ablehnung nur, wenn sie zu Unrecht erfolgte. Das müsste vor der Kündigung jemand feststellen. Die Regel verzichtet zugunsten der Kunden darauf.
- Wird eine Entscheidung später ersetzt oder entfällt sie, bleibt das Recht bestehen, denn die Mitteilung ist zugegangen. Eine neue Entscheidung beginnt eine neue Frist.
- Der Beitrag endet taggenau mit dem Vertrag.

## Rücknahme der eigenen Kündigung

- Möglich bis zum Tag vor dem Vertragsende. Der Vertrag läuft unverändert weiter, der Beitrag wird ausgeglichen, eine Bestätigung geht hinaus.
- Eine Kündigung wirkt einseitig, die Rücknahme braucht deshalb die Zustimmung des Versicherers. Die Regel erteilt sie vorab.
- Belegt ein anderer Vertrag des Kunden bereits die Zeit danach, bleibt die Kündigung bestehen.
- Mitarbeitende können weiterhin jede Kündigung zurücknehmen, auch nach dem Vertragsende, um Fehler zu berichtigen.
- Nach einem Todesfall gilt der eigene Ablauf, siehe [Todesfall](todesfall.md).

## Schnittstellen

| Methode | Pfad | Daten |
| --- | --- | --- |
| POST | `/api/{internal|customer}/policies/{id}/claim-cancellation` | `effective_at` |
| POST | `/api/{internal|customer}/policies/{id}/withdraw-cancellation` | leeres Objekt |

Die Policenliste nennt `claim_termination` (`decided_on`, `terminable_until`, `earliest`, `latest`) und `cancellation_withdrawable_until`. Beide sind leer, solange kein Recht besteht. Das Portal zeigt danach die Abschnitte **Nach einem Schaden kündigen** und **Kündigung zurücknehmen**.

## Speicherung

Jede Prüfung steht in `change_reviews`, siehe [Änderungsprüfungen](../vertrag/aenderungspruefungen.md): Ergebnis, Grund, Regelversion, letzter Tag der Frist und handelndes Konto. Eine Anfrage ohne entschiedenen Schaden oder zu einem Vertrag, dessen Ende der Versicherer oder ein Todesfall bestimmt, wird vor der Prüfung abgewiesen und nicht gespeichert. Migration v030 ergänzt den Schlüssel `customer_after_claim` und die Regeln für beide Arten. Bisherige Rücknahmen haben keine Prüfzeile.

## Grenzen

- Die Regeln folgen der Lesart von Claude und sind **nicht juristisch geprüft**. [Prüfaufträge](../recht/rechtsdatenbank.md#prüfaufträge) zu geänderten Vorgängen und Produkten gelten als veraltet.
- Die Weisung, es auf einen Rechtsstreit ankommen zu lassen (§ 111 Abs. 1 VVG), wird nicht einzeln erfasst. Die Übernahme der Verteidigung gilt als solche.
- Den Zugang der Entscheidung nimmt die Regel pauschal nach vier Tagen an, unabhängig vom tatsächlichen Versand.
