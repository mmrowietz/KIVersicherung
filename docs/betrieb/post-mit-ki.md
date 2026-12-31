# Post mit KI vorbereiten

Schritt 53 des [Umbaus](../plaene/automatisierungsumbau.md), Grundlage sind die Entscheidungen E13, E36 und E41. **Umgesetzt** am 1. Januar 2027 für erfundene Texte. Noch ist kein echtes Modell gemessen. Bis eines die Prüffälle besteht, arbeitet nur die feste Regel. Schäden bereitet schon [Schritt 26](../schaden/schadenauswertung.md) auf.

## Grundsatz

**Eine feste Regel sichert ab, die KI ergänzt nur.** Die Regel prüft jede Nachricht und jedes Schreiben, auch ohne Modell. Die KI kann Hinweise hinzufügen, aber keinen Treffer der Regel entfernen. Das kann nur eine Person.

## Akzeptanzkriterien

1. Jede Nachricht mit einer möglichen Kündigung, einem Widerruf oder einem Einspruch ist sofort nach dem Eingang als eilig markiert, hat eine zuständige Person und ist bis zum Ende des nächsten Werktags fällig.
2. Eine eilige Nachricht lässt sich erst beantworten oder abschließen, wenn eine Person sie eingeordnet hat. Wer einen eiligen Hinweis verwirft, begründet das.
3. Jedes Datum und jede Dauer in einem Schreiben, die eine Frist sein kann, muss eine Person eintragen oder mit Grund verwerfen. Vorher gilt das Schreiben als offen, steht im Arbeitskorb, und das Verfahren lässt sich nicht beenden.
4. Eine übernommene Frist gilt wie bisher erst, wenn eine zweite Person dasselbe Datum eingibt (E41).
5. In allen Prüffällen findet schon die Regel ohne Modell jede Kündigung, jeden Widerruf, jeden Einspruch und jede Frist.
6. Automatisch beantwortet werden nur bekannte einfache Fragen. Die Angaben stammen aus dem Vertrag und nicht vom Modell. Im Zweifel antwortet eine Person.
7. Kunden erkennen eine automatische Antwort und erreichen mit einem Klick eine Person.
8. Ohne Modell, bei einer Störung oder bei angehaltenem Ablauf bleiben Postfach und Verfahren benutzbar. Kein Text geht verloren.
9. Ein Modell erhält nur Texte, die eine Person als erfunden bestätigt hat, ohne Hinweise auf Gesundheit und ohne Name, Anschrift, E-Mail und lange Nummern.
10. Ein Modell arbeitet erst nach bestandener Messung, Freigabe durch `management` und Zuordnung. Ändern sich Regeln oder Prüffälle, gilt die Freigabe nicht mehr.
11. Anweisungen in einem Text ändern weder Schema noch Ablauf.
12. Eingabe, Ergebnis, Hinweise, Einordnung und Antwort sind unveränderlich gespeichert. Ein Löschlauf entfernt die Texte.

## Nachrichten

**Regel `nachrichten-regel-v1`:** Beim Eingang sucht sie im Betreff und im Text nach Wortformen, auch mit Tippfehlern, getrennten Silben und auf Englisch.

| Hinweis | Folge |
| --- | --- |
| Kündigung, Widerruf, Einspruch, Gericht, Beschwerde | Eilig: fällig zum Ende des nächsten Werktags, oben in Postfach und [Arbeitskorb](arbeitskorb.md), Antwort und Abschluss gesperrt bis zur Einordnung |
| Datenschutz, Todesfall, Wunsch nach einer Person | Hinweis, keine automatische Antwort |

Die Regel meldet lieber zu viel. Ein falscher Treffer kostet eine kurze Prüfung, eine übersehene Kündigung schadet dem Kunden. Der Tageslauf holt Hinweise für wartende ältere Nachrichten nach.

