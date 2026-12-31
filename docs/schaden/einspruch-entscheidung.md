# Einsprüche bewerten und entscheiden

Schritt 23 (Anforderung A13), Regeln nach E17. Baut auf [Einsprüche aufnehmen](einsprueche.md) auf. Eine unbeteiligte Person prüft den Fall Punkt für Punkt, entscheidet und führt eine Abhilfe im selben Schritt aus. Der Kunde erhält eine begründete Antwort.

## Abnahmekriterien

1. Entscheiden kann nur die zuständige Person. Wer die angefochtene Entscheidung oder einen früheren Einspruch dagegen entschieden hat, kann es nicht, auch nicht direkt in der Datenbank.
2. Ohne vollständige Prüfpunkte gibt es keine Entscheidung. Neue Angaben des Kunden machen eine Bewertung ungültig. Bei einer Kündigung wegen Zahlungsverzugs ist die Zahlung innerhalb eines Monats ein eigener Punkt.
3. Ist ein Prüfpunkt nicht erfüllt, lässt sich der Einspruch nicht zurückweisen.
4. Eine Abhilfe wird im selben Schritt ausgeführt. Scheitert sie, gibt es weder Entscheidung noch Schreiben.
5. Eine zurückgenommene Kündigung lässt den Schutz ohne Lücke weiterlaufen. Schäden aus der Zwischenzeit werden neu geprüft.
6. Die Antwort nennt Ergebnis, Begründung und bei Zurückweisung, Teilabhilfe und Vergleich die weiteren Wege. Bewertung, Aussichten und Belege erscheinen weder im Schreiben noch im Portal noch in der Auskunft.
7. Mit der Entscheidung enden alle Sperren. Frühere Bewertungen und Entscheidungen bleiben lesbar. Mit neuen Tatsachen ist ein weiterer Einspruch möglich, über den eine andere Person entscheidet.
8. Rückfragen und Zwischenbescheide mit neuem Termin gehen als Schreiben hinaus und stehen im Portal.
9. Schadenzahlungen brauchen weiter eine zweite Person.

## Ablauf

1. **Bewerten:** Zu jedem Prüfpunkt zeigt die Akte gespeicherte Tatsachen und Fundstellen, aber keinen Vorschlag für das Ergebnis. Die zuständige Person wählt „erfüllt“, „nicht erfüllt“ oder „offen“ und nennt einen Beleg. „Erfüllt“ heißt, dass der Versicherer an diesem Punkt richtig gehandelt hat. Dazu kommen Zusammenfassung, Aussichten, Streitwert und Empfehlung.
2. **Nachfragen oder verschieben:** Eine Rückfrage setzt den Fall auf „wartet auf Kunden“. Frist und Schutz laufen weiter. Ein Zwischenbescheid nennt den Grund und einen neuen Termin.
3. **Entscheiden:** Ergebnis, Abhilfe und Begründung für den Kunden. Abhilfe, Entscheidung, Protokoll und Schreiben entstehen in einer Transaktion.

## Regeln

| Regel | Wert |
| --- | --- |
| Prüfliste | `dispute-check-demo-v2` in `checkpoints.py`, je Art der Entscheidung und bei Kündigungen je Grund |
| Ergebnisse | `granted` abgeholfen, `partly_granted` teilweise abgeholfen, `rejected` zurückgewiesen, `settled` verglichen |
| Vergleich | Nur mit Tag und Weg der Zustimmung, zwischen Eingang und heute |
| Neuer Termin | Nach dem bisherigen, höchstens 60 Tage ab heute. Danach überwacht der Tageslauf den neuen Termin |
| Offener Punkt | Verhindert jede Entscheidung. Fehlt ein Nachweis, den der Versicherer erbringen muss, ist der Punkt nicht erfüllt |

## Abhilfen

Jedes Ergebnis außer der Zurückweisung braucht eine Abhilfe. Nur eine Beschwerde kommt ohne aus.

