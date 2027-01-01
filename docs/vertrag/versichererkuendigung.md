# Kündigung und Rücktritt durch den Versicherer

Folgen falscher Angaben und einer Gefahrerhöhung beschreibt [Falsche Angaben, Gefahrerhöhung und Wegfall des Risikos](anzeigepflicht.md).

## Abnahmekriterien

1. Gründe und Fristen sind von der Kundenkündigung getrennt. Kundenkonten können diesen Weg nicht aufrufen.
2. Eine Kündigung wegen Zahlungsverzugs setzt eine abgeschlossene [Mahnung](../zahlung/mahnung.md) mit offener Rechnung voraus. Die Prüfung erfolgt bei der Entscheidung erneut.
3. Der Tageslauf schlägt nur vor. Es kündigt immer ein Mensch, sein Konto wird gespeichert.
4. Je Mahnverfahren entsteht höchstens ein Vorschlag, ebenso je Vertragsende, wenn eine Regel gegen die [Verlängerung](vertragsverlaengerung.md) spricht. Zahlung, Mahnsperre, offener [Einspruch](../schaden/einsprueche.md), laufendes [Verfahren](../schaden/verfahren.md) dazu oder eine andere Kündigung blenden ihn aus.
5. Vertragsende, Schreiben, Gutschrift und Entscheidung entstehen gemeinsam oder gar nicht.
6. Kunden können eine Kündigung des Versicherers weder ersetzen noch zurücknehmen.
7. Keine Kündigung wirkt, bevor das Schreiben nach der angenommenen Zeit von vier Tagen zugegangen und die gesetzliche Frist abgelaufen ist.
8. Zahlt der Kunde nach einer Kündigung wegen Zahlungsverzugs rechtzeitig den genannten Betrag, besteht der Vertrag im selben Vorgang wie die Buchung fort. Niemand muss eingreifen.
9. Ist der erste Beitrag offen, ist nur der Rücktritt möglich, bei jedem späteren nur die Kündigung.
10. Der Rücktritt wirkt ab Vertragsbeginn. Danach ist kein Beitrag geschuldet, gezahlte Teilbeträge sind Guthaben.
11. Solange zu einem versicherten Schaden eine Leistung vorgesehen oder noch zu entscheiden ist, ist kein Rücktritt möglich.
12. Vor jeder Entscheidung steht die aktuelle Aufbereitung, die Begründung kommt aus dem Katalog, siehe [Fallaufbereitung und Begründungskatalog](../schaden/fallaufbereitung-begruendungen.md).
13. Zu jeder Beendigung nennt der Katalog die Vorschriften. Eine Übersicht zeigt, welche noch keinen freigegebenen Befund hat.

## Gründe

| Grund | Voraussetzung | Zulässiges Datum |
| --- | --- | --- |
| `payment_default` Zahlungsverzug | Folgebeitrag: [Zugang der letzten Mahnung nachgewiesen](../zahlung/mahnung.md), ihre Frist und zwei Wochen seit dem Zugang abgelaufen, Rechnung offen, keine Mahnsperre, kein offener Einspruch und kein laufendes Verfahren zu den Beträgen. Nach deren Ende beginnen die zwei Wochen neu | ab dem angenommenen Zugang, also vier Tage nach heute |
| `first_premium_rescission` Rücktritt | wie beim Zahlungsverzug, aber für den ersten Beitrag, und kein versicherter Schaden mit Leistung oder offener Entscheidung | nur der Vertragsbeginn |
| `insurer_ordinary` ordentliche Kündigung | keine | Ende eines Versicherungsjahres, drei Monate und mindestens 90 Tage ab Zugang. Bei befristeten Verträgen auch das vereinbarte Ende, das verhindert die [Verlängerung](vertragsverlaengerung.md). |
| `insurer_after_claim` Kündigung nach Schaden | [Leistung](../schaden/schadenentscheidung.md) an den heutigen Versicherungsnehmer, noch gültig. Die Kündigung geht innerhalb eines Monats, höchstens 30 Tagen, nach der Entscheidung zu | ein Monat und mindestens 30 Tage ab Zugang |

Gründe, Fristen und Folgen stehen im [Vorgangskatalog](../betrieb/vorgangskatalog.md) der Produktversion.

## Ablauf

- Der Lauf `termination-proposals` folgt im [Tageslauf](../betrieb/tageslauf.md) auf die Mahnung und speichert Vorschläge in `termination_proposals`.
- Die Policenverwaltung zeigt offene Vorschläge oberhalb der Policen. Kündigen oder Ablehnen mit einer Begründung aus dem Katalog steht in `termination_proposal_decisions`.
- Jede Prüfung steht mit Ergebnis und Konto in [`change_reviews`](aenderungspruefungen.md), auch eine abgelehnte.
- Offene Beträge bleiben nach der Kündigung geschuldet. Die Gutschrift für die Zeit nach dem Vertragsende verringert sie.
- Interne Konten können die Kündigung zurücknehmen.

## Rücktritt beim ersten Beitrag

Vorgang `first_premium_rescission`, Vorlage sind §§ 37 und 39 VVG:

