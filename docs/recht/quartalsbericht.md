# Interner Quartalsbericht

Schritt 16 im [Umsetzungsplan](../plaene/umsetzungsplan.md#16-aufsichtsbericht-umgesetzt). Der Bericht fasst je Quartal Verträge, Beiträge, Schäden, Zahlungen und Reserven zusammen. Er ist nur für den internen Gebrauch: Nach Entscheidung E10e gibt es keine Behördenformate und keine Übermittlung.

## Abnahmekriterien

1. Nach dem Ende eines Quartals entsteht der Entwurf ohne Zutun einer Person. Fehlende Quartale seit dem letzten Bericht holt der nächste Lauf nach.
2. Jede Fassung nennt Quartal, Kenntnisstand, Regelversion und Prüfsumme. Eine Berechnung mit demselben Quartal und Kenntnisstand ergibt dieselben Zahlen.
3. Später erfasste Buchungen ändern keine gespeicherte Fassung. Sie erscheinen in einer neuen Fassung, und diese nennt jede geänderte Zahl des Vorquartals.
4. Der Entwurf prüft sich selbst: Verträge, Beiträge und Kundenkonten müssen rechnerisch aufgehen. Lücken in den Daten stehen als offene Punkte im Bericht.
5. Freigeben oder zurückgeben kann nur die Rolle `management`, eine Rückgabe braucht eine Begründung. Freigeben lässt sich nur die neueste Fassung.
6. Keine Fassung und keine Entscheidung lässt sich ändern oder löschen.
7. Tabelle und CSV zeigen dieselben Zahlen, je Sparte und gesamt.
8. Der Bericht enthält nur Summen und Anzahlen, keine Angaben zu Kunden.
9. Ist der Ablauf angehalten, entsteht kein Entwurf. Nach der Fortsetzung holt ihn der nächste Lauf nach.

## Ablauf

1. Der [Tageslauf](../betrieb/tageslauf.md) erstellt nach dem Quartalsende einen Entwurf (`quarterly-reports`). Er beginnt mit dem Quartal nach dem letzten Bericht, ohne Bericht mit dem zuletzt beendeten. Quartale, bis zu deren Ende es keinen Vertrag gab, erhalten keinen Bericht.
2. Der Entwurf erscheint als „Quartalsbericht freigeben“ im [Arbeitskorb](../betrieb/arbeitskorb.md).
3. Die Rolle `management` gibt ihn frei oder mit Begründung zurück.
4. Jede Person der internen Steuerung kann für ein beendetes Quartal eine neue Fassung erstellen, etwa nach einer Rückgabe oder späteren Buchungen. Ohne geänderte Zahl entsteht keine weitere Fassung, außer nach einer Rückgabe.

Stände einer Fassung: Entwurf, freigegeben, zurückgegeben, abgelöst. Je Quartal gilt die letzte freigegebene Fassung. Eine neuere, noch offene Fassung löst sie nicht ab.

## Wer beteiligt ist

| Schritt | Person nötig? | Grund |
| --- | --- | --- |
| Entwurf und Prüfung | nein | Zusammenzählen und Abgleichen ist Rechenarbeit, siehe Gutachten B32. |
| Freigabe oder Rückgabe | ja, eine Person der Geschäftsleitung | Eigene Festlegung. §§ 40 und 43 VAG betreffen Berichte, die veröffentlicht oder der Aufsicht übermittelt werden. Der interne Bericht folgt demselben Muster. |

## Kennzahlen

Regel `quartalsbericht-v1` in `backend/modules/law_compliance_reporting/reports/figures.py`. Jede Kennzahl steht je Sparte und gesamt im Bericht, dazu der Wert des Vorquartals zum selben Kenntnisstand.

| Bereich | Kennzahl | Kennung | Bedeutung |
| --- | --- | --- | --- |
| Verträge | Neue Verträge | `contracts_new` | Versicherungsschutz beginnt im Quartal. |
| Verträge | Beendete Verträge | `contracts_ended` | Versicherungsschutz endet im Quartal, aus jedem Grund. |
| Verträge | Verträge am Quartalsende | `contracts_active` | Versicherungsschutz besteht am letzten Tag. |
| Verträge | Jahresbeitrag dieser Verträge | `annual_premium` | Vereinbarter Beitrag für ein Jahr mit Versicherungsteuer, ohne Zuschlag für Raten. |
| Beiträge | Berechnete Beiträge | `premium_billed` | Rechnungen und Nachbelastungen abzüglich Gutschriften und Verzicht, mit Versicherungsteuer. |
| Beiträge | Darin enthaltene Versicherungsteuer | `premium_tax` | Teil der berechneten Beiträge. |
| Beiträge | Berechnete Beiträge ohne Steuer | `premium_net` | Berechnete Beiträge abzüglich Versicherungsteuer. |
| Beiträge | Verdiente Beiträge ohne Steuer | `premium_earned` | Anteil der berechneten Beiträge, der taggenau auf die Zeit bis zum Quartalsende entfällt und noch nicht in früheren Quartalen stand. |
| Beiträge | Offene Beiträge am Quartalsende | `premium_open` | Summe der Kundenkonten, auf denen noch etwas zu zahlen ist. |
| Beiträge | Guthaben der Kunden am Quartalsende | `customer_credit` | Summe der Kundenkonten mit Guthaben. |
| Schäden | Gemeldete Schäden | `claims_reported` | Meldungen, die im Quartal eingingen. |
| Schäden | Gemeldete Teilschäden | `items_reported` | Auch nachgemeldete Teilschäden zu älteren Meldungen. |
| Schäden | Entscheidungen mit Leistung | `items_paid` | Volle oder teilweise Leistung. Abschläge zählen nicht. |
| Schäden | Entscheidungen ohne Leistung | `items_refused` | Abgelehnt oder ohne Leistung geschlossen. |
| Schäden | Offene Teilschäden am Quartalsende | `items_open` | Zur letzten Deckungsprüfung gibt es noch keine Entscheidung. |
| Schäden | Schadenaufwand | `claims_expense` | Schadenzahlungen abzüglich Rückzahlungen, dazu die Veränderung der Schadenreserve. |
| Zahlungen | Zahlungseingänge auf Beiträge | `premium_received` | Gebuchte Eingänge nach Wertstellung. |
| Zahlungen | Rücklastschriften und Korrekturen | `premium_reversed` | Gegenbuchungen. Ein Minus mindert die Eingänge. |
| Zahlungen | Auszahlungen an Kunden | `premium_refunded` | Ausgezahlte Guthaben und Erstattungen. |
| Zahlungen | Schadenzahlungen | `claims_paid` | Freigegebene Zahlungen. |
| Zahlungen | Rückzahlungen zu Schäden | `claims_repaid` | Eingegangene Rückzahlungen, ohne Verzicht. |
| Zahlungen | Kosten von Verfahren | `proceeding_costs` | Kosten für Gericht, Anwalt und Gutachten abzüglich Erstattungen. |
| Reserven | Beitragsüberträge | `premium_unearned` | Berechnete Beiträge ohne Steuer für die Zeit nach dem Quartalsende. |
| Reserven | Schadenreserve | `claims_reserve` | Summe der Reserven je Teilschaden am Quartalsende. |
| Reserven | Reserve für Verfahren | `proceeding_reserve` | Summe der Reserven je Verfahren am Quartalsende. |

- Gezählt wird, was bis zum Kenntnisstand erfasst war. Buchungen gehören zum Quartal ihres fachlichen Tages, Schadenmeldungen und Entscheidungen zum Quartal ihrer Erfassung.
- Beträge werden in ganzen Cent addiert. Verdiente Beiträge werden je Rechnung aus dem Gesamtstand gerundet, damit die Quartale zusammen genau die Rechnung ergeben.
- Eine Vertragsänderung ohne Lücke im Schutz beendet und beginnt keinen Vertrag.
- Die Sparte folgt aus dem Produkt des Vertrags, bei Schäden aus dem zugeordneten Vertrag.

## Prüfungen und offene Punkte

Vier Prüfungen müssen je Produkt ohne Differenz aufgehen: Vertragsbestand, verdiente Beiträge mit Beitragsüberträgen, Versicherungsteuer und Kundenkonten. Eine nicht bestandene Prüfung verhindert den Entwurf nicht, sie steht als offener Punkt darin.

Weitere offene Punkte: Rechnungen ohne ausgewiesene Steuer, Teilschäden ohne Reserve, Buchungen in anderer Währung, Zahlen ohne Sparte und ein nicht freigegebener Bericht über das Vorquartal.

**Bericht nachrechnen** prüft die Prüfsumme und berechnet die Fassung zweimal: mit ihrem Kenntnisstand, dann müssen dieselben Zahlen herauskommen, und mit dem heutigen, dann erscheinen spätere Buchungen.

## Grenzen

- Reserven für eingetretene, aber noch nicht gemeldete Schäden fehlen.
- Kosten der Schadenbearbeitung, Betriebskosten, Rückversicherung und Kapitalanlagen sind nicht erfasst.
- Offene Beiträge enthalten auch Beträge, die noch nicht fällig sind.
- Tarif und Reserven sind fiktiv. Der Bericht ist weder ein Jahresabschluss noch eine Meldung an die Aufsicht.
- Löscht der [Löschlauf](auskunft-loeschung.md) alte Verträge oder Kunden, ergibt die Nachrechnung einer alten Fassung andere Zahlen. Die gespeicherte Fassung bleibt gültig, die Prüfsumme weist sie nach.
- Zahlen wurden nur an erfundenen Daten geprüft.

## API

Pfade unter `/api/internal`, Zugang mit der Rolle `internal`:

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/reports` | Fassungen ohne Inhalt, mögliche Quartale |
| POST | `/reports` | `quarter`, zum Beispiel `2026-Q4`: neue Fassung |
| GET | `/reports/{id}` | Fassung mit Kennzahlen, Prüfungen und offenen Punkten |
| GET | `/reports/{id}/check` | Nachrechnung, speichert nichts |
| GET | `/reports/{id}/csv` | Tabelle als CSV: UTF-8 mit Kennung, Semikolon, Dezimalkomma |
| POST | `/reports/{id}/approve` | Freigabe, nur `management` |
| POST | `/reports/{id}/return` | `reason`: Rückgabe, nur `management` |

Die Seite steht unter **Interne Steuerung → Quartalsberichte**.

## Umsetzung

- `backend/modules/law_compliance_reporting/reports/`: `quarters.py` (Zeitraum), `figures.py` (Kennzahlen), `draft.py` (Inhalt, Prüfungen, Vergleich), `journal.py` (Fassungen und Stände), `export.py` (CSV).
- `backend/database/report_store.py`: Schreibwege. Kenntnisstand, Berechnung und Speicherung liegen in einer Schreibtransaktion.
- Migration v053: `supervisory_reports` und `supervisory_report_decisions`. Trigger verhindern Änderung, Löschung und eine Entscheidung über eine alte Fassung.
- Tests: `tests/test_quartalsbericht.py`, `tests/reports.test.mjs`.

In einem bestehenden Bestand ruht der Ablauf, bis die Rolle `legal` Gutachten B32 übernommen und die Geschäftsleitung die Regel freigegeben hat, siehe [Aufsicht](../betrieb/aufsicht-automatik.md). Entwürfe lassen sich bis dahin selbst erstellen.

## Entscheidungen zum Aufbau

- **Inhalt als Ganzes gespeichert:** Eine Fassung enthält alle Zahlen, Bezeichnungen und Hinweise als JSON. Sie bleibt lesbar, auch wenn sich Regeln oder Bezeichnungen später ändern.
- **Berechnung direkt aus dem Bestand:** Für die Demo reicht eine Abfrage je Kennzahl in SQLite. Zielsystem sind Abfragen auf einer lesenden Kopie der Datenbank oder vorberechnete Tageswerte. Auslöser ist eine Schreibtransaktion von mehr als einer Sekunde. Betroffen ist nur `figures.measure`, gespeicherte Berichte bleiben. Abnahme: Beide Wege ergeben für dieselben Quartale und Kenntnisstände dieselben Zahlen.
