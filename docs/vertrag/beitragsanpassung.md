# Beitragsanpassung im Bestand

Eine Anpassung ändert die Beiträge laufender Verträge eines Tarifs um einen Prozentsatz ab einem Stichtag. Die Beiträge für Neuanträge bleiben gleich.

## Abnahmekriterien

1. Eine Vorschau legt den Bestand fest und zeigt Anzahl und Beitragswirkung. Sie ändert keinen Vertrag.
2. Erst die Zustimmung von zwei verschiedenen Personen mit der Rolle `management` macht die Anpassung wirksam (§ 23 VAG, Gutachten B7). Wer die Vorschau erstellt hat, darf eine der beiden sein. Auch die Datenbank lehnt einen Beschluss ohne zwei Zustimmungen ab. Wer zugestimmt hat, entscheidet nicht über einen Einspruch gegen die Anpassung.
3. Je Vertrag gilt die Anpassung ab dem ersten Versicherungsjahr, das am oder nach dem Stichtag beginnt. Der Beitrag verwendet das Alter an diesem Tag.
4. Jeder betroffene Kunde erhält eine Mitteilung. Steigt der Beitrag, kann er innerhalb eines Monats nach Zugang zum Anpassungstag kündigen, unabhängig von der üblichen Frist.
5. Der Tageslauf setzt die Anpassung um. Wiederholte oder parallele Läufe passen keinen Vertrag doppelt an.
6. Vertragsänderung, Mitteilung und Beitragsausgleich entstehen gemeinsam oder gar nicht. Nicht angepasste Verträge sind mit Grund gespeichert.
7. Spätere Vorgänge rechnen mit dem angepassten Beitrag. Frühere Zeiträume bleiben unverändert.

## Regeln

| Regel | Festlegung |
| --- | --- |
| Prozentsatz | Höchstens 20 % nach oben oder unten, zwei Nachkommastellen, nicht null. |
| Stichtag | Ab heute, höchstens ein Jahr im Voraus und frühestens ein Jahr nach der letzten freigegebenen Anpassung desselben Tarifs. |
| Offene Vorschau | Je Tarif höchstens eine. Sie wird beschlossen oder verworfen. Nach der ersten Zustimmung bleibt sie offen. Verwerfen darf jede interne Person mit Begründung. |
| Bestand | Verträge, die vor dem Stichtag begonnen haben und am Anpassungstag in diesem Tarif laufen. Später geschlossene Verträge gehören nicht dazu. |
| Vorlauf | Mitteilung 60 Tage vor dem Anpassungstag, mindestens 40 Tage: ein Monat für die Sonderkündigung, vier Tage bis zum Zugang und bis zu vier Tage, wenn die Frist an einem Wochenende oder Feiertag endet. Ist es dafür zu spät, gilt die Anpassung ab dem folgenden Versicherungsjahr. |
| Häufigkeit | Höchstens eine Anpassung je Vertrag und Versicherungsjahr. |
| Berechnung | Tarifbeitrag mit aktuellen Merkmalen mal Anpassungsfaktor, danach auf Cent gerundet. Mehrere Anpassungen werden multipliziert. |
| Sonderkündigung | Nur wenn der neue Beitrag höher als der bisherige ist, auch bei einem Anstieg durch das Alter (Entscheidung E7). |
| Befristete Verträge | Beginnt das Versicherungsjahr mit der [Verlängerung](vertragsverlaengerung.md), wird die Anpassung vorher angekündigt und mit der Verlängerung wirksam. Läuft der Vertrag aus, entfällt sie. |
| Tarifwechsel | Anpassungen gehören zum Tarif. Nach einem [Wechsel](tarifwechsel.md) zählen sie nicht mehr, nach einer Rückkehr wieder. |
| Versicherungsnehmerwechsel | Die Anpassung gehört zum Vertrag und gilt auch für den neuen Kunden. |

Alle Werte stehen in `adjustment_rules` der Produktversion. Die Vorgänge `premium_adjustment` und `special_cancellation` mit ihren Folgen stehen im [Vorgangskatalog](../betrieb/vorgangskatalog.md).

