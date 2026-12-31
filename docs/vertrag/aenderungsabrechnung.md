# Abrechnung und Dokumente bei Vertragsänderungen

## Abnahmekriterien

1. Nach jeder Vertragsänderung entspricht die Summe aller Rechnungen eines Zeitraums dem taggenau geschuldeten Beitrag nach aktuellem Vertragsstand.
2. Ein höherer Beitrag erzeugt eine Nachbelastung, ein niedrigerer eine Gutschrift. Ohne Beitragsunterschied entsteht keine Rechnung.
3. Eine Kündigung schreibt den Beitrag ab dem Vertragsende gut. Eine erneute Kündigung mit anderem Datum und die Rücknahme gleichen den Unterschied aus. Ein Widerruf führt zur Summe null.
4. Jede wirksam gewordene Änderung erhält einen Nachtrag, auch ohne Beitragswirkung. Kündigung und Rücknahme erhalten eine Bestätigung. Ändert ein Vorgang einen späteren, bereits dokumentierten Stand, entsteht ein aktualisierter Nachtrag.
5. Vertragsstand, Rechnung und Dokumente entstehen gemeinsam oder gar nicht. Eine abgelehnte Kündigung erzeugt weder Rechnung noch Dokument.
6. Bestehende Rechnungen und Dokumente werden nicht verändert.

## Berechnung

`backend/modules/billing/service.py` vergleicht je Beitragsrechnung den geschuldeten mit dem bisher berechneten Betrag. Der geschuldete Beitrag ist die Summe der aktiven Zeitabschnitte: Jahresbeitrag × Tage ÷ Tage des Versicherungsjahres, je Abschnitt kaufmännisch auf Cent gerundet. Aneinandergrenzende Abschnitte mit gleichem Beitrag gelten als einer, damit keine Rundungsdifferenzen entstehen.

- Nachbelastungen sind 14 Tage nach Erfassung fällig, frühestens zu Beginn des Zeitraums. Gutschriften sind sofort fällig.
- `related_invoice_id` verweist auf die vorherige Rechnung desselben Zeitraums. Der eindeutige Verweis verhindert zwei Ausgleiche auf demselben Stand.
- `invoice_segments` speichert zu jedem Ausgleich die verwendeten Zeitabschnitte mit Vertragsversion, Jahresbeitrag und Betrag.

`backend/database/settlement.py` verbindet Abrechnung und Dokumente mit den Vertragstransaktionen. Alle Schreiben gehen an den aktuellen Kundenstand, nach einer Zusammenführung an den Zielkunden.

## Architekturentscheidung

Der Ausgleich gegen den Sollbetrag ersetzt eigene Rechenregeln je Vorgang. Rückdatierungen, mehrfache Änderungen und Rücknahmen folgen dadurch derselben Regel, und ein erneuter Aufruf ändert nichts.

## Grenzen

- Ausgeglichen werden bereits berechnete Versicherungsjahre. Änderungen für spätere Jahre fließen in die [Folgerechnung](../betrieb/tageslauf.md) ein.
- Policen ohne Erstrechnung erhalten nur Dokumente.
- Ein Verzicht nach einem [Einspruch](../schaden/einspruch-entscheidung.md) mindert den geschuldeten Beitrag des Zeitraums. Spätere Abrechnungen fordern ihn nicht erneut.
- Eine Gutschrift ist keine Auszahlung. Sie wird verrechnet oder gesondert ausgezahlt, siehe [Zahlungen](../zahlung/zahlungen.md).
- Reine Namens- und E-Mail-Änderungen ändern den Vertrag nicht und erhalten keinen Nachtrag.
- Die Steuer einer Korrektur beschreibt [Versicherungsteuer](../recht/versicherungsteuer.md). Den [Versand](../betrieb/dokumentenversand.md) übernimmt der Tageslauf. Taggenaue Abrechnung und Fälligkeiten sind Demoannahmen und vor einem echten Betrieb fachlich zu prüfen.
