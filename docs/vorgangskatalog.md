# Vorgangskatalog

Geschäftsvorfälle wie Kündigung oder Todesfall werden zentral definiert, zusammen mit ihren Folgen. Die Definition gilt je Sparte und Produktversion.

## Abnahmekriterien

1. Jeder Vorfall ist an einer Stelle definiert: Auslöser, Voraussetzungen, Wirksamkeitsdatum, Frist und Folgen in ihrer Reihenfolge.
2. Die Sparte definiert Vorfälle, das Produkt wählt aus und kann einzelne Definitionen ersetzen. Nicht ausgewählte Vorfälle sind nicht ausführbar.
3. Die Folgen im Katalog steuern die Ausführung. Ein umgesetzter Vorfall kann keine nur geplante Folge haben, und jede umgesetzte Folge besitzt genau eine Ausführung.
4. Alle Folgen eines Vorfalls entstehen gemeinsam oder gar nicht.
5. Der technische Produktkatalog zeigt Vorfälle und Folgen je Produktversion.

## Aufbau

| Ort | Inhalt |
| --- | --- |
| `backend/modules/products/business_events.py` | Bausteine, Liste aller Folgen und Voraussetzungen, Prüfregeln |
| `backend/modules/products/line_events.py` | Vorfälle je Sparte |
| `business_events` der Produktversion | Auswahl und Abweichungen des Produkts |
| `backend/database/consequences.py` | Ausführung der Folgen in der laufenden Transaktion |

## Vorfälle der Privathaftpflicht

| Vorfall | Auslöser | Folgen in Reihenfolge | Stand |
| --- | --- | --- | --- |
| `customer_cancellation` | Kunde | Vertragsende, Kündigungsbestätigung, Beitragsausgleich | umgesetzt |
| `payment_default` | Versicherer | Vertragsende, Kündigungsschreiben, Beitragsausgleich | umgesetzt |
| `insurer_ordinary` | Versicherer | Vertragsende, Kündigungsschreiben, Beitragsausgleich | umgesetzt |
| `insurer_after_claim` | Versicherer | Vertragsende, Kündigungsschreiben, Beitragsausgleich | umgesetzt |
| `policyholder_death` | Dritte | Vertragsende, Beitragsausgleich, Mahnungen anhalten, Mandat ruhen lassen, Portalzugang sperren, Schreiben an den Ansprechpartner | umgesetzt |
| `policyholder_death_continuation` | Dritte | Vertrag übertragen und neu berechnen, Versicherungsschein für die neue Person, danach wie beim Todesfall ab Beitragsausgleich | umgesetzt |
| `policyholder_death_retraction` | Versicherer | Vertragsstand wiederherstellen, Nachträge, Beitragsausgleich, Schreiben | umgesetzt |
| `birth_date_correction` | Versicherer | Neuberechnung ab Versicherungsbeginn, Nachtrag, Beitragsausgleich | umgesetzt |
| `payment_frequency_change` | Kunde | Zahlweise vereinbaren, Bestätigung | umgesetzt |
| `mandate_grant` | Kunde | Mandat speichern und bisheriges beenden, Bestätigung | umgesetzt |
| `mandate_revocation` | Kunde | Mandat beenden, Bestätigung | umgesetzt |
| `policyholder_change` | Kunde, Erfassung nur intern | Vertrag übertragen und neu berechnen, Schreiben an beide Kunden, Beitragsausgleich | umgesetzt |
| `tariff_change` | Kunde, Erfassung auch intern | Vertrag mit der neuen Produktversion führen und neu berechnen, Nachtrag, Beitragsausgleich | umgesetzt |
| `premium_adjustment` | Versicherer, durch den Tageslauf nach Freigabe | Beitrag anpassen, Mitteilung, Beitragsausgleich | umgesetzt |
| `special_cancellation` | Kunde, Erfassung auch intern | Vertragsende zum Anpassungstag, Kündigungsbestätigung, Beitragsausgleich | umgesetzt |
| `contract_renewal` | Versicherer, durch den Tageslauf | Vertrag verlängern und neu berechnen, Mitteilung, Rechnung | umgesetzt |
| `contract_expiry` | Versicherer, durch den Tageslauf | Mitteilung über das Vertragsende | umgesetzt |
| `claim_report` | Kunde, Erfassung auch intern | Schaden mit Teilschäden anlegen, Vertrag festhalten, Deckung je Teilschaden prüfen, Reserven bilden, Eingangsbestätigung | umgesetzt |
| `claim_item_report` | Kunde, Erfassung auch intern | Teilschaden anlegen, Deckung prüfen, Reserve bilden, Bestätigung | umgesetzt |
| `claim_reassignment` | Versicherer | Vertrag neu festhalten, Deckung aller Teilschäden prüfen, Reserven anpassen, Kunden bei einer Abweichung oder entfallenen Entscheidung informieren | umgesetzt |
| `claim_review` | Versicherer | Prüfung mit der zuständigen Person festhalten, fehlende Reserven bilden | umgesetzt |
| `claim_decision` | Versicherer | Je Teilschaden entscheiden, Reserven anpassen, Kunden informieren | umgesetzt |
| `claim_payment_proposal` | Versicherer | Zahlung zur Freigabe vorschlagen | umgesetzt |
| `claim_payment_approval` | Versicherer, zweite Person | Zahlung buchen, Reserve anpassen, Kunden informieren | umgesetzt |
| `claim_repayment` | Versicherer | Rückzahlung buchen, Reserve anpassen | umgesetzt |

