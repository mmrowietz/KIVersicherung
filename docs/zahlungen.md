# Zahlungen und offene Posten

## Abnahmekriterien

1. Zahlungseingänge werden manuell erfasst und lassen sich einer Rechnung zuordnen. Es gibt keine Bankanbindung.
2. Der offene Betrag je Vertrag ist jederzeit aus Rechnungen und Buchungen ableitbar. Die Summe der offenen Posten entspricht immer dem Saldo.
3. Teil-, Über- und Fehlzahlungen, Rücklastschriften und die Auszahlung eines Guthabens sind möglich.
4. Buchungen werden nie geändert. Korrekturen sind Gegenbuchungen mit Begründung, je Buchung höchstens eine.
5. Es wird nie mehr Guthaben ausgezahlt als vorhanden, auch nicht bei gleichzeitigen Anfragen.
6. Kunden sehen nur die Zahlungsstände eigener Verträge, ohne Begründung, Verwendungszweck und erfassendes Konto. Buchen können nur interne Konten.

## Buchungsarten

| Art | Vorzeichen | Bedeutung |
| --- | --- | --- |
| `receipt` | + | Zahlungseingang, optional mit Rechnung und Verwendungszweck |
| `payout` | − | Auszahlung eines Guthabens |
| `chargeback` | − | Rücklastschrift zu einem Zahlungseingang |
| `correction` | Gegenteil der Buchung | Berichtigung einer Fehlbuchung |

Eine Gegenbuchung hebt die ursprüngliche Buchung vollständig auf. Bei falschem Betrag oder Vertrag wird die Zahlung danach neu erfasst.

## Verrechnung

Regel `allocation-demo-v3` in `backend/modules/billing/payments.py`:

- Rechnungen und Buchungen werden in der Reihenfolge ihrer Erfassung verrechnet.
- Eine Zahlung gleicht zuerst die angegebene Rechnung aus, eine Gutschrift zuerst ihren Zeitraum. Der Rest geht an die älteste fällige Forderung.
- Bei unterjähriger [Zahlweise](zahlweise-mandat.md) nimmt jede Rate einzeln teil. Eine Gutschrift mindert zuerst die letzten Raten ihres Zeitraums, ein Verzicht dagegen die ältesten. Sonst bliebe eine erlassene Rate offen und würde weiter gemahnt.
- Nach einem [Versicherungsnehmerwechsel](versicherungsnehmerwechsel.md) hat jeder Kunde ein eigenes Konto. Verrechnet wird nur innerhalb eines Kontos.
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

Eine Zahlung nach einer Kündigung wegen Zahlungsverzugs kann diese [unwirksam machen](versichererkuendigung.md#zahlung-nach-der-kündigung).

Gespeichert werden nur Rechnungen und Buchungen. Die Verrechnung wird bei jeder Abfrage berechnet. So können offene Beträge nach Beitragsänderungen und Rücklastschriften nicht vom Journal abweichen. Der Aufwand wächst mit den Einträgen eines einzelnen Vertrags. Eine gespeicherte Leseprojektion ist erst nötig, wenn Auswertungen über viele Verträge messbar zu langsam werden.

Prüfung und Buchung laufen unter derselben Schreibsperre. Ein Datenbank-Trigger verhindert Änderungen an gebuchten Werten. Verwendungszweck und Begründung bleiben änderbar, damit das Löschkonzept umsetzbar ist.

## Übergangslösung

Die manuelle Erfassung ersetzt vorerst eine Bankschnittstelle. Zielbild ist der Import von Kontoumsätzen. Auslöser ist der Betrieb mit echten Zahlungen. Schnittstelle bleibt `record_payment()`, ergänzt um eine eindeutige Umsatzkennung gegen Doppelimporte. Bestehende Buchungen bleiben gültig. Die Tests in `tests/test_zahlungen.py` müssen weiter gelten.

## Grenzen

- Zahlungen ohne erkennbaren Vertrag lassen sich nicht erfassen.
- Zwei gleiche Eingänge sind zulässig und werden nicht als doppelt erkannt. Die Oberfläche sperrt nur den Doppelklick.
- Es gibt keine Verrechnung zwischen Verträgen und keine Freigabe durch eine zweite Person.
- Nur ein Guthaben zu einem widerrufenen Vertrag zahlt der Tageslauf selbst aus, siehe [Erstattung](widerruf-fristen.md#erstattung-withdrawal-refund-demo-v1). Jedes andere zahlen Mitarbeitende aus.
- Überfällige Beträge führen zur [Mahnung](mahnung.md).
- Die Verrechnungsreihenfolge ist eine Demoannahme und vor einem echten Betrieb rechtlich zu prüfen.