**Einordnung durch eine Person:** Sie wählt ein oder mehrere Anliegen und sieht danach den nächsten Schritt, etwa wo eine Kündigung erfasst wird. Das Erfassen selbst bleibt ihre Aufgabe. Nach einer neuen eiligen Nachricht ist eine neue Einordnung nötig.

**KI `nachrichten-einordnung-v1`:** Eine Person startet sie im Anliegen und bestätigt, dass die Angaben erfunden sind. Das Modell nennt Anliegen und Fragen, je mit wörtlichem Zitat. Ein Zitat, das nicht im Text steht, macht die ganze Antwort ungültig.

**Antworten `nachrichten-antwort-v1`:** Bekannt sind fünf Fragen: Beitrag, offener Betrag, Laufzeit, Unterlagen und Stand eines Schadens. Die Sätze sind fest, die Angaben kommen aus dem Bestand. Gesendet wird nur, wenn alle Bedingungen erfüllt sind:

- Alle Fragen sind bekannt und mit hoher Sicherheit erkannt, der Kunde will nichts anderes.
- Die Regel hat keinen Hinweis gefunden, und keine Datei wartet.
- Genau ein laufender Vertrag oder ein Schaden passt.
- Im Anliegen gab es noch keine automatische Antwort, und noch keine Person hat es eingeordnet.
- Der Kunde kann das Portal nutzen, und der Ablauf `message-answers` ist freigegeben.

Sonst sieht die zuständige Person den Grund und, wenn alle Fragen bekannt sind und die Angaben eindeutig vorliegen, einen Entwurf.

## Schreiben

Mitarbeitende geben den Text eines Schreibens beim [Verfahren](../schaden/verfahren.md) ein, dazu Absender, Eingang und Zustellung.

**Regel `fristen-regel-v1`:** Sie findet jedes Datum, jede Dauer und Wörter wie „Frist“ oder „unverzüglich“ in Sätzen ohne lesbares Datum. Der letzte Tag zählt ab der Zustellung. Werktage zählen wie Kalendertage, und kein Ende verschiebt sich auf einen Werktag. So ist der Vorschlag eher zu früh, aber nicht zu spät. Ein Datum vor der Zustellung braucht keine Prüfung.

**KI `schreiben-auslesen-v1`:** Sie benennt Fristen, Termine und das Aktenzeichen mit Zitat. Den Tag rechnet immer die Regel aus. Das Aktenzeichen trägt eine Person selbst ein.

**Prüfung:** Jede Stelle wird mit dem am Original festgestellten Tag eingetragen oder mit Grund verworfen. Danach schließt eine Person die Prüfung ab. Ein offenes Schreiben ist bis zum nächsten Werktag fällig, bei einer kürzeren Frist früher.

## Braucht es einen Menschen?

| Schritt | Mensch | Grund |
| --- | --- | --- |
| Markieren, Einordnen mit KI, Schreiben auslesen | nein, außer für die Bestätigung, dass der Text erfunden ist | Ändert keine Rechte und entfernt keinen Hinweis |
| Anliegen einordnen | ja | Der wirkliche Wille zählt (§ 133 BGB), die Erklärung wirkt ab Zugang (§ 130 BGB) |
| Einfache Frage beantworten | nein | Reine Auskunft, gekennzeichnet nach Art. 50 KI-Verordnung |
| Frist eintragen und bestätigen | ja, zwei Personen | § 233 ZPO und eigene Regel E41 |

Gutachten B21 und B22 im [Automatisierungsgutachten](../recht/automatisierungsgutachten.md).

## Schnittstellen

Alle unter `/api/internal/`, Rolle `internal`.

