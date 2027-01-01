# Vorfälle und Datenpannen

Schritt 75 im [Plan der Pflichtprozesse](../plaene/pflichtprozesse-plan.md#75-it-vorfälle-und-datenpannen), dort stehen die Abnahmekriterien. Rechtlicher Hintergrund: Gutachten B36, N20 und N21. Regel `vorfaelle-demo-v1`.

## Ablauf

1. Jemand meldet einen Vorfall auf `/intern#/incidents`, auch bei Verdacht. Maßgeblich ist, wann er bekannt wurde.
2. Eine Person kreuzt die erfüllten Merkmale an. Die Regel schlägt vor, ob der Vorfall schwerwiegend ist. Die Person entscheidet darüber und über das Risiko für Betroffene.
3. Die App zeigt nötige Meldungen mit Frist und Entwurf. Fehlende Angaben sind mit „[bitte ergänzen]“ markiert.
4. Die Person sendet die Meldung außerhalb der App und trägt Wortlaut, Zeitpunkt und Zeichen ein. **Die App sendet nichts an Behörden.**
5. Bei hohem Risiko oder Folgen für das Geld von Kunden entsteht je Kunde ein Schreiben.
6. Ist nichts mehr offen, schließt die Person den Vorfall mit Ursache und Vorbeugung.

## Einstufung

Schwerwiegend ist ein Vorfall, wenn ein böswilliger Zugriff gelang, oder wenn ein kritischer Dienst betroffen ist und mindestens zwei weitere Schwellen erreicht sind: Kunden, Ruf, Dauer, Ausbreitung, Daten, Kosten. Quelle sind Art. 1 bis 9 der Delegierten Verordnung (EU) 2024/1772.

## Fristen

| Pflicht | Frist | Vorschrift |
| --- | --- | --- |
| Einstufen | 24 Stunden ab Kenntnis, eigene Regel | Art. 18 DORA |
| Erstmeldung | 4 Stunden ab Einstufung, spätestens 24 Stunden ab Kenntnis. Bei späterer Einstufung 4 Stunden | Art. 19 DORA, Art. 5 VO (EU) 2025/301 |
| Zwischenmeldung | 72 Stunden nach der Erstmeldung | Art. 5 VO (EU) 2025/301 |
| Abschlussmeldung | Ein Monat nach der letzten Zwischenmeldung | Art. 5 VO (EU) 2025/301 |
| Herabstufung | Sofort, wenn eine Erstmeldung abgegeben ist | Art. 5 VO (EU) 2025/301 |
| Datenpanne | 72 Stunden ab Kenntnis bei einem Risiko | Art. 33 DSGVO |
| Schreiben an Kunden | Unverzüglich | Art. 34 DSGVO, Art. 19 Abs. 3 DORA |

Nach einem Drittel, zwei Dritteln und fünf Sechsteln jeder Frist hält der Lauf eine Erinnerung fest. Nach einer Pause entsteht nur die jeweils letzte. Eine verspätete Abgabe braucht einen Grund.

Ohne Schreiben geht es nur aus einem Grund nach Art. 34 Abs. 3 DSGVO. Sind finanzielle Interessen von Kunden bei einem schwerwiegenden Vorfall betroffen, gilt diese Ausnahme nicht.

## Automatischer Ablauf `incident-watch`

Der Server prüft stündlich. Scheitern in einer Stunde 30 Anmeldungen, entsteht ein Vorfall mit Anzahlen, ohne Benutzernamen. Solange er offen ist, entsteht kein zweiter. Danach zählen nur neue Versuche. Der Ablauf lässt sich wie jeder andere [anhalten](aufsicht-automatik.md), die Fristen laufen weiter.

## Umsetzung

| Ort | Inhalt |
| --- | --- |
| `backend/modules/incidents/` | Schwellen, Fristen, Entwürfe und Ableitung der Zustände |
| `backend/database/incident_store.py` | Transaktionen, Erkennung und Erinnerung |
| `incidents` und sieben Tabellen `incident_*` (v059) | Unveränderliche Einträge, nach dem Abschluss gesperrt |
| `customer_letters`, Art `incident` | Schreiben an Kunden |

Schnittstellen unter `/api/internal/incidents`: `GET` Liste, `POST` melden, `GET /{id}`, `POST /{id}/assessments`, `/measures`, `/submissions`, `/notices`, `/waiver`, `/closure`. Zeitpunkte aus Formularen sind deutsche Ortszeit, `JJJJ-MM-TTThh:mm`.

Beide Delegierten Verordnungen stehen seit Schritt 76 in der [Rechtsdatenbank](../recht/rechtsdatenbank.md).

## Grenzen

- Beschreibungen sollen keine Namen von Kunden enthalten. Die App weist darauf hin, prüft es aber nicht. Ein Löschlauf ändert diese Texte nicht.
- Fällt eine Frist auf ein Wochenende oder einen Feiertag, kann sie nach Art. 5 Abs. 4 VO (EU) 2025/301 länger sein. Die App zeigt den früheren Zeitpunkt.
- Mehrere kleine Vorfälle mit derselben Ursache können zusammen schwerwiegend sein. Die App nennt nur ihre Anzahl der letzten sechs Monate.
- Erkannt werden nur gescheiterte Anmeldungen. Ausfälle und ungewöhnliche Abrufe meldet eine Person.

**Übergangslösung:** Meldungen werden außerhalb der App gesendet. Zielsysteme sind das Meldeportal der BaFin und das Formular der Datenschutzaufsicht, Auslöser ist der echte Betrieb. Schnittstelle ist `incident_store.submit`, vorhandene Einträge bleiben gültig. Abnahme: Jede gesendete Meldung ist genau einmal mit Zeichen gespeichert, ein Fehler lässt die Frist offen.
