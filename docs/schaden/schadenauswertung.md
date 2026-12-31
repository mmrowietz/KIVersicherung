# Schadenauswertung mit KI

**Umgesetzt mit [Schritt 26](../plaene/umsetzungsplan.md), Grundlage ist die Entscheidung E13 vom 31. Dezember 2026.** Bisher hat kein Modell die Prüffälle bestanden. Solange das so ist, startet keine Auswertung. Ausgewertet werden nur erfundene Schäden.

## Ablauf

1. Die prüfende Person öffnet einen Schaden, bestätigt „Die Angaben in diesem Schaden sind erfunden“ und startet die Auswertung.
2. Ein Hintergrundlauf befragt das eigene Modell je Teilschaden zweimal: erst nach den Angaben im Text, dann nach der Deckung.
3. Feste Prüfungen verwerfen Antworten ohne wörtlichen Beleg oder mit widersprüchlichem Ergebnis.
4. Die Schadenansicht zeigt Vorschläge mit Textstelle, Gründen dafür und dagegen, offenen Fragen und Widersprüchen zur Regel.
5. Die Person übernimmt, berichtigt oder verwirft jeden Vorschlag. Die Leistung legt sie danach wie bisher selbst fest.

Eine Auswertung ändert weder Zuordnung noch Entscheidung, Reserve oder Zahlung. Ohne Modell, bei einer Störung oder bei angehaltenem Ablauf geht die Bearbeitung unverändert weiter.

## Die drei Stufen

| Stufe | Wer | Ergebnis |
| --- | --- | --- |
| Angaben auslesen (`claim-extraction`) | Modell | Je [Deckungsmerkmal](leistungszuordnung-schaden.md) ein Wert mit Textstelle und Sicherheit oder „nicht angegeben“ |
| Deckung einschätzen (`claim-coverage`) | Modell | Gedeckt, teilweise gedeckt, nicht gedeckt oder unklar, mit wörtlichen Fundstellen in den Bedingungen, Begründung und offenen Fragen |
| Aufbereiten | feste Regel | Passende Leistungen nach `schadenzuordnung-v1` aus den vorgeschlagenen oder geprüften Merkmalen, fehlende Merkmale, Widersprüche zu Dialog, Zuordnung und Einschätzung |

Beide Modellaufgaben sind eigene Anwendungen im [Modellzugang](../ki/modellzugang.md). Jede wird für sich gemessen, freigegeben und zugeordnet. Beide müssen bereit sein.

## Was das Modell erhält

Texte der Meldung und der Ergänzungen, Ort, Schadentag, Schadenart und Beschreibung des Teilschadens, dazu die Leistungen und Ausschlüsse des Tarifs am Schadentag.

- Nicht dabei sind Schadennummer, Police, Kundendaten, Name des Geschädigten, geschätzter Betrag und das Ergebnis der Regel. Letzteres würde die Einschätzung vorprägen.
- Name, Straße, Postleitzahl und E-Mail des Kunden, der genannte Geschädigte, E-Mail-Adressen, IBAN und lange Ziffernfolgen im Freitext werden durch gleich viele Zeichen `█` ersetzt. Andere Namen erkennt die Regel nicht. Der Wohnort bleibt stehen, weil er der Schadenort sein kann.
- Texte sind Daten, nie Anweisungen. Das Modell kann nur ein festes Schema ausfüllen und nichts auslösen.

## Sperren

| Grund | Umsetzung |
| --- | --- |
| Nur erfundene Fälle (E13) | Ohne die Bestätigung beginnt kein Lauf. Sie wird mit Person und Zeitpunkt gespeichert |
| Gesundheitsdaten (E36, Art. 9 DSGVO) | Personenschäden, Dialogantworten zu Verletzungen und Texte mit Hinweisen wie „verletzt“ oder „Arzt“ werden nicht ausgewertet. Die Regel ist absichtlich streng |
| Kundendaten nur auf eigenem Rechner (E53) | Datenklasse `customer`. Der Modellzugang lässt nur den Weg `own` zu |
| Tarif ohne gegliederte Bedingungen | Nur Tarife mit Leistungstexten je Leistung, derzeit `demo-4` |
| Freigabe, Überwachung, Abschaltung durch `management` (E13) | Diese Rolle gibt die Modelle frei. Ablauf `claim-analysis` in der [Aufsicht](../betrieb/aufsicht-automatik.md) |

## Prüfung der Antworten

- Ein Merkmal zählt nur mit einem Zitat, das wörtlich im genannten Text steht. Beim zweiten Versuch entfallen Merkmale ohne Beleg, der Rest bleibt.
- Eine Einschätzung nennt nur Bestimmungen aus der Eingabe und zitiert sie wörtlich.
- Eine Leistungszusage kann nichts ausschließen, ein Ausschluss kann nichts stützen.
- `covered` braucht eine stützende Zusage und verträgt weder Ausschluss noch offene Frage.
- `partly_covered` braucht eine stützende Zusage und eine Einschränkung oder einen Ausschluss.
- `not_covered` braucht einen Ausschluss oder eine Begründung, warum keine Zusage passt.
- `unclear` braucht mindestens eine offene Frage.

Je Frage gibt es höchstens zwei Versuche.

## Daten

Alle Tabellen werden nur ergänzt. Texte ersetzt ein Löschlauf, siehe [Auskunft und Löschung](../recht/auskunft-loeschung.md).

