# Ereignisse und Prüfliste

Fachliche Daten und Ereignisse werden unabhängig von Folgeaktionen vollständig und historisiert gespeichert. Versionierte Regeln werten jedes Ereignis aus. Nur unklare Fälle gehen an einen Menschen.

## Abnahmekriterien

1. Der [Tageslauf](tageslauf.md) wertet jedes Vertragsereignis genau einmal aus.
2. Ein Ereignis gilt nur als erledigt, wenn die erwarteten Dokumente im selben Vorgang entstanden sind. Die Auswertung erstellt selbst nichts.
3. Importe, unbekannte Ereignisse, fehlende Dokumente und entfallene Kundenänderungen erscheinen in der Prüfliste.
4. Mitarbeitende schließen einen Eintrag mit Begründung ab. Person und Zeitpunkt werden gespeichert, ein zweiter Abschluss ist nicht möglich.
5. Frühere Entscheidungen bleiben mit ihrer Regelversion unverändert.

## Regeln `policy-events-demo-v3`

| Ereignis | Erwartete Dokumente aus demselben Vorgang |
| --- | --- |
| `PolicyIssued` | Versicherungsschein und Rechnung |
| `PolicyApplicationRevoked` | Bestätigung des Widerrufs |
| `PolicyCancelled` | Kündigungsschreiben, Schreiben zum Todesfall oder Korrektur nach zurückgenommener Todesfallmeldung |
| `PolicyCancellationWithdrawn` | Bestätigung der Rücknahme |
| `PolicyChanged` | Nachtrag, Versicherungsschein oder Mitteilung zur Beitragsanpassung |
| `PolicyRenewed` | Mitteilung zur Verlängerung |
| `PolicyChangeRevised` | Schreiben des auslösenden Vorgangs |

Zuerst wird die Herkunft geprüft: Alles außer `regular` und `correction` geht zur Prüfung. Entfällt eine vom Kunden veranlasste Änderung, etwa durch eine frühere Kündigung, geht auch das zur Prüfung, weil kein Schreiben sie nennt. Entfallene Verlängerungen und Beitragsanpassungen brauchen keine Prüfung.

Neue Vertragsereignisse sind in `backend/automation/rules.py` zu ergänzen, sonst gehen sie zur Prüfung. Schäden erzeugen keine Vertragsereignisse und haben [eigene Abläufe](../schaden/schadenentscheidung.md).

## Umsetzung

- Vertragsstand, Ereignis und Outbox-Eintrag entstehen in der Transaktion des Vorgangs. Für Ereignisse von außen gibt es `backend.automation.store.record_policy_event`. Wiederholungen mit derselben Ereignis-ID und denselben Angaben erzeugen keinen weiteren Eintrag, abweichende Angaben werden abgelehnt.
- Der Lauf `event-decisions` wertet offene Ereignisse je Vertrag aus. Von Hand geht das mit `python3 -m backend.automation`.
- Dokumente gehören zu einem Ereignis, wenn Vertrag und Erfassungszeitpunkt übereinstimmen. Alle Folgen eines Vorgangs tragen denselben Zeitpunkt.
- `action_decisions` enthält je Ereignis eine Entscheidung: `completed` oder `review`. `ready` kommt nur in Entscheidungen der ersten Regelversion vor.
- `action_decision_closures` (Migration v024) enthält den Abschluss mit Begründung. Die Datenbank erlaubt ihn nur einmal und nur für Einträge der Prüfliste.
- Die Begründung ist im [Personenbezugskatalog](../recht/auskunft-loeschung.md) erfasst. Bei einem Wechsel des Versicherungsnehmers endet sie mit der ersten Löschung.

## Oberfläche und Schnittstellen

**Interne Steuerung → Prüfliste** zeigt offene Einträge, höchstens 100, älteste zuerst. **Technischer Arbeitsplatz → Automatisierung** zeigt die letzten 100 Ereignisse mit Entscheidung.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/internal/event-reviews` | Offene Einträge, ihre Zahl und die Zahl noch nicht ausgewerteter Ereignisse |
| POST | `/api/internal/event-reviews/{id}/close` | `reason` |
| GET | `/api/technical/automation/history` | Ereignisse und Entscheidungen |

## Grenzen

- Ein Ereignis erscheint erst nach dem nächsten Tageslauf in der Prüfliste.
- Geprüft wird, ob ein Dokument der passenden Art entstanden ist, nicht sein Inhalt.
- Ein Abschluss ändert keinen Vertrag. Nötige Korrekturen laufen über die jeweiligen Vorgänge.
- Es gibt weder Zuständigkeiten noch Fristen für offene Einträge.
