# Schadenzahlung

Teil 3 der Schadenbearbeitung, baut auf der [Schadenentscheidung](schadenentscheidung.md) auf. Eine entschiedene Leistung wird vorgeschlagen, von einer zweiten Person freigegeben und gebucht. Es fließt kein echtes Geld.

## Abnahmekriterien

1. Gezahlt wird nur auf die geltende Entscheidung über einen Teilschaden oder einen gewährten [Abschlag](schadenentscheidung.md#abschlag-bei-langer-prüfung).
2. Jede Zahlung braucht unabhängig vom Betrag eine Freigabe. Ausgenommen sind nur Zusagen der [Regel für kleine Schäden](kleine-schaeden.md) (E37). Wer entschieden oder die Zahlung vorgeschlagen hat, kann sie nicht freigeben. Das sichert auch die Datenbank ab.
3. Zu jeder Entscheidung gibt es höchstens eine offene oder freigegebene Zahlung, auch bei gleichzeitigen Zugriffen.
4. Steigt der Betrag durch eine neue Entscheidung, wird nur der Unterschied gezahlt.
5. Sinkt er unter das Gezahlte, wird der Unterschied als Rückforderung ausgewiesen. Eingegangene Rückzahlungen lassen sich buchen.
6. Freigabe, Buchung, [Reserve](schadenreserven.md) und Schreiben entstehen gemeinsam oder gar nicht.
7. Ist alles gezahlt und nichts zurückzufordern, ist der Schaden abgeschlossen.
8. Kunden sehen, was gezahlt wurde, aber weder Vorschläge noch beteiligte Personen.
9. Nach einer entschiedenen Leistung kann der Versicherer den Vertrag befristet kündigen.

## Regeln

| Regel | Festlegung |
| --- | --- |
| Betrag | Entschiedener Betrag abzüglich bisheriger Zahlungen, zuzüglich Rückzahlungen. Er wird berechnet und nicht eingegeben. |
| Empfänger | Der Kunde oder die geschädigte Person. Bei der geschädigten Person ist der Name Pflicht. |
| Deckung | Vor Vorschlag und Freigabe wird sie erneut geprüft. Eine Abweichung verlangt zuerst eine neue Zuordnung. |
| Neue Entscheidung | Ein offener Vorschlag zur früheren Entscheidung ist überholt und nicht mehr freigebbar. |
| Ablehnung | Mit Begründung, auch durch die vorschlagende Person. Danach ist ein neuer Vorschlag möglich. |
| Rückforderung | Erst wenn der Teilschaden neu entschieden ist. Eine Rückzahlung darf sie nicht übersteigen. Nach 30 Tagen lässt sie sich [gerichtlich geltend machen](eigene-klagen.md). |
| Kündigung nach Schaden | `insurer_after_claim`: bis 30 Tage nach der Entscheidung über eine Leistung an den heutigen Versicherungsnehmer, mit 30 Tagen Frist. Für Kunden gelten [eigene Regeln](../kunden/kundenkuendigung.md). |

Die Vorgänge `claim_payment_proposal`, `claim_payment_approval`, `claim_repayment` und `insurer_after_claim` stehen mit ihren Folgen im [Vorgangskatalog](../betrieb/vorgangskatalog.md).

## Umsetzung

- `backend/modules/claims/payments.py`: Protokoll, Zustand und Prüfregeln der Zahlungen.
- `backend/database/claim_payment_store.py`: Vorschlag, Freigabe, Ablehnung und Rückzahlung in je einer Transaktion.
- Migration v021: `claim_payments`, `claim_payment_decisions`, `claim_repayments`. Alle werden nur ergänzt.
- Oberfläche: Zahlungen im Schaden unter **Interne Steuerung → Schäden**, dort auch die Liste **Zahlungen zur Freigabe**.

## Schnittstellen

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| POST | `/api/internal/claims/{id}/payments` | `position`, `decision_id`, `recipient` (`customer`, `claimant`), bei `claimant` auch `recipient_name` |
| POST | `/api/internal/claims/{id}/payments/{zahlung}/approve` | leeres Objekt |
| POST | `/api/internal/claims/{id}/payments/{zahlung}/reject` | `reason` |
| POST | `/api/internal/claims/{id}/repayments` | `position`, `amount` |

`GET /api/internal/claims` liefert zusätzlich `pending_payments`, `GET .../claims/{id}` die Zahlungen je Teilschaden. `decision_id` ist die Entscheidung, die beim Vorschlag angezeigt wurde.

## Architekturentscheidung

Schadenzahlungen stehen getrennt vom Beitragskonto. Leistungen gehen oft an Dritte und dürfen Beitragsforderungen nicht ausgleichen. Eine Verrechnung wäre eine eigene fachliche Entscheidung.

Die Freigabe ist die Buchung. Mit einem echten Zahlungsweg kommen Auftrag, Ausführung und Rückmeldung der Bank als eigene Einträge hinzu, dafür bleibt die Freigabe unverändert.

## Grenzen

- Die Freigabe legt einen [Zahlungsauftrag](../zahlung/zahlungsverkehr.md) an und braucht die [Sanktionsprüfung](../zahlung/zahlungsverkehr.md#sanktionsprüfung). Die Bankverbindung des Empfängers fehlt, es fließt kein Geld.
- Die Trennung der Personen beruht auf Konten. Wer mehrere Konten nutzt, kann sie umgehen.
- Eine Rückzahlung bucht der [Kontoauszug](../zahlung/zahlungsverkehr.md#zuordnung-von-umsätzen) oder eine Person allein. Ein Verzicht auf eine Rückforderung entsteht nur nach einer [eigenen Klage](eigene-klagen.md). Bis dahin hält sie den Schaden offen.
- Selbstbeteiligung und Ratenzahlung fehlen. Nach jeder Zahlung prüft eine Regel den [Rückgriff bei Dritten](rueckgriff.md). [Renten](personenschaeden-renten.md#renten) laufen getrennt.
- Über 50.000 Euro je Schaden braucht die Freigabe vorher die [Zustimmung der Geschäftsleitung](personenschaeden-renten.md#großschäden).
- Fristen und Texte sind fiktiv und rechtlich nicht geprüft. Der [Versand](../betrieb/dokumentenversand.md) ist simuliert.
