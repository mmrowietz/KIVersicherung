# Zahlungen und offene Posten

## Abnahmekriterien

1. Zahlungseingänge kommen aus [Kontoauszügen](zahlungsverkehr.md) oder werden von Hand erfasst und lassen sich einer Rechnung zuordnen. Es gibt keine Bankanbindung.
2. Der offene Betrag je Vertrag ist jederzeit aus Rechnungen und Buchungen ableitbar. Die Summe der offenen Posten entspricht immer dem Saldo.
3. Teil-, Über- und Fehlzahlungen, Rücklastschriften und die Auszahlung eines Guthabens sind möglich.
4. Buchungen werden nie geändert. Korrekturen sind Gegenbuchungen mit Begründung, je Buchung höchstens eine.
5. Es wird nie mehr Guthaben ausgezahlt als vorhanden, auch nicht bei gleichzeitigen Anfragen.
6. Ohne Bestimmung des Kunden folgt die Verrechnung der gesetzlichen Reihenfolge (§ 366 Abs. 2 BGB).
7. Kunden sehen nur die Zahlungsstände eigener Verträge, ohne Begründung, Verwendungszweck und erfassendes Konto. Buchen können nur interne Konten.

## Buchungsarten

| Art | Vorzeichen | Bedeutung |
| --- | --- | --- |
| `receipt` | + | Zahlungseingang, optional mit Rechnung und Verwendungszweck |
| `payout` | − | Auszahlung eines Guthabens |
| `chargeback` | − | Rücklastschrift zu einem Zahlungseingang |
| `correction` | Gegenteil der Buchung | Berichtigung einer Fehlbuchung |

Eine Gegenbuchung hebt die ursprüngliche Buchung vollständig auf. Bei falschem Betrag oder Vertrag wird die Zahlung danach neu erfasst.

## Verrechnung

Regel `allocation-demo-v4` in `backend/modules/billing/payments.py`, Merkmale der Last in `burdens.py`:

- Rechnungen und Buchungen werden in der Reihenfolge ihrer Erfassung verrechnet.
- Eine Zahlung gleicht zuerst die angegebene Rechnung aus, eine Gutschrift zuerst ihren Zeitraum. Für den Rest gilt § 366 Abs. 2 BGB:
  1. Forderungen, die am Tag der Zahlung fällig sind, vor anderen.
  2. Unter fälligen die lästigere. Lästiger ist der Erstbeitrag ab dem Tag nach der Fälligkeit, jede Forderung mit letzter Mahnung und jede eingeklagte Forderung.
  3. Bei gleicher Last die ältere.
  4. Bei gleichem Alter im Verhältnis der Beträge. Ein Cent, der nicht aufgeht, fällt auf die erste Forderung.
- Die Sicherheit unterscheidet keine Forderung, weil es keine Sicherheiten gibt. Zinsen und Kosten einer [Klage](../schaden/eigene-klagen.md) werden nicht auf dem Beitragskonto gebucht, § 367 BGB greift dort deshalb nicht.
- Bei unterjähriger [Zahlweise](zahlweise-mandat.md) nimmt jede Rate einzeln teil. Eine Gutschrift mindert zuerst die letzten Raten ihres Zeitraums, ein Verzicht dagegen die ältesten. Sonst bliebe eine erlassene Rate offen und würde weiter gemahnt.
- Nach einem [Versicherungsnehmerwechsel](../kunden/versicherungsnehmerwechsel.md) hat jeder Kunde ein eigenes Konto. Verrechnet wird nur innerhalb eines Kontos.
- Was übrig bleibt, ist Guthaben. Es wird mit späteren Rechnungen verrechnet oder ausgezahlt.
- Zurückgebuchte Buchungen zählen nicht. Wird eine Zahlung nach der Auszahlung ihres Überschusses zurückgebucht, ist die Auszahlung zurückzufordern.
- Überfällig ist eine Forderung ab dem Tag nach der Fälligkeit.

## Schnittstellen

- `GET /api/{internal|customer}/policies/{id}/account` liefert Saldo, offene Posten, Buchungen und Verrechnung.
- `POST /api/internal/policies/{id}/payments` mit `amount`, `effective_at`, optional `invoice_id` und `reference`
- `POST /api/internal/policies/{id}/payouts` mit `amount`, `effective_at`, `reason`
- `POST /api/internal/policies/{id}/payments/{buchung}/reverse` mit `kind` (`chargeback` oder `correction`), `effective_at`, `reason`

Beträge sind Texte mit Punkt und höchstens zwei Nachkommastellen. Die Oberfläche nimmt auch deutsche Schreibweise an.

## Architekturentscheidung

Eine Zahlung nach einer Kündigung wegen Zahlungsverzugs kann diese [unwirksam machen](../vertrag/versichererkuendigung.md#zahlung-nach-der-kündigung).

Gespeichert werden nur Rechnungen und Buchungen. Die Verrechnung wird bei jeder Abfrage berechnet. So können offene Beträge nach Beitragsänderungen und Rücklastschriften nicht vom Journal abweichen. Der Aufwand wächst mit den Einträgen eines einzelnen Vertrags. Eine gespeicherte Leseprojektion ist erst nötig, wenn Auswertungen über viele Verträge messbar zu langsam werden.

Prüfung und Buchung laufen unter derselben Schreibsperre. Ein Datenbank-Trigger verhindert Änderungen an gebuchten Werten. Verwendungszweck und Begründung bleiben änderbar, damit das Löschkonzept umsetzbar ist.

## Übergangslösung

Seit Schritt 51 liest die App [Kontoauszüge](zahlungsverkehr.md) aus Dateien ein. Die Anbindung einer Bank ist dort unter Übergangslösungen beschrieben. Die Erfassung von Hand bleibt möglich.

## Grenzen

- Eine Zahlung ohne erkennbaren Vertrag steht als unklarer Umsatz im [Zahlungsverkehr](zahlungsverkehr.md#unklare-umsätze). Von Hand lässt sie sich nicht erfassen.
- Zwei gleiche Eingänge von Hand sind zulässig und werden nicht als doppelt erkannt. Die Oberfläche sperrt nur den Doppelklick.
- Es gibt keine Verrechnung zwischen Verträgen und keine Freigabe durch eine zweite Person.
- Jedes [Guthaben](zahlungsverkehr.md#guthaben) zahlt der Tageslauf aus. Mitarbeitende können es früher tun. Beides braucht die [Sanktionsprüfung](zahlungsverkehr.md#sanktionsprüfung).
- Überfällige Beträge führen zur [Mahnung](mahnung.md).
- Die Verrechnungsreihenfolge ist eine Demoannahme und vor einem echten Betrieb rechtlich zu prüfen.
