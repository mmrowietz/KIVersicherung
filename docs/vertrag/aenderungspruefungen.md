# Prüfungen von Vertragsänderungen

Jede geprüfte Vertragsänderung steht mit ihrem Ergebnis in `change_reviews`, auch eine abgelehnte. Der [Änderungsschlüssel](aenderungsschluessel.md) nennt die Art der Änderung. Die Änderung selbst steht weiter in `policy_changes`.

## Abnahmekriterien

1. Eine Tabelle ersetzt `policy_holder_requests`, `policy_tariff_requests`, `policy_renewals`, `policy_premium_adjustments` und `termination_requests`.
2. Jede Prüfung trägt genau einen Schlüssel aus `change_types`. Bei einer umgesetzten Änderung stimmt er mit dem Schlüssel in `policy_changes` überein.
3. Die Datenbank lehnt fehlende Pflichtangaben, unzulässige Ergebnisse und Angaben ab, die nicht zur Art der Änderung gehören.
4. Gespeicherte Prüfungen sind weder änderbar noch löschbar. Ersetzbar sind nur die Begründung und das erfassende Konto, und nur durch den Löschvermerk.
5. Die Migration übernimmt jede Zeile mit allen Angaben, Zeitgrenzen und ihrer Kennung. Sie läuft vollständig oder gar nicht.
6. Schnittstellen, Auskunft und Oberfläche liefern dieselben Angaben wie zuvor.

## Architekturentscheidung

Stand: 25. Dezember 2026.

Alle fünf Tabellen passen fachlich zusammen. Sie halten fest, wer wann welche Änderung mit welcher Regelversion geprüft hat und was das Ergebnis war. Neben den gemeinsamen Angaben hat jede Art einige eigene.

| Art | Schlüssel | Ergebnisse | Eigene Pflichtangaben | Weitere eigene Angaben |
| --- | --- | --- | --- | --- |
| Versicherungsnehmerwechsel | `policyholder_change`, `policyholder_death_continuation` | `accepted`, `rejected` | `previous_customer_id`, `details`, `reason`, `recorded_by` | |
| Tarifwechsel | `tariff_change` | `accepted`, `rejected` | `product_id`, `previous_version`, `tariff_version`, `previous_premium`, `currency`, `acceptance_ruleset`, `details`, `recorded_by`, bei Annahme `premium` | `reason` |
| Verlängerung | `contract_renewal` | `renewed`, `rejected` | `acceptance_ruleset`, `details`, bei Verlängerung `renewed_until` | |
| Beitragsanpassung | `premium_adjustment` | `adjusted`, `skipped` | `adjustment_id`, bei Anpassung `previous_premium`, `premium` | `currency`, `terminable_until` |
| Kündigung und Widerruf | `customer_cancellation`, `special_cancellation`, `payment_default`, `first_premium_rescission`, `insurer_ordinary`, `insurer_after_claim`, `customer_after_claim`, `application_withdrawal` | `accepted`, `rejected` | `request_id`, `application_id`, `reason`, außer beim Widerruf auch `deadline` | `policy_id`, `reason_code`, `reason_catalog_version`, `line_reason_catalog_version`, `recorded_by` |
| Rücknahme einer Kündigung (v030) | `cancellation_withdrawal` | `accepted`, `rejected` | `request_id`, `application_id`, `policy_id`, `reason` | `deadline` bei Kunden, `reason_code`, `reason_catalog_version`, `line_reason_catalog_version`, `recorded_by` |

Gemeinsam sind `change_code`, `outcome`, `decision_reason`, `ruleset`, `recorded_at`, `effective_at` und die vier Zeitgrenzen. Außer bei Kündigung und Widerruf sind auch `policy_id` und `customer_id` Pflicht, und `change_id` verweist genau dann auf die Änderung, wenn sie umgesetzt wurde.