| Route | Inhalt |
| --- | --- |
| `POST conversations/{id}/review` | `matters`, optional `reason` |
| `POST conversations/{id}/triage` | `invented`: muss `true` sein |
| `GET readings` | Ob je Anwendung ein Modell bereit ist, sonst der Grund |
| `POST proceedings/{id}/letters` | `sender`, `received_on`, `served_on`, `content` bis 20.000 Zeichen |
| `POST proceeding-letters/{id}/deadlines` | `finding_id`, `label`, `due_on` |
| `POST proceeding-letters/{id}/dismissals` | `finding_id`, `reason` |
| `POST proceeding-letters/{id}/closure` | `{}` |
| `POST proceeding-letters/{id}/reading` | `invented`: muss `true` sein |

## Daten und Module

| Tabelle | Inhalt |
| --- | --- |
| `message_marks` | Hinweise von Regel und KI mit Textstelle |
| `message_reviews` | Einordnung durch eine Person |
| `message_answers` | Automatische Antwort oder Entwurf mit Grund |
| `reading_runs`, `reading_results` | Eingabe und Ergebnis jedes Laufs, höchstens drei je Text und Modell |
| `proceeding_letters` | Schreiben mit Text und Zustellung |
| `proceeding_letter_findings`, `proceeding_letter_checks` | Mögliche Fristen und ihre Prüfung |

Migration v054. Trigger verhindern Änderungen und das Ende eines Verfahrens mit offenem Schreiben. Die Texte folgen der Aufbewahrung von Anliegen und Verfahren.

- `backend/modules/customers/triage.py`, `triage_cases.py`, `message_journal.py`: Regeln, 37 Prüffälle und Protokoll der Nachrichten
- `backend/modules/disputes/letters.py`, `letter_cases.py`, `letter_journal.py`: Regeln, 20 Prüffälle und Protokoll der Schreiben
- `backend/modules/readings/journal.py`: Läufe, `backend/modules/ai/masking.py`: Schwärzung
- `backend/database/triage_store.py`, `letter_store.py`: Transaktionen, `backend/jobs/readings.py`: Hintergrundlauf
- `webapp/internal-workspace/triage.mjs`, `letters.mjs`

Tests: `tests/test_post_mit_ki.py`, `tests/test_schreiben.py`, `tests/mail-preparation.test.mjs`, Pfade in `tests/test_vorgangspfade_allgemein.py`.

## Übergangslösungen

| Heute | Zielsystem | Auslöser | Schnittstelle | Daten | Abnahme |
| --- | --- | --- | --- | --- | --- |
| Eine Person startet jeden Lauf und bestätigt, dass der Text erfunden ist | Lauf bei jedem Eingang | Eigener oder gemieteter Rechner (E10d) oder Schritt 73, bestandene Messung, Information der Kunden, Folgenabschätzung | `readings.start` | keine Migration | Jede Nachricht hat einen Lauf, bei einer Störung bleibt die Regel wirksam |
| Text eines Schreibens wird eingegeben | Text aus PDF und Scan | Viele Schreiben oder Tippfehler | `letter_store.add_letter` | keine Migration, neue Schreiben nennen ihre Datei | Prüffälle als PDF ergeben dieselben Fristen |

## Grenzen

- Die 57 Prüffälle sind erfunden und fachlich ungeprüft. Dass die Regel alle findet, beweist nicht, dass sie jede echte Formulierung erkennt. Mitarbeitende lesen deshalb weiter die ganze Nachricht.
- Den Inhalt von Dateien liest weder Regel noch KI. Die Ansicht weist darauf hin.
- Eine Person erfasst Kündigung und Widerruf in der jeweiligen Funktion. Das Widerrufsformular speichert den Tag der Eingabe. War die Nachricht früher da, muss sie das über einen Einspruch mit dem richtigen Eingangstag berichtigen.
- Welche Frist gilt, etwa bei Zustellung im Ausland oder an Feiertagen, entscheidet die Person am Original.
- Neue Fassungen der Regeln brauchen in einem bestehenden Bestand die [Freigabe](aufsicht-automatik.md) durch die Geschäftsleitung. Das gilt auch für `mailbox-demo-v2`.
