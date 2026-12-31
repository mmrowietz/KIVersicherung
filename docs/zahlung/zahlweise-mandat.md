# Zahlweise und Lastschriftmandat

## Abnahmekriterien

1. Jährliche, vierteljährliche oder monatliche Zahlung mit versionierter Zuschlagsregel je Produktversion. Die Summe der Raten entspricht auf den Cent dem Zeitraumsbeitrag.
2. Eine geänderte Zahlweise gilt ab dem nächsten noch nicht berechneten Versicherungsjahr. Bestehende Rechnungen bleiben unverändert.
3. Überfällig und mahnbar ist nur eine fällige Rate, nicht die ganze Rechnung.
4. Mandate werden historisiert erteilt, ersetzt und widerrufen. Je Vertrag ist höchstens eines wirksam.
5. Die IBAN wird geprüft. Außerhalb ihrer Spalte erscheint sie nur maskiert, auch in Dokumenten, Fehlermeldungen und im Datenbank-Explorer.
6. Es findet kein Lastschrifteinzug statt. Tests nutzen nur Beispiel-IBANs.

## Zahlweise

Die Produktversion bietet Zahlweisen in `payment_plan_rules` an (`backend/modules/products/payment_plan.py`), in der Demo ohne Zuschlag (Entscheidung E4). `payment_frequencies` speichert je Vereinbarung Zahlweise, Zuschlag, Regelversion und Wirksamkeit.

- Je Versicherungsjahr entsteht weiter genau eine Beitragsrechnung. Ein Zuschlag ist Teil ihres Betrags einschließlich [Versicherungsteuer](../recht/versicherungsteuer.md) und wird beim späteren Beitragsausgleich berücksichtigt.
- `invoice_installments` teilt sie in Raten. Jede Rate ist zu Beginn ihres Abschnitts fällig, frühestens zur ersten Fälligkeit der Rechnung. Restcents verteilen sich auf die ersten Raten.
- Bei verkürztem Zeitraum gibt es nur Raten, die vor seinem Ende beginnen.
- Nachbelastungen sind in einer Summe fällig. Gutschriften mindern zuerst die letzten Raten ihres Zeitraums.
- Jede überfällige Rate durchläuft ihr eigenes [Mahnverfahren](mahnung.md).

## Mandat

`sepa_mandates` und `sepa_mandate_endings` enthalten Beginn und Ende als getrennte Zeilen. Ein Mandat gehört zum Vertrag und nennt den Kunden bei Erteilung. Ein neues Mandat ersetzt das bisherige im selben Vorgang und erhält eine eigene Referenz. Geprüft werden Land, Länge und Prüfziffer der IBAN, nicht das Bestehen des Kontos.

## Schnittstellen

Alle Routen gibt es unter `/api/internal` und für eigene Verträge unter `/api/customer`.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| POST | `policies/{id}/payment-frequency` | `frequency`, optional `reason` |
| POST | `policies/{id}/mandate` | `account_holder`, `iban` |
| POST | `policies/{id}/mandate/revoke` | optional `reason` |
| GET | `policies/{id}/account` | enthält `payment_terms`, `mandate` und je Rechnung `installments` |

Anträge nehmen optional `payment_frequency` an, ohne Angabe gilt `yearly`. Die Folgen der drei Vorgänge stehen im [Vorgangskatalog](../betrieb/vorgangskatalog.md).

## Architekturentscheidung

Die Rechnung bleibt die Forderung, Raten bestimmen nur die Fälligkeit. So gelten Folgerechnung, Beitragsausgleich und die Regel „eine Rechnung je Versicherungsjahr" unverändert. Verträge ohne unterjährige Zahlung haben keine Raten und verhalten sich wie bisher.

## Übergangslösung

Die IBAN liegt im Klartext in der lokalen Datenbank und ihren Sicherungen. Zielbild ist die Verschlüsselung der Spalte mit einem Schlüssel außerhalb der Datenbank. Auslöser ist der Betrieb mit echten Kontodaten, vorher darf er nicht beginnen. Betroffen ist nur `backend/modules/billing/mandates.py`. Bestehende Zeilen und Sicherungen sind dabei umzustellen. Der Test `test_full_iban_appears_only_in_its_own_column` muss weiter gelten.

## Grenzen

- Kein Einzug, keine Vorabankündigung und kein Dateiformat für Banken.
- Während einer [Todesfallmeldung](../kunden/todesfall.md) ruht das Mandat des Kunden.
- Ein Mandat endet nicht automatisch mit dem Vertrag, wohl aber mit einem [Versicherungsnehmerwechsel](../kunden/versicherungsnehmerwechsel.md).
- Rechtliche Anforderungen an Form und Nachweis des Mandats sind nicht geprüft.
