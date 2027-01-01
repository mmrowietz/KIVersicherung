# Abgleich der Zielbeschreibung mit dem Projekt

Stand 25. Dezember 2026. Die Zielbeschreibung stammt vom Nutzer, geprüft wurde gegen den Code. **Sie trifft teilweise zu.** Fehlendes steht hier als Anforderung mit Nummer. Die Umsetzung planen die Schritte 20 bis 26 im [Umsetzungsplan](../plaene/umsetzungsplan.md#block-h-kundenkontakt-und-streitfälle).

## Ergebnis je Aussage

| Aussage | Stand | Was gilt heute | Anforderung |
| --- | --- | --- | --- |
| Kunden können einen Vertrag abschließen | teilweise | Der Vertrag entsteht nach Regeln ohne Mitarbeitende, siehe [automatischer Abschluss](../vertrag/automatischer-abschluss.md). Unterlagen und Zustimmungen vor dem Antrag fehlen noch | A1 |
| Kunde und Vertrag stehen danach in der Datenbank | ja | Kein Vertrag ohne Kunden, vollständige Historie | |
| Eine Police wird erstellt | ja | Versicherungsschein als Text und PDF | |
| Rechnungen gehen rechtzeitig zur Hauptfälligkeit hinaus | teilweise | Sie entstehen 30 Tage vor dem neuen Versicherungsjahr. Das Portal zeigt sie, eine E-Mail weist darauf hin. Post und E-Mail sind simuliert | A7 (erfüllt) |
| Kunden sehen Police und Rechnungen im Portal | teilweise | Ja, sobald ein Admin ein Kundenkonto angelegt hat | A2 |
| Kunden können Änderungen beantragen | ja | Umzug, Familienstand und Kinder, Tarif, Zahlweise, Mandat. Zulässige Änderungen gelten sofort, ohne Antrag | |
| Ordentliche Kündigung | ja, mit Abweichung | Im Portal zu jedem Tag mit 14 Tagen Vorfrist | A4 |
| Außerordentliche Kündigung | ja | Im Portal nach einer Beitragserhöhung und [nach einem Schaden](../kunden/kundenkuendigung.md) | A3 (erfüllt) |
| Bedingungen stammen aus dem Produkt | ja | Versioniert je Produktversion im [Vorgangskatalog](vorgangskatalog.md) | |
| Bedingungen sind rechtlich geprüft | **nein** | Fristen des Versicherers sind an das Gesetz angepasst. Eine Übersicht legt die [Prüfaufträge](../recht/rechtsdatenbank.md#prüfaufträge) an, freigegebene Befunde fehlen | A4 |
| Antrag und Storno können widerrufen werden | ja | [Widerruf](../zahlung/widerruf-fristen.md) öffentlich und im Portal, [Rücknahme der eigenen Kündigung](../kunden/kundenkuendigung.md#rücknahme-der-eigenen-kündigung) im Portal, beides ohne Mitarbeitende | A5 (erfüllt) |
| Korrespondenz über das Portal | ja | [Postfach](postfach.md) in beide Richtungen mit Frist und zuständiger Person. Eilige Erklärungen [markiert eine Regel](post-mit-ki.md) | A6 (erfüllt) |
| Ausgehende Schreiben im Portal | ja | Jedes Kundendokument mit Weg und Tag der Zustellung | |
| Ausgehende Schreiben per E-Mail, Opt-out | ja | [Hinweis per E-Mail](email-hinweise.md) auf neue Post im Portal, abschaltbar. Die Schreiben selbst gehen nicht per E-Mail, der Versand ist simuliert | A7, A8 (erfüllt) |
| Kunden reichen Schäden ein | ja | Mit Teilschäden, Ergänzungen und [Dateien](dateianhaenge.md) | A9 (bis auf Einsprüche erfüllt) |
| KI prüft die Deckung und erstellt einen Bericht | teilweise | Die [Auswertung](../schaden/schadenauswertung.md) schlägt Merkmale und Deckung mit Textstelle vor, nur für erfundene Schäden. Noch kein Modell gemessen | A10 |
| Kunden erhalten die Entscheidung | ja | Schreiben je Entscheidung mit Begründung und Hinweis auf Einspruch, Schlichtung, Aufsicht und Gericht, Ergebnis im Portal | A11 (erfüllt) |
| Einsprüche werden aufgenommen und bewertet | ja | [Aufnahme](../schaden/einsprueche.md) über Portal und intern mit Frist, Zuständigkeit und Sperren. [Bewertung und Entscheidung](../schaden/einspruch-entscheidung.md) durch eine unbeteiligte Person mit Abhilfe und Antwort | A12, A13 (erfüllt) |

## Abweichungen der Beendigungsregeln vom Gesetz

Beim Abgleich mit den Vorschriften im Bestand aufgefallen. Das ist ein Hinweis von Claude und **keine juristische Prüfung**. Sie gehört zu Schritt 20. „Erledigt“ heißt: Die Regel ist geändert, nicht: rechtlich freigegeben.

| Regel heute | Vorschrift | Auffällig |
| --- | --- | --- |
| Kunde kündigt mit 14 Tagen zu jedem Tag, Versicherer mit 90 Tagen zum Jahresende (erledigt: Versicherer mit drei Monaten ab Zugang, die Regel für Kunden bleibt nach E15) | § 11 Abs. 2 bis 4 VVG | Kündigung zum Schluss der Versicherungsperiode, Frist für beide gleich und zwischen einem und drei Monaten. Eine günstigere Regel für Kunden kann zulässig sein (§ 18 VVG) |
| Nach einem Schaden kann nur der Versicherer kündigen, und nur nach einer Leistung | § 111 VVG | Das Recht steht beiden zu, auch nach einer Ablehnung zu Unrecht |
| Frist nach einem Schaden: 30 Tage (erledigt) | § 111 Abs. 2 VVG | Das Gesetz nennt einen Monat |
| Kündigung wegen Zahlungsverzugs bleibt nach späterer Zahlung bestehen, bis eine Person sie zurücknimmt (erledigt) | § 38 Abs. 3 VVG | Zahlung innerhalb eines Monats macht die Kündigung unwirksam |
| Letzte Mahnung kündigt nur eine Prüfung an (erledigt) | § 38 Abs. 1 VVG | Die Fristsetzung muss die Rechtsfolgen angeben, auch den Verlust des Schutzes |
| Widerruf bis 14 Tage nach Antragseingang (erledigt; ein Brief zählt weiter ab seiner Erfassung) | § 8 Abs. 1 und 2 VVG | Die Frist beginnt mit Vertragsschluss, nicht vor Zugang von Police, Bedingungen und Belehrung. Es genügt die rechtzeitige Absendung |
| Kein Widerruf im Internet (erledigt, die Bestätigung wird noch nicht per E-Mail versendet) | § 8 Abs. 1 VVG, § 356a BGB | Bei Abschluss im Internet ist eine gut sichtbare Widerrufsfunktion verlangt |
| Fristen zählen ab Dokumentdatum (für Schreiben des Versicherers erledigt: vier Tage bis zum angenommenen Zugang) | § 130 BGB | Empfangsbedürftige Erklärungen wirken erst mit Zugang |
| Nach Ablauf der letzten Mahnfrist prüft die Deckungsprüfung den Zahlungsverzug nicht | § 38 Abs. 2 VVG | Der Schutz kann entfallen. Die Mahnung weist jetzt darauf hin |
| Rücktritt bei Nichtzahlung der Erstprämie und bei [falschen Angaben](../vertrag/anzeigepflicht.md) ist umgesetzt. Folgen verletzter Pflichten im Schadenfall fehlen | §§ 19, 28, 37 VVG | Für § 28 VVG fachlich zu entscheiden, ob das Produkt diese Rechte nutzt |

## Anforderungen

| Nr. | Anforderung | Abnahme | Schritt |
| --- | --- | --- | --- |
| A1 | Der Abschluss läuft vollständig nach versionierten Regeln, ohne Mitarbeitende (Vorgabe vom 25. Dezember 2026) | Auch unklare Identität löst eine Regel, siehe [automatische Kundenvorgänge](../vertrag/automatische-kundenvorgaenge.md#abschluss). Jede Entscheidung nennt Regel und Version. Kein Antrag ergibt zwei Verträge. Umgesetzt | 21 |
| A2 | Neukunden erhalten ihren Portalzugang automatisch mit der Police, ohne Admin | Ein Schreiben mit einmaligem, befristetem Code, auch bei vergessenem Passwort. Kein Konto für eine falsche Person, umgesetzt, siehe [Portalzugang](../kunden/portalzugang.md) | 21 |
| A3 | Kunden können nach einem Schaden außerordentlich kündigen, im Portal | Gründe, Fristen und Zeitpunkte stammen aus der Produktversion. Das Portal zeigt nur zulässige Rechte und deren letzten Tag | 20 |
| A4 | Jede Beendigungsregel ist gegen die Rechtsdatenbank geprüft | Je Vorfall ein freigegebener Befund. Ändern sich Regel oder Vorschrift, gilt er als erneut zu prüfen. Eine Übersicht zeigt ungeprüfte Regeln | 20 |
| A5 | Kunden widerrufen Antrag und Vertrag im Internet, auch ohne Konto, und nehmen ihre eigene Kündigung im Portal zurück. Prüfung, Folgen und Erstattung laufen ohne Mitarbeitende | „Vertrag widerrufen“ ist während der Frist sichtbar. Eingang wird sofort bestätigt. Die Antwort verrät keine Kundendaten. Eine Kündigung des Versicherers können Kunden nicht zurücknehmen. Regeln unter [Widerruf](../vertrag/automatische-kundenvorgaenge.md#widerruf-von-antrag-und-vertrag) | 20 |
| A6 | Postfach im Portal für Nachrichten in beide Richtungen, bezogen auf Vertrag, Schaden, Rechnung oder ohne Bezug | Nachrichten sind unveränderlich und haben eine zuständige Person und Frist. Interne Notizen bleiben intern. Keine Nachricht bleibt unbemerkt liegen, umgesetzt, siehe [Postfach](postfach.md) | 21 |
| A7 | Hinweis per E-Mail, dass ein neues Schreiben im Portal liegt | Die E-Mail enthält keine Vertrags- oder Schadendaten. Fehlversuche fallen auf Portal und Post zurück. Lokal geht nichts hinaus, umgesetzt, siehe [E-Mail-Hinweise](email-hinweise.md) | 24 |
| A8 | Kunden schalten E-Mail im Portal ab | Wirkt ab dem nächsten Versuch und ist historisiert. Schreiben, deren Zugang nötig ist, gehen dann per Post, umgesetzt | 24 |
| A9 | Dateien zu Schäden, Nachrichten und Einsprüchen | Erlaubte Typen und Größe, Prüfung vor dem Öffnen, Prüfsumme, Teil von Auskunft und Löschung, für Schäden und Nachrichten umgesetzt, siehe [Dateianhänge](dateianhaenge.md) | 21 |
| A10 | KI schätzt je Teilschaden die Deckung ein und erstellt einen internen Bericht | Abnahmetests der [Schadenauswertung](../schaden/schadenauswertung.md#abnahme). Eine Person entscheidet. **Umgesetzt für erfundene Schäden** | 26 |
| A11 | Belastende Schreiben nennen Einspruch, Schlichtung, Aufsicht und Rechtsweg | Text je Entscheidungsart versioniert. Ein Test verhindert ein belastendes Schreiben ohne Hinweis | 22 |
| A12 | Einsprüche gegen Schaden- und Vertragsentscheidungen aufnehmen | Siehe [Plan für Einsprüche und Rechtsstreitigkeiten](../schaden/einsprueche-rechtsstreitigkeiten.md) | 22 |
| A13 | Einsprüche bewerten, entscheiden und die Folgen ausführen | Umgesetzt, siehe [Einsprüche entscheiden](../schaden/einspruch-entscheidung.md) | 23 |
| A14 | Schlichtung, Aufsichtsbeschwerde und Gerichtsverfahren führen | [Verfahren gegen uns](../schaden/verfahren.md), [Abwehr für Kunden](../schaden/abwehr-fuer-kunden.md) und [eigene Klagen](../schaden/eigene-klagen.md) umgesetzt | 25 |
