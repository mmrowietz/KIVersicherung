# Vertragsverlängerung

Befristete Verträge verlängern sich um ein Jahr, sofern das Produkt das bei Vertragsschluss vorsieht. Der [Tageslauf](../betrieb/tageslauf.md) verlängert 30 Tage vor dem Ende. Spricht eine Regel dagegen, erfährt es eine Person rechtzeitig. Nur ihre Kündigung verhindert die Verlängerung.

## Abnahmekriterien

1. Ein befristeter Vertrag, der nicht gekündigt ist, wird 30 Tage vor dem Ende geprüft. Je Vertragsende entsteht genau eine Entscheidung, auch bei wiederholtem Lauf. Verpasste Verlängerungen werden nachgeholt.
2. Annahmeregeln und Vertragsgrenze werden für den neuen Zeitraum erneut geprüft, für den Versicherungsnehmer zum Verlängerungstag.
3. Bei Annahme entstehen neuer Zeitraum, Rechnung und Mitteilung gemeinsam oder gar nicht. Der Beitrag verwendet das Alter zum Verlängerungstag.
4. Kein Vertrag endet nur, weil eine Regel gegen die Verlängerung spricht. Der Grund wird ab 130 Tagen vor dem Ende einer Person vorgelegt. Entscheidet sie nicht rechtzeitig, verlängert sich der Vertrag.
5. Eine Produktversion, die um mehr als ein Jahr verlängert, wird abgelehnt (§ 11 Abs. 1 VVG).
6. Eine Kündigung zum Vertragsende verhindert die Verlängerung oder hebt eine schon erfasste auf. Der berechnete Beitrag wird gutgeschrieben. Die Rücknahme der Kündigung stellt die Verlängerung wieder her.
7. Spätere Änderungen, ein Wechsel des Versicherungsnehmers und Berichtigungen wirken auch im neuen Zeitraum. Ein bereits gemeldeter Umzug, der erst nach dem bisherigen Ende gilt, geht nicht verloren.
8. Verträge ohne vereinbarte Verlängerung und unbefristete Verträge bleiben unverändert.

## Regeln

| Regel | Festlegung |
| --- | --- |
| Vereinbarung | `renewal_rules` der Produktversion. Bei der Policierung wird die Regelversion im Vertrag gespeichert (`renewal_ruleset`). Früher geschlossene Verträge ohne diese Angabe enden zum vereinbarten Tag. |
| Dauer | Höchstens ein Jahr. Regelversion `phv-renewal-demo-v2`. |
| Prüfung | Ab 130 Tagen vor dem Ende (`review_days`), solange eine [ordentliche Kündigung](versichererkuendigung.md) noch rechtzeitig zugehen kann. Sie braucht drei Monate, mindestens 90 Tage, und vier Tage bis zum Zugang. Damit bleibt gut ein Monat zum Entscheiden. |
| Vorlauf | 30 Tage, derselbe wie bei der Folgerechnung. So entsteht die Rechnung mit der Verlängerung. |
| Versicherungsjahr | Beginnt mit der Verlängerung neu, auch wenn die erste Laufzeit kürzer oder länger als ein Jahr war. |
| Tarif | Die Tarifversion, die der Vertrag am Ende hat, bleibt. Bietet sie für das neue Alter keinen Beitrag, ist das ein Grund dagegen. Kündigt niemand, gilt das bisherige Alter weiter. |
| Geburtsdatum | Fehlt es im Vertrag, gilt das bisherige Alter weiter. |
| Neuer Vertrag des Kunden | Beginnt ein anderer Vertrag derselben Sparte im neuen Zeitraum, ist die Vertragsgrenze überschritten. Auch das ist ein Grund dagegen. |
| Kündigung | Bis zum Ende selbst möglich, mit der Frist des Produkts. Sie gilt auch nach der Mitteilung, für den Kunden zu jedem Tag. |
| Vorschlag | Je Vertragsende und Kunde höchstens einer. Eine Person kündigt ordentlich zum Vertragsende oder lehnt ab, beides mit [Begründung aus dem Katalog](../schaden/fallaufbereitung-begruendungen.md). Er verschwindet, wenn der Grund entfällt oder die Frist vorbei ist. |
| Frühere Ablehnungen | Bis `renewal-run-demo-v1` lehnte eine Regel allein ab. Diese Entscheidungen gelten weiter, der Vertrag endet zum vereinbarten Tag (Zustand `expiring`). |

Die Vorgänge `nonrenewal_proposal`, `insurer_ordinary` und `contract_renewal` stehen im [Vorgangskatalog](../betrieb/vorgangskatalog.md).

**Warum eine Person?** Wer nicht verlängert, nimmt dem Kunden den Schutz. Das wirkt wie eine Kündigung (Art. 22 DSGVO). Für die Verlängerung selbst ist keine Person nötig, sie erfüllt den Vertrag. Einschätzung: Gutachten B8 in [Gutachten zur Automatisierung](../recht/automatisierungsgutachten.md).

## Umsetzung

- `backend/modules/products/renewal.py`: Verlängerungsregel der Produktversion.
- `backend/modules/policies/renewals.py`: vereinbartes Ende, fällige Verträge und Entscheidungen. Alle Abläufe lesen das Vertragsende über `agreed_end`, nicht aus dem Erststand.
- `backend/database/termination_store.py`: Vorschlag gegen die Verlängerung im Lauf `termination-proposals`, Tabelle `termination_proposals` mit `term_end`, Grund und Regelversionen (Migration v047).
- `backend/database/renewal_store.py`: Prüfung und Ausführung je Vertrag. Spricht bei der Verlängerung noch etwas dagegen, steht es in ihrer Entscheidung. Der Lauf heißt `contract-renewals` und kommt vor den Folgerechnungen. Eine zum selben Tag angekündigte [Beitragsanpassung](beitragsanpassung.md) ist im mitgeteilten Beitrag enthalten.
- Eine Verlängerung ist eine Vertragsänderung (`policy_changes`, Art `renewal`, mit `renewed_until`). Dadurch wird sie bei Kündigung, Rücknahme und Berichtigung wie jede Änderung neu abgeleitet.
- [`change_reviews`](aenderungspruefungen.md) hält jede Entscheidung mit Prüfungen, Regelversionen und Ergebnis. Migration v027 hat `policy_renewals` dorthin übernommen.

## Architekturentscheidung

Das Ende steht weiterhin unverändert im Erststand. Verlängerungen kommen als eigene Einträge hinzu, statt es zu überschreiben. So bleibt sichtbar, welches Ende zu welchem Zeitpunkt vereinbart war, und die bitemporale Projektion braucht keinen Sonderweg.

## Grenzen

- Altersgrenzen und andere Annahmeregeln sind fiktiv. Ein Alter darf die Verlängerung nur mit statistischer Grundlage verhindern (§ 20 AGG).
- Entsteht ein Grund erst, wenn die Kündigungsfrist abgelaufen ist, verlängert sich der Vertrag um ein Jahr.
- Die Regeln sind rechtlich nicht geprüft.
- Mitteilungen werden erstellt. Der [Versand](../betrieb/dokumentenversand.md) ist simuliert.
- Der Kunde kann die Verlängerung nicht vorab abwählen. Er kündigt zum Vertragsende.
- Beginnt ein neuer Vertrag erst im Laufe des neuen Zeitraums, entsteht nach einer Kündigung eine Lücke.
