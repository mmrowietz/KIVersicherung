# Änderungsschlüssel und Vertragsbewegungen

Eine Änderung verursacht eine Bewegung des Vertrags. Die Bewegung erzeugt neue Zeitscheiben mit technischer und fachlicher Gültigkeit. Ein Schlüssel nennt die Änderung. Der Todesfall ist eine Änderung unter anderen und hat keine eigenen Tabellen.

## Abnahmekriterien

1. Eine Schlüsseltabelle enthält alle Änderungen, die einen Vertrag bewegen.
2. Jede Vertragsänderung, jeder Vertragsstand und jede Zeitscheibe trägt genau einen Schlüssel. Fehlende und unbekannte Schlüssel lehnt die Datenbank ab, gespeicherte sind unveränderlich.
3. Alle Zeitscheiben einer Bewegung haben denselben technischen Beginn und denselben Schlüssel.
4. Todesfall und Rücknahme sind geschlüsselte Änderungsvorgänge. Ihre Folgen, Regeln und Schnittstellen bleiben gleich.
5. Bestehende Daten erhalten ihren Schlüssel nachträglich. Ist der Anlass nicht überliefert, steht das im Schlüssel.
6. Ein neuer Versicherungsnehmer erfährt über den Schlüssel nicht, dass der vorherige verstorben ist.

## Zusammenhang

| Schritt | Tabelle | `change_code` bedeutet |
| --- | --- | --- |
| Prüfung | `change_reviews`, auch für abgelehnte Änderungen | Geprüfte Änderung |
| Änderung | `policy_changes`, beim Todesfall `change_cases`. Eine Kündigung steht nur als Prüfung und Bewegung | Schlüssel der Änderung |
| Bewegung | `policy_versions`, alle Einträge mit gleichem `recorded_at` | Änderung, durch die der Stand entstanden ist |
| Zeitscheibe | `policy_time_intervals` | Änderung, durch die die Zeitscheibe entstanden ist |

Der Schlüssel nennt den Anlass, nicht den Inhalt. Beispiel: Eine Kündigung hebt einen geplanten Umzug auf. Alle Stände und Zeitscheiben dieser Bewegung tragen `customer_cancellation`. Den Inhalt eines Stands bestimmt weiter `change_key`.

Beispiel mit Tod am 10. März, gemeldet am 20. März:

| Technisch von | Technisch bis | Fachlich von | Fachlich bis | Stand | Schlüssel |
| --- | --- | --- | --- | --- | --- |
| 1. Januar | 20. März | 1. Januar | offen | aktiv | `contract_issue` |
| 20. März | offen | 1. Januar | 11. März | aktiv | `policyholder_death` |
| 20. März | offen | 11. März | offen | beendet | `policyholder_death` |

## Schlüssel

| Art | Schlüssel |
| --- | --- |
| Beginn | `contract_issue` |
| Änderung | `household_change`, `address_change`, `birth_date_correction`, `policyholder_change`, `policyholder_death_continuation`, `tariff_change`, `premium_adjustment` |
| Laufzeit | `contract_renewal` |
| Beendigung | `customer_cancellation`, `special_cancellation`, `payment_default`, `first_premium_rescission`, `insurer_ordinary`, `insurer_after_claim`, `customer_after_claim`, `policyholder_death`, `application_withdrawal` |
| Rücknahme | `cancellation_withdrawal`, `policyholder_death_retraction` |
| Unbekannt | `legacy_change`, nur für ältere Daten |

Die Schlüssel gelten für alle Sparten. Voraussetzungen und Folgen stehen weiter je Sparte und Produktversion im [Vorgangskatalog](../betrieb/vorgangskatalog.md), mit denselben Schlüsseln.

## Tabellen

| Tabelle | Inhalt |
| --- | --- |
| `change_types` | Schlüssel, Bezeichnung und Art |
| `change_cases` | Änderungsvorgang zu einer Person mit Schlüssel, Datum, Begründung, Ansprechpartner und Verweis auf den zurückgenommenen Vorgang |
| `change_effects` | Folgen eines Vorgangs: Ergebnis je Vertrag und Maßnahmen |
| `change_reviews` | [Prüfungen von Vertragsänderungen](aenderungspruefungen.md) mit Ergebnis und Regelversion |

Migration v026 legt die Tabellen an, übernimmt `customer_death_reports`, `customer_death_retractions`, `customer_death_contracts` und `customer_death_measures` vollständig und entfernt sie danach. Vor der Migration entsteht wie immer eine Sicherung.

## Neue Änderung ergänzen

1. Schlüssel in `backend/modules/policies/change_types.py` eintragen.
2. Migration ergänzen, die ihn in `change_types` speichert. Ein Test vergleicht beide Listen.
3. Wird die Änderung geprüft und kann abgelehnt werden, eine [Prüfart](aenderungspruefungen.md#neue-art-ergänzen) ergänzen.
4. Vorfall mit demselben Schlüssel im Vorgangskatalog definieren. Ein Test lehnt vertragsbewegende Vorfälle ohne Schlüssel ab.

## Anzeige

**Neuanträge → Gültigkeitsintervalle anzeigen** nennt je Zeitscheibe, wodurch sie entstanden ist. Die internen Schnittstellen `/intervals`, `/history` und `/at` liefern `change_code` und `change_label`, `/changes` nur `change_code`. Im Kundenportal fehlen beide Angaben.

## Grenzen

- Zahlweise, Mandate und Schäden bewegen den Vertrag nicht und erzeugen keine Zeitscheiben. Sie haben deshalb keinen Schlüssel.
- `change_cases` enthält bisher nur Todesfall und Rücknahme, weil sie eine Person und alle ihre Verträge betreffen. Prüfungen zu einem Vertrag stehen in `change_reviews`.
- `policy_changes.kind` bleibt als technische Angabe, welche Merkmale sich ändern.