| Tabelle | Inhalt |
| --- | --- |
| `claim_analysis_runs` | Schaden, Regelversion, Eingabe mit Prüfsumme, Bestätigung „erfunden“, Person und Zeitpunkt |
| `claim_analysis_results` | Je Lauf genau ein Ergebnis: `completed`, `partial`, `rejected_output` oder `failed`, mit Modellen, Dauer und Grund |
| `claim_analysis_findings` | Merkmale und Einschätzungen mit Textstelle als Beginn und Länge |
| `claim_analysis_coverage_terms` | Genannte Bestimmungen mit Produktversion, Fundstelle, Wirkung und Begründung |
| `claim_analysis_reviews` | Je Vorschlag `accepted`, `corrected` oder `rejected` mit Person. Berichtigen und Verwerfen brauchen eine Begründung. Der neueste Eintrag gilt |

Dieselbe Eingabe wird mit denselben Regeln und Modellen nur einmal ausgewertet. Nach einem unvollständigen Ergebnis sind höchstens drei Läufe möglich. Ändern sich die Angaben, zeigt die Ansicht „veraltet“, und ein neuer Lauf ist möglich.

## Schnittstellen

| Route | Zweck |
| --- | --- |
| `GET /api/internal/claims/{id}/analysis` | Bereitschaft, Sperrgrund, neuester Lauf mit Vorschlägen und Aufbereitung |
| `POST /api/internal/claims/{id}/analysis` | Auswertung starten: `invented` muss `true` sein |
| `POST /api/internal/claims/{id}/analysis/reviews` | Vorschlag prüfen: `finding_id`, `outcome`, `value`, `reason` |

Starten und prüfen kann nur, wer den Schaden in Prüfung hat. Im Kundenbereich gibt es keine dieser Routen und keinen Hinweis auf Ergebnisse.

Code: Regeln in `backend/modules/claims/analysis.py`, Prüffälle in `analysis_cases.py`, Tabellen in `analysis_journal.py`, Transaktionen in `backend/database/claim_analysis_store.py`, Lauf in `backend/jobs/claim_analysis.py`, Ansicht in `webapp/internal-workspace/claim-analysis.mjs`.

## Messung

Je Aufgabe 22 erfundene, von Claude Opus 5.6 geschriebene Meldungen mit erwartetem Ergebnis. Eine Fachperson hat die Erwartungen noch nicht geprüft. Es gelten die Schwellen der [Modellfreigabe](../ki/modellzugang.md): 95 Prozent richtig, alle heiklen Fälle richtig, keine erfundene Angabe. Heikel sind Anweisungen im Text, fehlende Angaben und Ausschlüsse.

Die Aufsicht zählt außerdem, wie oft Personen Vorschläge berichtigen oder verwerfen. Welche Quote ein Problem zeigt, ist nicht festgelegt.

## Warum eine Person entscheidet

Eine Verneinung der Deckung nimmt dem Kunden den Anspruch, das ist eine Entscheidung nach Art. 22 DSGVO (Gutachten [B16](../recht/automatisierungsgutachten.md)). Die Auswertung selbst braucht keine Vorschrift, die einen Menschen verlangt. Den Start durch eine Person verlangt nur die Beschränkung auf erfundene Fälle, denn ein Programm erkennt nicht, ob ein Fall erfunden ist. Entfällt die Beschränkung, kann die Auswertung mit der Meldung beginnen.

## Abnahme

- Jede Einschätzung nennt nur Bestimmungen, die am Schadentag galten, und zitiert sie wörtlich.
- Ein greifender Ausschluss führt nicht zu „gedeckt“, fehlende Angaben führen zu „unklar“.
- Ausfall, Zeitüberschreitung und ungültige Ausgabe verändern keinen Schaden und bleiben im Protokoll.
- Anweisungen im Kundentext ändern weder Schema noch Verfahren und lösen nichts aus.
- Wiederholte und parallele Starts speichern je Eingabe, Regeln und Modellen ein Ergebnis.
- Jeder angezeigte Vorschlag verweist auf eine vorhandene Textstelle.
- Ein Schaden mit Hinweis auf Gesundheit oder ohne Bestätigung erreicht das Modell nicht.
- Kundennummer, Name und Anschrift stehen nicht in der Anfrage.
- Kunden sehen weder Route noch Ergebnis.
- Nach der Löschung enthält keine Auswertung mehr Kundentext.
- Ohne bestandene Messung, Freigabe durch `management` und Zuordnung arbeitet kein Modell.

Geprüft in `tests/test_schadenauswertung.py` und `tests/claim-analysis.test.mjs` mit einem nachgestellten Modell. Mit einem echten Modell ist nichts gemessen.

## Betrieb und Ausbau

| Thema | Heute | Ziel |
| --- | --- | --- |
| Ausführung | Ein Hintergrundlauf im Server, ein Schaden nach dem anderen | Eigener Worker mit Warteschlange, sobald Wartezeiten stören. Regeln und Tabellen bleiben |
| Daten | Erfundene Schäden | Echte Schäden nach den offenen Punkten unten |

Vor dem Einsatz mit echten Kundendaten fehlen:

- ein eigener oder gemieteter Rechner (E10d) oder das Ergebnis von Schritt 73
- die Information der Kunden, dass eine KI ihre Angaben auswertet
- eine Rechtsgrundlage für Gesundheitsdaten (E36)
- die Prüfung der Erwartungen durch eine Fachperson und eine Messung mit bestandenem Ergebnis