`category` trennt Beendigungen (`termination`), Änderungen (`change`) und den Ablauf einer Laufzeit (`term`, siehe [Vertragsverlängerung](vertragsverlaengerung.md)). `claim` steht für [Schäden](schadenmeldung.md), die den Vertrag nicht ändern. Kündigungsabläufe sehen nur Beendigungen.

Eine Folge mit `after_end` gilt auch für Verträge, die für den Kunden schon beendet oder übertragen sind. Das betrifft beim [Todesfall](todesfall.md) Mahnungen, Mandat und Portalzugang.

Vorfälle, die einen Vertrag bewegen, stehen zusätzlich als [Änderungsschlüssel](aenderungsschluessel.md) in der Datenbank.

## Neuen Vorfall ergänzen

1. Fehlende Folge in `CONSEQUENCES` beschreiben und in `HANDLERS` umsetzen.
2. Vorfall im Spartenkatalog definieren und die Katalogversion erhöhen.
3. Vorfall im Produkt auswählen, abweichende Fristen oder Folgen als Ersatz angeben.
4. Bewegt der Vorfall den Vertrag, den Änderungsschlüssel ergänzen.
5. Tests, Datenbankspezifikation und diese Tabelle ergänzen.

## Architekturentscheidung

Regeln stehen im Produktmodul, die Ausführung in der Datenbankschicht. So bleibt der Katalog ohne Datenbank prüfbar. Der Katalog ist Code und keine Pflegeoberfläche, wie die übrigen Produktregeln. Ein Vorgang folgt dem Katalog der Produktversion, die der Vertrag an diesem Tag hat, siehe [Tarifwechsel](tarifwechsel.md). Die bestehenden Produktversionen `demo-1` und `demo-2` wurden um den Katalog ergänzt, ihre Tarife und Kundenfristen sind unverändert.

## Grenzen

- Widerruf, Rücknahme einer Kündigung, Vertrags- und Anschriftsänderung laufen noch nicht über den Katalog. Sie werden mit den Schritten umgestellt, die sie berühren.
- Fristen der Kundenkündigung stehen weiter in den [Produktfristen](widerruf-fristen.md), ihre Gründe im [Gründekatalog](beendigungsgruende.md).