- **Eigene Spalten statt JSON.** Fremdschlüssel, Eindeutigkeit und Abfragen über Beträge und Fristen bleiben möglich. Dafür sind je Zeile einige Spalten leer.
- **Regeln als Trigger je Art.** Eine neue Art braucht einen weiteren Trigger. Bei `CHECK` müsste SQLite die ganze Tabelle neu aufbauen.
- **Ergebnisse behalten ihre Werte.** `skipped` bedeutet etwas anderes als `rejected`. Umgesetzt ist eine Änderung mit `change_id`, eine Kündigung mit `accepted`.
- **Kündigungen gehören dazu**, obwohl sie `policy_changes` nicht nutzen und ein Widerruf ohne Vertrag möglich ist. Der Schlüssel ersetzt die frühere Spalte `kind`.
- **Freigaben bleiben getrennt.** `premium_adjustment_decisions` und `termination_proposal_decisions` halten fest, was Menschen zu einer Vorschau oder einem Vorschlag entschieden haben. Sie prüfen keine Änderung eines Vertrags.

## Umsetzung

- `backend/modules/policies/change_reviews.py` schreibt alle Prüfungen (`record`) und beschreibt je Art, welche Angaben Leser erhalten (`HOLDER`, `TARIFF`, `RENEWAL`, `ADJUSTMENT`, `TERMINATION`). Ohne diese Beschreibung liefert eine Abfrage alle Arten.
- Der [Personenbezugskatalog](../recht/auskunft-loeschung.md) ordnet jede Art getrennt ein. Die Auskunft nennt die Abschnitte wie zuvor, etwa `policy_renewals`. Den Schlüssel zeigt sie nicht, weil er den Tod des vorherigen Versicherungsnehmers verraten kann.
- `request_id` ist die Kennung einer Kündigungsprüfung. Antragsentscheidungen und `termination_proposal_decisions` verweisen darauf.

## Migration v027

1. `change_reviews` mit Regeln anlegen und die fünf Tabellen nacheinander in ihrer Reihenfolge übernehmen.
2. `termination_proposal_decisions` neu aufbauen, damit der Fremdschlüssel auf `change_reviews` zeigt.
3. Die fünf Tabellen entfernen.

Alles läuft in einer Transaktion. Bei einem Fehler bleibt der Bestand auf v026. Vorher entsteht wie immer eine Sicherung.

Zuordnung des Schlüssels:

- Umgesetzte Wechsel übernehmen ihn aus `policy_changes`.
- Eine abgelehnte Fortführung nach Todesfall ist an ihrer festen Begründung erkennbar. Ist diese bereits gelöscht, gilt sie als `policyholder_change`.
- Kündigungen erhalten ihn aus `kind` und `reason_code`. Eine unbekannte Kombination bricht die Migration ab.

`former_id` enthält die Nummer aus der früheren Tabelle. Schnittstellen und Auskunft geben sie weiter aus. Neue Nummern beginnen oberhalb aller früheren und sind je Art eindeutig.

## Neue Art ergänzen

1. Schlüssel anlegen, siehe [Änderungsschlüssel](aenderungsschluessel.md).
2. Migration mit einem Regeltrigger für die Art ergänzen und `change_reviews_known_type` um den Schlüssel erweitern.
3. Art in `change_reviews.py` beschreiben und im Personenbezugskatalog einordnen.

## Grenzen

- Umzug, Familienstand und berichtigtes Geburtsdatum haben keine Prüfzeile. Ihre Preisentscheidung steht in `policy_change_evaluations`.
- Bei Kündigungen fehlt `customer_id`. Die Auskunft ordnet sie dem Versicherungsnehmer zum Zeitpunkt der Erfassung zu.
- Zielsystem ist wie beim übrigen Bestand PostgreSQL, siehe [Skalierbarkeit](../plaene/skalierbarkeit-bewertung.md). Regeln je Art lassen sich dort als `CHECK` abbilden.
