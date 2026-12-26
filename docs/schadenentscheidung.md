# Prüfung und Entscheidung von Schäden

Teil 2 der Schadenbearbeitung, baut auf der [Schadenmeldung](schadenmeldung.md) auf. Mitarbeitende prüfen einen Schaden und entscheiden je Teilschaden. Die Zahlung mit Freigabe durch eine zweite Person beschreibt [Schadenzahlung](schadenzahlung.md).

## Abnahmekriterien

1. Eine Person nimmt den Schaden in Prüfung. Erst danach sind Entscheidungen möglich, und nur durch diese Person.
2. Je Teilschaden gibt es eine begründete Entscheidung: Leistung, Teilleistung, Ablehnung oder Schließen ohne Entscheidung, etwa nach einer irrtümlichen Meldung.
3. Vor jeder Entscheidung wird die Deckung erneut geprüft. Weicht sie von der gespeicherten Prüfung ab, ist zuerst die Zuordnung neu zu speichern.
4. Ohne Versicherungsschutz am Schadentag oder vor geklärter [Zuordnung](schadendialog.md) ist keine Leistung möglich. Auch die Datenbank lehnt sie ab.
5. Alle Leistungen eines Schadens aus derselben Leistungsart überschreiten zusammen nicht die Leistungsgrenze.
6. Eine spätere Entscheidung ersetzt die frühere. Beide bleiben mit Begründung, Person und Zeitpunkt erhalten.
7. Entscheidungen und Schreiben an den Kunden entstehen gemeinsam oder gar nicht.
8. Kunden sehen Ergebnis, Betrag und Begründung, aber nicht, wer entschieden hat.
9. Jede Entscheidung passt die [Reserve](schadenreserven.md) an.
10. Abgeschlossene Schäden verhindern die Löschung des Vertrags nicht mehr.

## Regeln

| Regel | Festlegung |
| --- | --- |
| Stand | „Gemeldet“, „In Prüfung“, „Entschieden“ (es ist noch etwas zu zahlen oder zurückzufordern) oder „Abgeschlossen“ (keine Leistung oder vollständig gezahlt). Er wird aus den Einträgen abgeleitet. |
| Teilweise entschieden | Solange ein Teilschaden offen ist, bleibt der Schaden in Prüfung. |
| Betrag | Pflicht bei Leistung und Teilleistung, größer als null, zwei Nachkommastellen. Die geschätzte Höhe ist nur eine Angabe und keine Grenze. |
| Leistungsgrenze | Gilt je Schaden und Leistungsart. Es zählen die geltenden Entscheidungen aller Teilschäden. |
| Neue Zuordnung | Hebt bisherige Entscheidungen auf, weil ihre Grundlage neu geprüft wurde. Jeder Teilschaden ist erneut zu entscheiden, der Kunde wird informiert. |
| Nachmeldung | Ein neuer Teilschaden bringt einen entschiedenen Schaden zurück in Prüfung. Die übrigen Entscheidungen gelten weiter. |
| Neue Angaben | Ergänzt jemand einen Schaden, der geprüft wird oder entschieden ist, wird er intern gekennzeichnet, bis eine Person das bestätigt oder entscheidet. So lange verhindert er die Löschung. |
| Übernahme | Eine andere Person kann die Prüfung übernehmen und danach entscheiden. Jede Übernahme ist gespeichert. |
| Zweite Person | Für die Entscheidung nicht nötig, erst für die Zahlung (Entscheidung E8). |

Die Vorgänge `claim_review` und `claim_decision` mit ihren Folgen stehen im [Vorgangskatalog](vorgangskatalog.md).

## Umsetzung

- `backend/modules/claims/decisions.py`: Prüfregeln für Entscheidungen und Leistungsgrenze.
- `backend/modules/claims/repository.py`: Protokoll, geltende Entscheidung und abgeleiteter Stand.
- `backend/database/claim_store.py`: `start_claim_review` und `decide_claim`.
- Migration v019: `claim_reviews` und `claim_decisions`. Eine Entscheidung verweist auf die Deckungsprüfung, auf der sie beruht. Datenbankregeln verhindern Leistungen ohne Schutz, ohne Prüfung oder auf überholter Grundlage. Die Leistungsgrenze prüft `decisions.py` in derselben Transaktion.
- Oberfläche: Entscheidungen unter **Interne Steuerung → Schäden**, Ergebnis unter **Meine Schäden** im Portal.

## Schnittstellen

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| POST | `/api/internal/claims/{id}/review` | leeres Objekt |
| POST | `/api/internal/claims/{id}/decisions` | `items` mit je `position`, `assessment_id`, `outcome` (`full`, `partial`, `rejected`, `closed`), `reason` und bei Leistung `amount` |

`assessment_id` ist die Deckungsprüfung, die beim Entscheiden angezeigt wurde. Hat jemand die Zuordnung inzwischen geändert, wird die Entscheidung abgelehnt.

`GET /api/internal/claims/{id}` enthält zusätzlich Prüfungen und alle Entscheidungen, der Kundenbereich nur die geltende Entscheidung je Teilschaden.

## Architekturentscheidung

Eine Entscheidung gilt nur, solange ihre Deckungsprüfung die neueste ist. So kann keine Leistung auf einem überholten Vertragsstand beruhen, ohne dass ein Statusfeld gepflegt werden muss. Die Zahlung stützt sich ausschließlich auf geltende Entscheidungen.

Mehrere Teilschäden lassen sich zusammen entscheiden. Der Kunde erhält dann ein Schreiben statt mehrerer.

## Grenzen

- Ein Urteil gegen den Kunden wird über die [Abwehr](abwehr-fuer-kunden.md) zur Entscheidung.
- Ändert sich der Vertrag nach der Entscheidung rückwirkend, zeigt die interne Ansicht die Abweichung. Die Entscheidung ändert sich nicht automatisch.
- Selbstbeteiligung, Mitverschulden, Vorschüsse und eine Jahreshöchstleistung sind nicht abgebildet.
- Begründungen und Texte sind fiktiv und rechtlich nicht geprüft. Der [Versand](dokumentenversand.md) ist simuliert.
