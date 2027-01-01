# Versicherungsnehmerwechsel

## Abnahmekriterien

1. Jeder Vertrag hat zu jedem Zeitpunkt genau einen vorhandenen Kunden. Frühere Zuordnungen und abgelehnte Anfragen bleiben abfragbar.
2. Vertragsgrenze des neuen Kunden, Tarifmerkmale und Annahmeregeln der Produktversion werden geprüft.
3. Beitrag, Anschrift, Geburtsdatum, Familienstand und Kinderzahl stammen ab dem Wechsel vollständig vom neuen Kunden.
4. Jeder Kunde schuldet genau seine Zeit. Offene Posten bleiben beim bisherigen Kunden (Entscheidung E5).
5. Der bisherige Kunde sieht im Portal nur Unterlagen seiner Zeit, der neue nur die ab dem Wechsel. Schreiben an den einen nennen den anderen nicht.
6. Beide erhalten ein Dokument. Alles entsteht gemeinsam oder gar nicht.
7. Mitarbeitende erfassen den Wechsel intern. Ohne sie läuft die [Übertragung im Portal](#übertragung-im-portal).

## Übertragung im Portal

Zwei Personen übertragen einen Vertrag ohne Mitarbeitende. Abnahmekriterien (Gutachten B5):

1. Nur der Versicherungsnehmer lädt ein, mit zweitem Faktor. Vorher sieht er, dass seine offenen Beträge bei ihm bleiben. Der Code wird einmal angezeigt und gilt begrenzt.
2. Die neue Person braucht Vertragsnummer und Code. Vor ihrer Zustimmung erhält sie alle Unterlagen wie bei einem Antrag und sieht ihren Beitrag, den Wirksamkeitstag und wer offene Beträge trägt.
3. Ohne Zustimmung beider gibt es keinen Wechsel. Bis zur Ausführung kann jede Seite ihre Zustimmung zurückziehen.
4. Es gelten die Annahmeregeln des Antrags. Eine Ablehnung nennt den Grund und den Weg zu einer Person. Diese kann die Ablehnung aufheben.
5. Ausgeführt wird frühestens nach Ablauf von 14 Tagen Widerrufsfrist der neuen Person, mit denselben Folgen wie beim internen Wechsel.
6. Eine Person, die schon Kunde ist, stimmt angemeldet im Portal zu. Ohne Anmeldung prüft eine Person die Identität, ohne dass die Antwort etwas über Bestandsdaten verrät.
7. Ergibt die Ausführung etwas anderes als die Zustimmung, etwa einen anderen Beitrag, führt die Regel nichts aus und eine Person prüft.

## Regeln

- Der Wechsel gilt frühestens ab heute, erst nach Versicherungsbeginn und frühestens am 15. Tag nach dem Antrag. Das [Widerrufsrecht](../zahlung/widerruf-fristen.md) kann länger bestehen. Es endet, sobald der Vertrag übergegangen ist.
- Gekündigte, widerrufene und vorher endende Verträge lassen sich nicht übertragen.
- Der neue Kunde wird ausgewählt oder neu erfasst. Bei ähnlichen Kunden muss die Neuanlage ausdrücklich bestätigt werden. Ein Geburtsdatum ist Pflicht.
- Ein weiterer Wechsel ist erst ab dem Datum des letzten möglich. Am selben Tag ersetzt er ihn. Mit dem bisherigen Kunden als Ziel wird ein geplanter Wechsel so zurückgenommen.
- Eine Kündigung vor dem geplanten Wechsel macht ihn unwirksam, ihre Rücknahme stellt ihn wieder her. Vor einen bereits wirksamen Wechsel kann nicht gekündigt werden.
- Rückwirkende Änderungen des bisherigen Kunden enden am Wechsel. Seine Planungen für die Zeit danach entfallen.

## Datenmodell

`issued_policies.customer_id` ist der erste Versicherungsnehmer. Jeder Wechsel ist eine Zeile in `policy_changes` mit `kind = 'holder'` und dem neuen Kunden. Der Vertragsstand trägt dadurch die `customer_id`, die Historie folgt den vorhandenen bitemporalen Intervallen. `backend/modules/policies/holders.py` leitet daraus die Zeiträume ab.

[`change_reviews`](../vertrag/aenderungspruefungen.md) protokolliert jede geprüfte Anfrage mit Ergebnis, Regelversion, Begründung und Konto. Rechnungen, Zahlungen, Dokumente und Mahnverfahren haben eine eigene, unveränderliche `customer_id`. Migration v012 ergänzt sie für den Bestand aus der Police.

## Abrechnung

- Der bisherige Kunde erhält eine Gutschrift für den Rest des Versicherungsjahres, der neue eine Beitragsrechnung dafür. Ab dem nächsten Jahr entsteht nur noch dessen Folgerechnung. Liegt der Wechsel darin, wird sie geteilt.
- Die Zahlweise gehört zum Vertrag und gilt weiter.
- Jeder Kunde hat ein eigenes Konto. Guthaben und Forderungen verschiedener Kunden werden nicht verrechnet, gemahnt wird jeder für sich.
- Nur Rückstände des heutigen Versicherungsnehmers können zu einer Kündigung wegen Zahlungsverzugs führen.
- Das Lastschriftmandat des bisherigen Kunden wird ab dem Wechsel nicht mehr verwendet.

## API

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| POST | `/api/internal/policies/{id}/holder` | `effective_at`, `family`, `children`, `reason`, dazu `customer_id` oder `customer` mit optional `create_new`, optional `birth_date` |
| GET | `/api/internal/policies/{id}/holders` | Zeiträume und Anfragen |
| GET | `/api/internal/policies/{id}/account` | optional `customer_id`, `parties` nennt alle Konten |

Übertragung durch die Beteiligten:

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET, POST | `/api/customer/policies/{id}/transfer` | Stand und Einladung, nur mit zweitem Faktor |
| POST | `/api/customer/policies/{id}/transfer/withdraw` | Zurückziehen |
| POST | `/api/public/transfers/look`, `preview`, `consent`, `review`, `withdraw` | `contract_number`, `code`, bei `preview` und `consent` dazu `person`, `family`, `children`, bei `consent` `information` und `accepted` |
| POST | `/api/customer/transfers/look`, `preview`, `consent`, `/{id}/withdraw` | Für angemeldete Kunden ohne `person`. `GET /api/customer/transfers` listet eigene Übernahmen |
| GET, POST | `/api/internal/transfers`, `/{id}/resolve` | `decision` (`accept` oder `reject`), `reason`, optional `customer_id` oder `create_new` |

Der Code steht nur als Hash im Bestand, die Einladung gilt 14 Tage und wird nach fünf Fehlversuchen ungültig (Regel `vertragsuebertragung-demo-v1`, `backend/modules/policies/transfers.py`). Vor der Zustimmung führt die App den Wechsel zur Probe aus und nimmt ihn zurück, damit Beitrag und Annahme stimmen. Der Tageslauf `contract-transfers` führt ihn frühestens am 15. Tag aus, mit denselben Folgen wie intern. Die Schritte stehen in `policy_transfers`, `policy_transfer_steps` und `policy_transfer_attempts`.

`payments` und `payouts` nehmen optional `customer_id` an. Ohne Angabe gilt das Konto der genannten Rechnung, sonst das des heutigen Versicherungsnehmers.

## Architekturentscheidung

Der Wechsel nutzt das Änderungsjournal des Vertrags statt einer eigenen Zuordnungstabelle. Damit gibt es nur eine Quelle dafür, wer wann Versicherungsnehmer ist, und Kündigung, Rücknahme und rückwirkende Änderungen wirken ohne Sonderfälle.

Dabei wurde ein Fehler im Bestand behoben: Bei mehreren Änderungen am selben Tag zählt jetzt die Reihenfolge ihrer Erfassung. Zuvor konnte eine spätere Fortschreibung die ältere Änderung nach vorn holen.

## Grenzen

- Kein rückwirkender Wechsel.
- Eine beim neuen Kunden bereits geplante spätere Anschriftsänderung wird nicht in den Vertrag übernommen. Sie ist nach dem Wechsel erneut zu erfassen.
- Eine Mahnsperre gilt für alle Konten des Vertrags.
- Nach einem [Todesfall](todesfall.md) erfolgt die Übertragung über die Todesfallmeldung. Nur dort lässt sie sich vollständig aufheben.
- Das Portalkonto des neuen Kunden wird gesondert angelegt.
- Wer eingeladen wird und nie Kunde wird, dessen Angaben entfallen erst mit der Löschung der Daten des bisherigen Versicherungsnehmers.
- Rechtliche Voraussetzungen des Wechsels, etwa Zustimmungen, sind nicht geprüft. Die Regeln sind Demoannahmen.
