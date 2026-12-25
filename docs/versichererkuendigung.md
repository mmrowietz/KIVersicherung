# Kündigung durch den Versicherer

## Abnahmekriterien

1. Gründe und Fristen sind von der Kundenkündigung getrennt. Kundenkonten können diesen Weg nicht aufrufen.
2. Eine Kündigung wegen Zahlungsverzugs setzt eine abgeschlossene [Mahnung](mahnung.md) mit offener Rechnung voraus. Die Prüfung erfolgt bei der Entscheidung erneut.
3. Der Tageslauf schlägt nur vor. Es kündigt immer ein Mensch, sein Konto wird gespeichert.
4. Je Mahnverfahren entsteht höchstens ein Vorschlag. Zahlung, Mahnsperre, offener [Einspruch](einsprueche.md), laufendes [Verfahren](verfahren.md) dazu oder eine andere Kündigung blenden ihn aus.
5. Vertragsende, Schreiben, Gutschrift und Entscheidung entstehen gemeinsam oder gar nicht.
6. Kunden können eine Kündigung des Versicherers weder ersetzen noch zurücknehmen.
7. Keine Kündigung wirkt, bevor das Schreiben nach der angenommenen Zeit von vier Tagen zugegangen und die gesetzliche Frist abgelaufen ist.
8. Zahlt der Kunde nach einer Kündigung wegen Zahlungsverzugs rechtzeitig den genannten Betrag, besteht der Vertrag im selben Vorgang wie die Buchung fort. Niemand muss eingreifen.
9. Zu jeder Beendigung nennt der Katalog die Vorschriften. Eine Übersicht zeigt, welche noch keinen freigegebenen Befund hat.

## Gründe

| Grund | Voraussetzung | Zulässiges Datum |
| --- | --- | --- |
| `payment_default` Zahlungsverzug | letzte Mahnung zugestellt, ihre Frist und zwei Wochen seit der Zustellung abgelaufen, Rechnung offen, keine Mahnsperre, kein offener Einspruch und kein laufendes Verfahren zu den Beträgen. Nach deren Ende beginnen die zwei Wochen neu | ab dem angenommenen Zugang, also vier Tage nach heute |
| `insurer_ordinary` ordentliche Kündigung | keine | Ende eines Versicherungsjahres, drei Monate und mindestens 90 Tage ab Zugang. Bei befristeten Verträgen auch das vereinbarte Ende, das verhindert die [Verlängerung](vertragsverlaengerung.md). |
| `insurer_after_claim` Kündigung nach Schaden | [Leistung](schadenentscheidung.md) an den heutigen Versicherungsnehmer, noch gültig. Die Kündigung geht innerhalb eines Monats, höchstens 30 Tagen, nach der Entscheidung zu | ein Monat und mindestens 30 Tage ab Zugang |

Gründe, Fristen und Folgen stehen im [Vorgangskatalog](vorgangskatalog.md) der Produktversion.

## Ablauf

- Der Lauf `termination-proposals` folgt im [Tageslauf](tageslauf.md) auf die Mahnung und speichert Vorschläge in `termination_proposals`.
- Die Policenverwaltung zeigt offene Vorschläge oberhalb der Policen. Kündigen oder Ablehnen mit Begründung steht in `termination_proposal_decisions`.
- Jede Prüfung steht mit Ergebnis und Konto in [`change_reviews`](aenderungspruefungen.md), auch eine abgelehnte.
- Offene Beträge bleiben nach der Kündigung geschuldet. Die Gutschrift für die Zeit nach dem Vertragsende verringert sie.
- Interne Konten können die Kündigung zurücknehmen.

## Zahlung nach der Kündigung

Regel `cancellation-cure-demo-v1`, Vorgang `payment_default_cure`, Vorlage ist § 38 Abs. 3 VVG:

- Das Kündigungsschreiben nennt den offenen Beitrag und die Frist von einem Monat nach Zugang. `cancellation_cures` hält Betrag und Schreiben fest.
- Letzter Zahlungstag ist einen Monat nach der Zustellung. Fällt er auf ein Wochenende oder einen bundesweiten Feiertag, zählt der nächste Werktag. Ohne Zustellung beginnt die Frist nicht.
- Es zählt das Buchungsdatum der Zahlung, nicht der Tag der Erfassung. Teilzahlungen zählen zusammen. Rückbuchungen und Auszahlungen seit der Kündigung mindern die Summe.
- Mit dem vollen Betrag entfällt die Kündigung. Der Kunde erhält ein Schreiben, der Beitrag wird wieder voll berechnet. Hatte er vorher selbst gekündigt, gilt seine Kündigung wieder.
- Steht etwas entgegen, etwa ein neuer Vertrag oder eine Todesfallmeldung, bleibt die Zahlung gebucht. Grund und Zeitpunkt stehen in `cancellation_cure_results`, das Vertragskonto zeigt „Klärung nötig“.
- Wird die Zahlung später zurückgebucht, besteht der Vertrag weiter und ein neues Mahnverfahren beginnt.

## Prüfung gegen die Rechtsdatenbank

`legal_basis` im Vorgangskatalog nennt je Beendigung die Vorschriften. Unter [Prüfaufträge](rechtsdatenbank.md#prüfaufträge) zeigt „Beendigungen“ den Stand und legt fehlende oder veraltete Aufträge gemeinsam an. Befunde geben Menschen mit der Rolle `legal` frei.

## Schnittstellen

- `GET /api/internal/termination-proposals`
- `GET /api/internal/policies/{id}/insurer-cancellation` liefert je Grund frühestes Datum und Hinderungsgrund.
- `POST /api/internal/policies/{id}/insurer-cancellation` mit `reason`, `effective_at`
- `POST /api/internal/policies/{id}/termination-proposal/reject` mit `reason`

## Grenzen

- Ein abgelehnter Vorschlag wird für dasselbe Mahnverfahren nicht wiederholt. Eine direkte Kündigung bleibt möglich.
- Eine Kündigung nach Schaden schlägt der Tageslauf nicht vor. Nach einer Ablehnung ist sie nicht möglich.
- Der Zugang ist angenommen, es gibt keinen Nachweis. Für die Zahlungsfrist zählt die simulierte Zustellung. Es gibt keine Freigabe durch eine zweite Person. Der [Versand](dokumentenversand.md) ist simuliert.
- § 38 VVG gilt nur für Folgebeiträge. Wird der erste Beitrag nicht gezahlt, sieht § 37 VVG einen Rücktritt vor. Die App behandelt beide Fälle gleich.
- Nach Ablauf der letzten Mahnfrist kann der Versicherungsschutz entfallen (§ 38 Abs. 2 VVG). Die Mahnung sagt das, die [Deckungsprüfung](schadenmeldung.md) berücksichtigt es noch nicht.
- Feiertage einzelner Länder fehlen.
- Gründe, Fristen und Texte sind Demoannahmen und vor einem echten Betrieb rechtlich zu prüfen.
