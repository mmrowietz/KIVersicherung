# Kündigung durch den Versicherer

## Abnahmekriterien

1. Gründe und Fristen sind von der Kundenkündigung getrennt. Kundenkonten können diesen Weg nicht aufrufen.
2. Eine Kündigung wegen Zahlungsverzugs setzt eine abgeschlossene [Mahnung](mahnung.md) mit offener Rechnung voraus. Die Prüfung erfolgt bei der Entscheidung erneut.
3. Der Tageslauf schlägt nur vor. Es kündigt immer ein Mensch, sein Konto wird gespeichert.
4. Je Mahnverfahren entsteht höchstens ein Vorschlag. Zahlung, Mahnsperre oder eine andere Kündigung blenden ihn aus.
5. Vertragsende, Schreiben, Gutschrift und Entscheidung entstehen gemeinsam oder gar nicht.
6. Kunden können eine Kündigung des Versicherers weder ersetzen noch zurücknehmen.

## Gründe

| Grund | Voraussetzung | Zulässiges Datum |
| --- | --- | --- |
| `payment_default` Zahlungsverzug | letzte Mahnfrist abgelaufen, Rechnung offen, keine Mahnsperre | ab heute |
| `insurer_ordinary` ordentliche Kündigung | keine | Ende eines Versicherungsjahres, 90 Tage Vorfrist. Bei befristeten Verträgen auch das vereinbarte Ende, das verhindert die [Verlängerung](vertragsverlaengerung.md). |
| `insurer_after_claim` Kündigung nach Schaden | [Leistung](schadenentscheidung.md) an den heutigen Versicherungsnehmer, vor höchstens 30 Tagen entschieden und noch gültig | 30 Tage Frist |

Gründe, Fristen und Folgen stehen im [Vorgangskatalog](vorgangskatalog.md) der Produktversion.

## Ablauf

- Der Lauf `termination-proposals` folgt im [Tageslauf](tageslauf.md) auf die Mahnung und speichert Vorschläge in `termination_proposals`.
- Die Policenverwaltung zeigt offene Vorschläge oberhalb der Policen. Kündigen oder Ablehnen mit Begründung steht in `termination_proposal_decisions`.
- Jede Prüfung steht mit Ergebnis und Konto in [`change_reviews`](aenderungspruefungen.md), auch eine abgelehnte.
- Offene Beträge bleiben nach der Kündigung geschuldet. Die Gutschrift für die Zeit nach dem Vertragsende verringert sie.
- Interne Konten können die Kündigung zurücknehmen, etwa nach einer Zahlung.

## Schnittstellen

- `GET /api/internal/termination-proposals`
- `GET /api/internal/policies/{id}/insurer-cancellation` liefert je Grund frühestes Datum und Hinderungsgrund.
- `POST /api/internal/policies/{id}/insurer-cancellation` mit `reason`, `effective_at`
- `POST /api/internal/policies/{id}/termination-proposal/reject` mit `reason`

## Grenzen

- Ein abgelehnter Vorschlag wird für dasselbe Mahnverfahren nicht wiederholt. Eine direkte Kündigung bleibt möglich.
- Eine Kündigung nach Schaden schlägt der Tageslauf nicht vor. Nach einer Ablehnung ist sie nicht möglich.
- Es gibt keinen Zugangsnachweis und keine Freigabe durch eine zweite Person. Der [Versand](dokumentenversand.md) ist simuliert.
- Gründe, Fristen und Texte sind Demoannahmen und vor einem echten Betrieb rechtlich zu prüfen.