| `kind` | Zu | Wirkung | Vorgang |
| --- | --- | --- | --- |
| `claim_decision` | Schadenentscheidung | Höhere Leistung, volle Abhilfe nur mit voller Leistung. Die Zahlung braucht eine zweite Person | `claim_decision` |
| `claim_reassignment` | Fehlende Deckung | Vertrag, Schadentag oder Schadenart berichtigen. Danach muss Deckung bestehen | `claim_reassignment` |
| `withdraw_cancellation` | Kündigung des Versicherers | Vertrag läuft ohne Lücke weiter. Eine ersetzte Kündigung des Kunden gilt wieder. Schäden ab dem Kündigungstag werden neu zugeordnet, wenn sich ihre Deckung ändert | `cancellation_withdrawal` |
| `end_contract` | Abgelehnte Kündigung oder abgelehnter Widerruf | Vertragsende ab dem gewünschten Tag, auch außerhalb der üblichen Frist | Kündigung des Kunden |
| `accept_withdrawal` | Abgelehnter Widerruf | Neue Prüfung mit dem richtigen Eingangstag | `application_withdrawal` |
| `reverse_adjustment` | Beitragsanpassung | Spätere Vertragsstände ohne die Anpassung neu berechnen, Beitrag ausgleichen | `premium_adjustment_reversal` |
| `waiver` | Rechnung, Mahnung | Verzicht als eigene Buchung `goodwill` mit Steueranteil. Spätere Abrechnungen fordern ihn nicht erneut | `invoice_waiver` |
| `dunning_hold` | Mahnung | Mahnsperre bis zu einem Tag | `dunning_hold_placement` |
| `reassess_application` | Abgelehnter Antrag | Neue Prüfung mit den heutigen Regeln, danach der übliche [Abschluss](../vertrag/automatischer-abschluss.md) | `contract_issue` und Vorstufen |
| `performed` | Alle | Bestätigt eine Korrektur, die seit dem Einspruch gespeichert wurde. Das System prüft, dass es sie gibt | – |

## Schnittstellen

Alle unter `/api/internal/disputes/{id}`, nur für Mitarbeitende. Die Akte (`GET`) enthält zusätzlich `checklist`, `remedies`, `assessments` und `decision_taken`.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| POST | `/assessment` | `assessment` mit `points` (je Kennung `result`, `evidence`), `summary`, `prospects`, `amount`, `recommendation` |
| POST | `/decision` | `outcome`, `content`, je nach Ergebnis `remedy` (`kind` und Felder), `agreed_on`, `agreed_channel` |
| POST | `/question` | `content` |
| POST | `/interim-notice` | `due_on`, `content` |

## Daten und Module

| Tabelle | Inhalt |
| --- | --- |
| `dispute_entries` | Neu: Rückfrage, Zwischenbescheid mit Termin und Antwort an den Kunden |
| `dispute_assessments`, `dispute_assessment_points` | Bewertungen mit Stand der Angaben, Version der Prüfliste, Beleg und Fundstellen samt Kennung des Wortlauts am Tag der Entscheidung |
| `dispute_decisions` | Ergebnis, Bewertung, ausgeführte Abhilfe, Zustimmung |

Migration v036. Trigger prüfen Beteiligung, Vollständigkeit, Stand der Angaben und den Widerspruch zwischen Zurückweisung und Bewertung. Einträge sind unveränderlich. Nur der Löschlauf ersetzt Texte.

- `backend/modules/disputes/checkpoints.py`, `assessments.py`: Prüfliste, Bewertungen und Voraussetzungen.
- `backend/database/dispute_evidence.py`: Tatsachen und Fundstellen je Prüfpunkt. Ohne Rechtsdatenbank fehlt nur die Kennung des Wortlauts.
- `backend/database/dispute_remedies.py`: Mögliche Abhilfen und ihre Ausführung.
- `backend/database/dispute_review.py`: Abläufe in je einer Transaktion.
- `webapp/internal-workspace/dispute-review.mjs`: Formulare.

**Architekturentscheidung:** Abhilfen rufen die vorhandenen Vorgänge auf und schreiben nicht selbst in Vertrag, Schaden oder Rechnung. Deshalb gelten dort dieselben Prüfungen, Folgen und Schreiben wie sonst.

## Grenzen

- Für einen abgelehnten Tarifwechsel, eine Übertragung oder eine Verlängerung gibt es keine eigene Abhilfe. Sie wird über die passende Funktion ausgeführt und mit `performed` bestätigt.
- Ein Verzicht betrifft den Beitrag eines Zeitraums. Zinsen oder Schadenersatz kennt das System nicht.
- Eine Vollmacht zur Kündigung und Nachweise auf Papier sind nicht gespeichert. Die Person prüft sie außerhalb und nennt den Beleg.
- Die Auskunft enthält Ergebnis und Antwort, aber nicht die interne Bewertung. Ob das nach Art. 15 DSGVO zulässig ist, ist rechtlich zu klären.
- Prüfliste, Texte und Termine sind Demoannahmen und nicht juristisch geprüft.
- Schlichtung, Aufsicht und Klagen des Kunden beschreibt [Verfahren](verfahren.md).
