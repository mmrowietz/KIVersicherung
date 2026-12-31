# Versicherungsteuer

Schritt 14 im [Umsetzungsplan](../plaene/umsetzungsplan.md), Teil 1. Neue Rechnungen weisen die im Beitrag enthaltene Versicherungsteuer aus.

## Abnahmekriterien

1. Jede neue Rechnung, Nachbelastung und Gutschrift nennt Betrag ohne Steuer, Steuersatz und Steuer. Netto und Steuer ergeben auf den Cent den Rechnungsbetrag.
2. Beiträge sind Bruttobeträge (Entscheidung E9). Kein Beitrag und keine Rechnungssumme ändert sich.
3. Der Steuersatz ist eine versionierte Regel der Sparte mit Gültigkeitsbeginn. Satz und Regelversion stehen an der Rechnung.
4. Eine Korrektur verwendet den Satz der Rechnung, die sie korrigiert. Nach beliebig vielen Korrekturen entspricht die Summe der Steuern der Steuer auf den geschuldeten Beitrag.
5. Frühere Rechnungen und Dokumente bleiben unverändert.
6. Ohne gültigen Steuersatz entsteht keine Rechnung.

## Regeln

| Regel | Festlegung |
| --- | --- |
| Satz | 19 % für die Sparte Privathaftpflicht (`backend/modules/products/line_taxes.py`) |
| Berechnung | Steuer = Bruttobetrag × Satz ÷ (100 + Satz), kaufmännisch auf Cent gerundet. Netto ist der Rest. |
| Maßgeblicher Tag | Erste Fälligkeit der Beitragsrechnung |
| Zuschlag für Zahlweise | Teil des Beitrags und damit besteuert |
| Korrektur | Steuer auf den geschuldeten abzüglich Steuer auf den bisher berechneten Beitrag, mit dem Satz der Beitragsrechnung |
| Korrektur einer Rechnung ohne Ausweis | Satz zur Fälligkeit dieser Rechnung |

## Rechtsgrundlage

Gelesen am 24. Dezember 2026 im [Versicherungsteuergesetz](https://www.gesetze-im-internet.de/versstg/):

- § 6: 19 % des Versicherungsentgelts ohne Steuer. Die abweichenden Sätze in Absatz 2 betreffen andere Sparten.
- § 5 Absatz 3: Steuerbetrag, Steuersatz und Versicherungsteuernummer sind auf der Rechnung anzugeben.
- § 3: Nebenkosten gehören zum Entgelt, Mahnkosten nicht. Ratenzuschläge sind nicht ausdrücklich genannt.
- § 5 Absatz 2: Die Steuer entsteht in der Regel mit der Zahlung.

In den gelesenen Paragrafen (3, 5 bis 9 und 12) steht keine Regel zu Rundung oder Satzänderungen. Rundung, maßgeblicher Tag und die Behandlung des Zuschlags sind daher Demoannahmen und vor einem echten Betrieb steuerlich zu prüfen. Die Ausnahmen in § 4 wurden nicht geprüft.

## Umsetzung

- `backend/modules/products/insurance_tax.py`: Steuerregel mit Sätzen je Gültigkeitsbeginn und Aufteilung eines Bruttobetrags. Jede Produktversion verweist über `tax_rules` auf die Regel ihrer Sparte.
- `backend/modules/billing/service.py`: Jede Rechnung erhält die Steuer an derselben Stelle, an der sie gespeichert wird.
- Migration v022: `invoices.net_amount`, `tax_rate`, `tax_amount`, `tax_ruleset`. Trigger verlangen die Angaben für neue Rechnungen, prüfen die Summe und verhindern spätere Änderungen. Bei früheren Rechnungen bleiben die Felder leer.
- `GET .../policies/{id}/invoices` und `.../account` liefern `net_amount`, `tax_rate` und `tax_amount` je Rechnung.

## Architekturentscheidung

Der Satz gehört zur Sparte, weil er gesetzlich feststeht und nicht je Tarif gewählt wird. Eine Satzänderung ist ein weiterer Eintrag mit Gültigkeitsbeginn. Bestehende Einträge werden nicht geändert, da sie Grundlage gespeicherter Rechnungen sind.

Die Steuer einer Korrektur ist die Differenz zweier Steuerbeträge. Würde jede Korrektur für sich gerundet, könnten sich Centabweichungen aufsummieren.

## Grenzen

- Es gibt keine Versicherungsteuernummer. Das Dokument weist darauf hin.
- Steueranmeldung, Abführung und Erstattung fehlen. Dafür wäre der Zahlungseingang maßgeblich, nicht die Rechnung.
- Raten einer Rechnung werden nicht einzeln aufgeteilt. Ändert sich der Satz zwischen zwei Raten, gilt der Satz der ersten Fälligkeit.
- Risiken im Ausland und steuerfreie Verträge sind nicht berücksichtigt.