- Erster Beitrag ist die erste Rechnung, bei Raten die erste Rate. Alle späteren sind Folgebeiträge.
- Das Gesetz erlaubt den Rücktritt, solange der Beitrag nicht gezahlt ist. Die App verlangt vorher zusätzlich ein abgeschlossenes Mahnverfahren. Das schützt den Kunden mehr als vorgeschrieben.
- Der Rücktritt ist ausgeschlossen, wenn der Kunde die Nichtzahlung nicht zu vertreten hat. Das kann keine Regel feststellen. Deshalb entscheidet eine Person, und das Schreiben fragt danach (Art. 22 DSGVO, § 37 Abs. 1 VVG).
- Der Vertrag entfällt ab Beginn, die Beiträge werden vollständig gutgeschrieben. Eine angemessene Geschäftsgebühr wäre nach § 39 Abs. 1 VVG zulässig, die App erhebt keine.
- Regel `rescission-cure-demo-v1`: Der Rücktritt wird mit dem Zugang des Schreibens wirksam. War der Beitrag bis dahin gezahlt, besteht der Vertrag fort, auch wenn die Zahlung später gebucht wird. Eine spätere Zahlung ist Guthaben.
- Offene Vorschläge aus der Zeit vor dieser Regel zeigt die App als Rücktritt an.

## Zahlung nach der Kündigung

Regel `cancellation-cure-demo-v1`, Vorgang `payment_default_cure`, Vorlage ist § 38 Abs. 3 VVG:

- Das Kündigungsschreiben nennt den offenen Beitrag und die Frist von einem Monat nach Zugang. `cancellation_cures` hält Betrag und Schreiben fest.
- Letzter Zahlungstag ist einen Monat nach der Zustellung. Fällt er auf ein Wochenende oder einen bundesweiten Feiertag, zählt der nächste Werktag. Ohne Zustellung beginnt die Frist nicht.
- Es zählt das Buchungsdatum der Zahlung, nicht der Tag der Erfassung. Teilzahlungen zählen zusammen. Rückbuchungen und Auszahlungen seit der Kündigung mindern die Summe.
- Mit dem vollen Betrag entfällt die Kündigung. Der Kunde erhält ein Schreiben, der Beitrag wird wieder voll berechnet. Hatte er vorher selbst gekündigt, gilt seine Kündigung wieder.
- Steht etwas entgegen, etwa ein neuer Vertrag oder eine Todesfallmeldung, bleibt die Zahlung gebucht. Grund und Zeitpunkt stehen in `cancellation_cure_results`, das Vertragskonto zeigt „Klärung nötig“.
- Wird die Zahlung später zurückgebucht, besteht der Vertrag weiter und ein neues Mahnverfahren beginnt.

## Prüfung gegen die Rechtsdatenbank

`legal_basis` im Vorgangskatalog nennt je Beendigung die Vorschriften. Unter [Prüfaufträge](../recht/rechtsdatenbank.md#prüfaufträge) zeigt „Beendigungen“ den Stand und legt fehlende oder veraltete Aufträge gemeinsam an. Befunde geben Menschen mit der Rolle `legal` frei.

## Schnittstellen

- `GET /api/internal/termination-proposals`
- `GET /api/internal/policies/{id}/insurer-cancellation` liefert je Grund frühestes Datum und Hinderungsgrund, dazu die Aufbereitung (`preparation`).
- `POST /api/internal/policies/{id}/insurer-cancellation` mit `reason` (Vorgang), `effective_at`, `justification` und `preparation`
- `POST /api/internal/policies/{id}/termination-proposal/reject` mit `reason` und `preparation`

Aufbau der Begründung: [Fallaufbereitung und Begründungskatalog](../schaden/fallaufbereitung-begruendungen.md).

## Grenzen

- Ein abgelehnter Vorschlag wird für dasselbe Mahnverfahren oder Vertragsende nicht wiederholt. Eine direkte Kündigung bleibt möglich.
- Eine Kündigung nach Schaden schlägt der Tageslauf nicht vor. Nach einer Ablehnung ist sie nicht möglich.
- Nachgewiesen wird nur der Zugang der letzten Mahnung. Der Zugang des Kündigungsschreibens ist angenommen, für die Zahlungsfrist danach zählt die simulierte Zustellung. Es gibt keine Freigabe durch eine zweite Person. Der [Versand](../betrieb/dokumentenversand.md) ist simuliert.
- Der Rücktritt unterstellt, dass ohne Schaden nichts rückabzuwickeln ist. Ob er trotz einer schon erbrachten Leistung möglich wäre, ist nicht geprüft.
- Nach Ablauf der letzten Mahnfrist kann der Versicherungsschutz entfallen (§§ 37 und 38, je Abs. 2 VVG). Die [Deckungsprüfung](../schaden/schadenmeldung.md) legt solche Schäden einer Person vor und lehnt nie selbst ab.
- Feiertage einzelner Länder fehlen.
- Gründe, Fristen und Texte sind Demoannahmen und vor einem echten Betrieb rechtlich zu prüfen.