## Umsetzung

- `backend/modules/products/premium_adjustment.py`: Produktregel mit Grenzen und Fristen.
- `backend/modules/policies/adjustments.py`: Protokoll und offene Verträge.
- `backend/database/adjustment_store.py`: Vorschau, Freigabe und Umsetzung je Vertrag. `policy_store.cancel_after_increase` führt die Sonderkündigung aus.
- `backend/jobs/daily.py`: Lauf `premium-adjustments`, nach den Verlängerungen und vor den Folgerechnungen.
- Eine Anpassung ist eine Vertragsänderung (`policy_changes`, Art `adjustment`, mit `adjustment_id`). Der Vertragsstand führt alle Anpassungen in `premium_adjustments`. `tariffs.price` rechnet sie ein.
- Migration v017: `premium_adjustments`, `premium_adjustment_items` (Bestand der Vorschau) und `premium_adjustment_decisions`. Zustimmungen stehen seit v048 in `premium_adjustment_approvals`, frühere Freigaben bleiben gültig. Das Ergebnis je Vertrag steht seit v027 in [`change_reviews`](aenderungspruefungen.md). `policy_premium_calculations.adjustment_factor` hält den verwendeten Faktor fest.
- `webapp/internal-workspace/premium-adjustments.mjs`: Vorschau und Freigabe unter **Interne Steuerung → Beitragsanpassung**. Die Sonderkündigung steht in der Policenübersicht, auch im Kundenportal.

## Schnittstellen

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/internal/premium-adjustments` | Anpassungen mit Summen und Stand |
| POST | `/api/internal/premium-adjustments` | `product`, `version`, `percent`, `effective_from`, `reason` |
| GET | `/api/internal/premium-adjustments/{id}` | dazu bis zu 200 Verträge mit Ergebnis |
| POST | `/api/internal/premium-adjustments/{id}/approve` | leeres Objekt, Zustimmung einer Person der Geschäftsleitung |
| POST | `/api/internal/premium-adjustments/{id}/reject` | `reason` |
| POST | `/api/internal/policies/{id}/special-cancellation` | leeres Objekt, ebenso unter `/api/customer` |

## Architekturentscheidung

Die Anpassung ist ein Faktor auf den bestehenden Tarif und keine neue Produktversion. So bleibt der Leistungsumfang gleich, und der Beitrag lässt sich nach jeder Änderung aus Tarif und Anpassungen neu ableiten. Einen festen neuen Betrag je Vertrag zu speichern, würde bei späteren Änderungen nicht reichen.

Vorschau und Umsetzung rechnen mit derselben Funktion. Die Umsetzung prüft jeden Vertrag erneut, weil zwischen beidem bis zu ein Jahr liegt.

## Grenzen

- Die Vorschau bearbeitet den Bestand in einer Transaktion und sperrt solange andere Schreibvorgänge. Für die lokale Demo genügt das. Ab einem Bestand, bei dem das merklich dauert, gehört sie in einen eigenen Lauf mit Zwischenständen. Schnittstelle bleibt `adjustment_store.preview`, eine Datenmigration ist nicht nötig.
- Eine freigegebene Anpassung lässt sich nicht insgesamt zurücknehmen, nur je Vertrag nach einem [Einspruch](../schaden/einspruch-entscheidung.md).
- Ist eine frühere Anpassung eines Vertrags freigegeben, aber noch nicht umgesetzt, fehlt sie in der Vorschau der nächsten. Die Umsetzung rechnet beide ein.
- Hat der Versicherer bereits gekündigt, ist wie bei der üblichen Kündigung keine frühere Sonderkündigung möglich.
- Wird ein Vertrag wegen einer Kündigung übersprungen und die Kündigung danach zurückgenommen, bleibt er unverändert.
- Prozentsätze, Fristen und Texte sind fiktiv. Die Berechtigung zu einer Anpassung und die Form der Mitteilung sind rechtlich zu prüfen. Der [Versand](../betrieb/dokumentenversand.md) ist simuliert.
