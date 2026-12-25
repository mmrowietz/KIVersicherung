# Vertragsverlängerung

Befristete Verträge verlängern sich um ein Jahr, sofern das Produkt das bei Vertragsschluss vorsieht. Der [Tageslauf](tageslauf.md) entscheidet 30 Tage vor dem Ende.

## Abnahmekriterien

1. Ein befristeter Vertrag, der nicht gekündigt ist, wird 30 Tage vor dem Ende geprüft. Je Vertragsende entsteht genau eine Entscheidung, auch bei wiederholtem Lauf. Verpasste Verlängerungen werden nachgeholt.
2. Annahmeregeln und Vertragsgrenze werden für den neuen Zeitraum erneut geprüft, für den Versicherungsnehmer zum Verlängerungstag.
3. Bei Annahme entstehen neuer Zeitraum, Rechnung und Mitteilung gemeinsam oder gar nicht. Der Beitrag verwendet das Alter zum Verlängerungstag.
4. Bei Ablehnung läuft der Vertrag aus. Grund und Regelversion werden gespeichert, der Kunde erhält eine Mitteilung.
5. Eine Kündigung zum Vertragsende verhindert die Verlängerung oder hebt eine schon erfasste auf. Der berechnete Beitrag wird gutgeschrieben. Die Rücknahme der Kündigung stellt die Verlängerung wieder her.
6. Spätere Änderungen, ein Wechsel des Versicherungsnehmers und Berichtigungen wirken auch im neuen Zeitraum. Ein bereits gemeldeter Umzug, der erst nach dem bisherigen Ende gilt, geht nicht verloren.
7. Verträge ohne vereinbarte Verlängerung und unbefristete Verträge bleiben unverändert.

## Regeln

| Regel | Festlegung |
| --- | --- |
| Vereinbarung | `renewal_rules` der Produktversion. Bei der Policierung wird die Regelversion im Vertrag gespeichert (`renewal_ruleset`). Früher geschlossene Verträge ohne diese Angabe laufen aus. |
| Vorlauf | 30 Tage, derselbe wie bei der Folgerechnung. So entsteht die Rechnung mit der Verlängerung. |
| Versicherungsjahr | Beginnt mit der Verlängerung neu, auch wenn die erste Laufzeit kürzer oder länger als ein Jahr war. |
| Tarif | Die Tarifversion, die der Vertrag am Ende hat, bleibt. Bietet sie für das neue Alter keinen Beitrag, wird die Verlängerung abgelehnt. |
| Geburtsdatum | Fehlt es im Vertrag, gilt das bisherige Alter weiter. |
| Neuer Vertrag des Kunden | Beginnt ein anderer Vertrag derselben Sparte im neuen Zeitraum, ist die Vertragsgrenze überschritten und der alte Vertrag läuft aus. |
| Kündigung | Bis zum Ende selbst möglich, mit der Frist des Produkts. Sie gilt auch nach der Mitteilung, für den Kunden zu jedem Tag. |
| Ablehnung | Gilt für dieses Vertragsende und diesen Kunden endgültig. Danach ist ein neuer Antrag nötig. |

Die Vorgänge `contract_renewal` und `contract_expiry` mit ihren Folgen stehen im [Vorgangskatalog](vorgangskatalog.md).

## Umsetzung

- `backend/modules/products/renewal.py`: Verlängerungsregel der Produktversion.
- `backend/modules/policies/renewals.py`: vereinbartes Ende, fällige Verträge und Entscheidungen. Alle Abläufe lesen das Vertragsende über `agreed_end`, nicht aus dem Erststand.
- `backend/database/renewal_store.py`: Prüfung und Ausführung je Vertrag. Der Lauf heißt `contract-renewals` und kommt vor den Folgerechnungen. Eine zum selben Tag angekündigte [Beitragsanpassung](beitragsanpassung.md) ist im mitgeteilten Beitrag enthalten.
- Eine Verlängerung ist eine Vertragsänderung (`policy_changes`, Art `renewal`, mit `renewed_until`). Dadurch wird sie bei Kündigung, Rücknahme und Berichtigung wie jede Änderung neu abgeleitet.
- [`change_reviews`](aenderungspruefungen.md) hält jede Entscheidung mit Prüfungen, Regelversionen und Ergebnis. Migration v027 hat `policy_renewals` dorthin übernommen.

## Architekturentscheidung

Das Ende steht weiterhin unverändert im Erststand. Verlängerungen kommen als eigene Einträge hinzu, statt es zu überschreiben. So bleibt sichtbar, welches Ende zu welchem Zeitpunkt vereinbart war, und die bitemporale Projektion braucht keinen Sonderweg.

## Grenzen

- Die Ablehnung einer Verlängerung hat keine längere Vorfrist als 30 Tage. Die Regel ist fiktiv und rechtlich nicht geprüft.
- Mitteilungen werden erstellt. Der [Versand](dokumentenversand.md) ist simuliert.
- Der Kunde kann die Verlängerung nicht vorab abwählen. Er kündigt zum Vertragsende.
- Beginnt ein neuer Vertrag erst im Laufe des neuen Zeitraums, entsteht nach dem Auslaufen eine Lücke. Die Mitteilung nennt das Ende.
