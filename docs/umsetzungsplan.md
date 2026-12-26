# Umsetzungsplan

Stand 24. Dezember 2026, Grundlage ist `main` nach Pull Request 5. **Status: freigegeben.** Die Vorschläge E1 bis E9 gelten. E10 bis E14 sind ganz oder teilweise offen. Schritt 20 ist seit dem 25. Dezember 2026 freigegeben, samt E15 und E20, ebenso Schritt 21 samt E19 und die Schritte 22 und 23 samt E17, Schritt 24 samt E16 und Schritt 25 samt E18. Schritt 26 ist ein Entwurf vom selben Tag und noch nicht freigegeben.

## Arbeitsweise

- Jeder Schritt erhält einen eigenen Feature-Branch und Pull Request. Der nächste Schritt beginnt nach dem Merge.
- Geplante, noch nicht freigegebene Änderungen sammelt die [Änderungsplanung](aenderungsplanung.md). Reihenfolge und Abnahme der Schritte ab 27 schlägt [Bewertung und Umsetzung](umsetzung-aenderungen.md) vor. Die Schritte 27 bis 29 sind umgesetzt, die übrigen sind nicht freigegeben.
- Zu jedem Schritt gehören Tests, Datenbankspezifikation, Dokumentation und Wissensdatei. Neue Tabellen kommen über eine neue Migration.
- Geschäftsvorfälle und ihre Folgen werden zentral im [Vorgangskatalog](vorgangskatalog.md) je Sparte und Produktversion definiert (Vorgabe vom 24. Dezember 2026). Das betrifft besonders die Schritte 7, 8, 10, 11, 12 und 13. Bestehende Abläufe wechseln in den Katalog, sobald ein Schritt sie berührt.
- Für alle Schritte gelten die bestehenden Regeln: kein Vertrag ohne Kunden, vollständige Historie, Vertragsstand und Folgen in einer Transaktion.
- Fristen, Gebühren und Texte bleiben fiktive, versionierte Produktregeln. Vor einem echten Betrieb sind sie fachlich und rechtlich zu prüfen.
- Umfang: **S** ein Modul, **M** mehrere Module, **L** neuer Fachbereich oder Umbau.

## Reihenfolge

| Nr. | Schritt | Umfang | Braucht | Entscheidung |
| --- | --- | --- | --- | --- |
| 1 | Folgerechnung und Tageslauf (umgesetzt, siehe [Tageslauf](tageslauf.md)) | M | – | E1 |
| 2 | Zahlungen und offene Posten (umgesetzt, siehe [Zahlungen](zahlungen.md)) | M | – | – |
| 3 | Mahnung (umgesetzt, siehe [Mahnung](mahnung.md)) | M | 1, 2 | E2 |
| 4 | Kündigung durch den Versicherer (umgesetzt, siehe [Versichererkündigung](versichererkuendigung.md)) | M | 3 | E2 |
| 5 | Geburtsdatum am Kunden (umgesetzt, siehe [Kundenidentität](kundenidentitaet.md)) | M | – | E3 |
| 6 | Zahlweise und Bankverbindung (umgesetzt, siehe [Zahlweise und Mandat](zahlweise-mandat.md)) | M | 1, 2 | E4 |
| 7 | Versicherungsnehmerwechsel (umgesetzt, siehe [Beschreibung](versicherungsnehmerwechsel.md)) | L | 2, 5 | E5 |
| 8 | Todesfall (umgesetzt, siehe [Beschreibung](todesfall.md)) | M | 3, 7 | E5 |
| 9 | Auskunft, Sperrung und Löschung (umgesetzt, siehe [Beschreibung](auskunft-loeschung.md)) | L | 2, 5, 6 | E6 |
| 10 | Vertragsverlängerung (umgesetzt, siehe [Beschreibung](vertragsverlaengerung.md)) | M | 1 | E1 |
| 11 | Tarifwechsel (umgesetzt, siehe [Beschreibung](tarifwechsel.md)) | M | – | E7 |
| 12 | Beitragsanpassung im Bestand (umgesetzt, siehe [Beschreibung](beitragsanpassung.md)) | L | 1, 11 | E7 |
| 13 | Schadenbearbeitung (umgesetzt, siehe [Schadenmeldung](schadenmeldung.md), [Schadenentscheidung](schadenentscheidung.md), [Schadenreserven](schadenreserven.md) und [Schadenzahlung](schadenzahlung.md)) | L | 2 | E8, E13 |
| 14 | Dokumente als PDF, Versand, Versicherungsteuer (umgesetzt, siehe [PDF](dokumente-pdf.md) und [Versand](dokumentenversand.md)) | L | – | E9 |
| 15 | Bearbeitung offener Automatisierungsentscheidungen (umgesetzt, siehe [Prüfliste](automatisierung.md)) | S | – | – |
| 16 | Aufsichtsbericht | M | 2, 13 | E10 |
| 17 | Rechtsquellen und Prüfagent | L | – | E10 |
| 18 | Weitere Produkte und Angebote | L | 11 | E11 |
| 19 | Zielarchitektur und öffentlicher Betrieb | L | – | E12 |
| 20 | Kündigungs- und Widerrufsrechte prüfen und berichtigen, Widerruf automatisch (Teile „Regeln“ und „Widerruf“ umgesetzt) | L | 17 | E15, E20 |
| 21 | Automatischer Abschluss und Portalzugang, Postfach, Dateien (umgesetzt) | L | 20 | E19 |
| 22 | Einsprüche aufnehmen (umgesetzt) | L | 21 | E17 |
| 23 | Einsprüche bewerten und entscheiden (umgesetzt) | L | 20, 22 | E17 |
| 24 | E-Mail-Hinweise mit Opt-out (umgesetzt) | M | 21 | E16 |
| 25 | Schlichtung, Aufsicht und Gericht (umgesetzt) | L | 23 | E18 |
| 26 | Schadenauswertung mit KI (Entwurf) | L | 17 | E13 |

## Block A: Beitrag und Zahlung

### 1. Folgerechnung und Tageslauf

Ein täglicher Lauf (`python3 -m backend.jobs`) erstellt die Rechnung für das nächste Versicherungsjahr. Er ist die Grundlage für alle späteren zeitgesteuerten Abläufe.

- Für jeden aktiven Vertrag entsteht je Versicherungsjahr genau eine Rechnung, auch bei wiederholtem oder parallelem Lauf.
- Verpasste Läufe werden nachgeholt. Gekündigte, widerrufene und abgelaufene Verträge erhalten keine Rechnung über ihr Ende hinaus.
- Der Beitrag folgt dem Vertragsstand des Zeitraums. Spätere Änderungen gleicht die vorhandene Abrechnung je Zeitraum aus.
- Jeder Lauf wird mit Zeitpunkt, Regelversion, Anzahl und Fehlern protokolliert. Ein Fehler bei einem Vertrag stoppt die übrigen nicht.

### 2. Zahlungen und offene Posten

Zahlungseingänge werden manuell erfasst und Rechnungen zugeordnet. Es gibt keine Bankanbindung.

- Der offene Betrag je Vertrag ist jederzeit aus Rechnungen und Zahlungen ableitbar.
- Teil-, Über- und Fehlzahlungen, Rücklastschrift und Auszahlung eines Guthabens sind möglich. Korrekturen sind Gegenbuchungen.
- Kunden sehen nur ihre eigenen Zahlungsstände.

### 3. Mahnung

- Der Tageslauf erkennt überfällige Posten und erzeugt je Stufe genau ein Mahndokument.
- Fristen und Stufen stehen in einer versionierten Regel. Eine Zahlung beendet das Verfahren.
- Eine Mahnsperre mit Begründung ist möglich.

### 4. Kündigung durch den Versicherer

- Eigene Gründe und Fristen, getrennt von der Kundenkündigung. Kunden können diesen Weg nicht aufrufen.
- Zahlungsverzug ist nur nach abgeschlossener Mahnung zulässig. Der Tageslauf schlägt vor, ein Mensch entscheidet.
- Gutschrift und Bestätigung nutzen den vorhandenen Ablauf. Der Grund „nach Schaden“ kam mit Schritt 13 hinzu.

## Block B: Kundendaten

### 5. Geburtsdatum am Kunden

- Das Geburtsdatum wird Teil der Kundenversion und bei neuen Anträgen übernommen. Fehlende Altwerte bleiben als fehlend erkennbar.
- Eine Berichtigung verlangt eine Begründung und berechnet betroffene Verträge neu, mit Nachtrag und Beitragsausgleich.
- Die Identitätsprüfung nutzt das Merkmal. Ein abweichendes Geburtsdatum verhindert eine automatische Zuordnung.

### 6. Zahlweise und Bankverbindung

- Jährliche oder unterjährige Zahlung mit versionierter Zuschlagsregel. Die Summe der Raten entspricht auf den Cent dem Zeitraumsbeitrag.
- Mandat erteilen, ändern und widerrufen wird historisiert. Die IBAN wird geprüft und in Listen, Logs und Datenbankansicht maskiert.
- Tests nutzen nur Beispiel-IBANs. Es findet kein Lastschrifteinzug statt.

### 7. Versicherungsnehmerwechsel

Schließt die geplante `policy-customer-assignment` ab. Heute steht der Kunde ohne eigene Historie am Vertrag, das ist zuerst zu ändern.

- Der Vertrag hat zu jedem Zeitpunkt genau einen vorhandenen Kunden. Frühere Zuordnungen bleiben abfragbar.
- Vertragsgrenze des neuen Kunden, Tarifmerkmale und Annahmeregeln werden geprüft.
- Der bisherige Kunde sieht nur Unterlagen seiner Zeit, der neue nur die ab dem Wechsel.
- Beide erhalten ein Dokument. Offene Posten bleiben beim bisherigen Kunden, sofern E5 nichts anderes festlegt.

### 8. Todesfall

- Die Folgen stehen je Sparte und Produkt im [Vorgangskatalog](vorgangskatalog.md), der Entwurf für die Privathaftpflicht ist dort angelegt.
- Meldung mit Datum und Ansprechpartner, danach Beendigung oder Übertragung nach Schritt 7.
- Der Kunde bleibt als Datensatz erhalten. Sein Portalzugang wird gesperrt, laufende Mahnungen werden angehalten.
- Eine irrtümliche Meldung ist rücknehmbar.

### 9. Auskunft, Sperrung und Löschung

Setzt das frühere Löschkonzept um. Der geltende Stand steht unter [Auskunft, Sperrung und Löschung](auskunft-loeschung.md).

- Auskunft liefert alle Daten eines Kunden einschließlich zusammengeführter Datensätze, ohne Daten Dritter.
- Bei laufender Aufbewahrungsfrist wird die Verarbeitung eingeschränkt statt gelöscht.
- Ein Löschlauf zeigt zuerst eine Vorschau und braucht eine Freigabe. Er erfasst auch JSON-Kopien, Ereignisse, Dokumente und Sicherungen.
- Danach ist kein Personenbezug auffindbar, Zeitintervalle und Beträge bleiben gültig.

## Block C: Vertrag und Produkt

### 10. Vertragsverlängerung

- Befristete Verträge werden nach Produktregel verlängert oder laufen aus. Der Tageslauf bereitet dies rechtzeitig vor.
- Vertragsgrenze und Konditionen werden erneut geprüft. Neuer Zeitraum, Rechnung und Mitteilung entstehen gemeinsam.

### 11. Tarifwechsel

- Ein Vertrag wechselt zu einem Datum auf eine andere, für den Wechsel zugelassene Produktversion.
- Vor der Bestätigung sind alter und neuer Beitrag sowie Leistungsunterschiede sichtbar.
- Annahmeregeln der neuen Version gelten. Die frühere Version bleibt für vergangene Zeiträume maßgeblich.

### 12. Beitragsanpassung im Bestand

- Eine freigegebene Anpassung gilt für einen festgelegten Bestand ab einem Stichtag. Eine Vorschau zeigt Anzahl und Beitragswirkung.
- Jeder betroffene Kunde erhält eine Mitteilung und ein befristetes Sonderkündigungsrecht.
- Der Lauf ist wiederholbar, ohne Verträge doppelt anzupassen.

## Block D: Schaden

### 13. Schadenbearbeitung

Umsetzung in drei Pull Requests: Meldung und Vertragszuordnung (umgesetzt), Prüfung und Entscheidung (umgesetzt), Zahlung mit dem Kündigungsgrund „nach Schaden“ (umgesetzt).

- Der Vertragsstand zum Schadentag bestimmt die Deckung. Ohne Schutz am Schadentag ist keine Leistung möglich.
- Ein Schaden besteht aus einem oder mehreren Teilschäden. Deckung, Entscheidung und Zahlung beziehen sich auf den Teilschaden (Vorgabe vom 24. Dezember 2026).
- Entscheidungen sind begründet und historisiert. Leistungsgrenzen des Produkts werden eingehalten.
- Für jeden Teilschaden wird eine Reserve gebildet, vorerst pauschal je Schadenart nach Sparte und Produkt, siehe [Schadenreserven](schadenreserven.md). Später sollen statistische Modelle folgen (Vorgabe vom 24. Dezember 2026, Entscheidung E14).
- Eine Zahlung setzt eine Freigabe durch eine zweite Person voraus.
- Kunden können eigene Schäden melden und den Stand sehen, interne Notizen nicht.
- Auf den Angaben der Kunden sollen später automatische Extraktion und Modellierung laufen, auch mit KI. Sie schätzen auch die Deckung ein, nennen die relevanten Leistungsversprechen und begründen, warum diese den Schaden decken. Die Ergebnisse werden für die Sachbearbeitung aufbereitet (Vorgabe vom 24. Dezember 2026). Die [Schnittstellen sind geplant](schadenauswertung.md), umgesetzt wird erst nach Entscheidung E13 in einem eigenen Pull Request.

## Block E: Unterlagen und Bearbeitung

### 14. Dokumente als PDF, Versand, Versicherungsteuer

Drei getrennte Pull Requests, die Versicherungsteuer zuerst, weil sie Rechnungsbeträge betrifft.

- Rechnungen weisen Netto, Steuersatz und Steuer aus. Frühere Rechnungen bleiben unverändert (umgesetzt, siehe [Versicherungsteuer](versicherungsteuer.md)).
- PDF entstehen aus dem gespeicherten Text und tragen dessen Prüfsumme (umgesetzt, siehe [Dokumente als PDF](dokumente-pdf.md)).
- Der Versand ist lokal nur simuliert und protokolliert. Kein Dokument wird doppelt zugestellt (umgesetzt, siehe [Dokumentenversand](dokumentenversand.md)).

### 15. Bearbeitung offener Automatisierungsentscheidungen

- Ereignisse, die heute „zur Prüfung“ gehen, erscheinen in einer Arbeitsliste und lassen sich mit Begründung abschließen (umgesetzt, siehe [Ereignisse und Prüfliste](automatisierung.md)).
- Die Regeln werden an den heutigen Stand angepasst. Kündigungsbestätigung und Rechnung entstehen bereits im Vertragsvorgang und dürfen nicht erneut vorbereitet werden.
- Ereignisse aus bereits umgesetzten Schritten besitzen eine Regel. Spätere Schritte ergänzen ihre eigenen.

## Block F: Compliance und Bericht

### 16. Aufsichtsbericht

- Kennzahlen zu Verträgen, Beiträgen und Schäden für einen Zeitraum und Kenntnisstand, reproduzierbar gespeichert.
- Entwurf, Freigabe und Berichtsversion sind historisiert. Es gibt keine Übermittlung an Behörden.

### 17. Rechtsquellen und Prüfagent

Vorgabe vom 24. Dezember 2026: Eine Rechtsdatenbank sammelt deutsches und europäisches Recht, Urteile, Positionen von Aufsichtsbehörden wie BaFin und EIOPA mit eigener Einordnung sowie darauf gestützte Interpretationen. Sie aktualisiert sich fortlaufend. Ein KI-Agent soll Prozesse und Strukturen anhand dieser Daten bewerten. Teile, Abnahmen und die Entscheidungen E10a bis E10e stehen im [Entwicklungsplan](compliance-entwicklungsplan.md). Die Teile 1 bis 6 brauchen keinen KI-Dienst. Teil 1 mit Gesetzen und EU-Rechtsakten, Teil 2 mit Entscheidungen, Teil 3 mit Positionen der Aufsicht, Teil 4 mit der täglichen Aktualisierung, Teil 5 mit Interpretationen und Teil 6 mit Prüfaufträgen sind umgesetzt, siehe [Rechtsdatenbank](rechtsdatenbank.md). Teil 7, der [KI-Agent](ki-agent.md), ist ohne Vorschläge für Einordnungen umgesetzt. Teil 8 ergänzt Gerichte in Nordrhein-Westfalen, EDSA und Datenschutzkonferenz. Teil 9 misst Modelle an der [Vorhersage echter Urteile](ki-agent.md#urteilsvorhersage). Als Nächstes folgt der Probelauf mit einem echten Modell.

## Block G: Ausbau und Betrieb

### 18. Weitere Produkte und Angebote

- Antragsformulare entstehen aus der Produktbeschreibung statt fest für `phv-demo`.
- Ein Angebot mit Gültigkeit lässt sich ohne erneute Eingabe in einen Antrag überführen (umgesetzt, siehe [Angebote](angebote.md)).

### 19. Zielarchitektur und öffentlicher Betrieb

Reihenfolge nach der [Skalierbarkeitsbewertung](skalierbarkeit-bewertung.md): Datenzugriff trennen, PostgreSQL erproben, API und Bereitstellung, Messung. Vor dem ersten Zugriff von außen kommen TLS, Anmeldedienst mit zweitem Faktor, Anfragebegrenzung und Zugriffsprotokolle hinzu. Die Umstellung startet erst, wenn einer der dokumentierten Auslöser eintritt.

## Block H: Kundenkontakt und Streitfälle

Vorgabe vom 25. Dezember 2026. Der [Abgleich](anforderungsabgleich.md) zeigt, was von der Zielbeschreibung schon gilt, und nennt die Anforderungen A1 bis A14. Die Abnahme steht dort und im [Plan für Einsprüche und Rechtsstreitigkeiten](einsprueche-rechtsstreitigkeiten.md).

### 20. Kündigungs- und Widerrufsrechte (umgesetzt)

Zuerst, weil Einsprüche gegen Kündigungen sonst an ungeprüften Regeln gemessen würden (A3, A4, A5). Vier Pull Requests:

- **Regeln (umgesetzt):** Übersicht mit einem Prüfauftrag je Beendigung gegen die Rechtsdatenbank und berichtigte Fristen des Versicherers. Abweichend vom Entwurf gibt es keine neue Produktversion: Alle Änderungen sind für Kunden günstiger und gelten über den Vorgangskatalog v14 für jeden Vertrag. Die Regeln für Kundenkündigungen bleiben (E15). Dazu die Unwirksamkeit einer Kündigung nach rechtzeitiger Zahlung und Rechtsfolgen in der letzten Mahnung.
- **Widerruf (umgesetzt):** Öffentliche Widerrufsfunktion mit sofortiger Bestätigung, Entscheidung und Erstattung nach Regeln ohne Mitarbeitende, siehe [Widerruf](widerruf-fristen.md). Die Frist beginnt jetzt mit dem Zugang von Versicherungsschein und Belehrung.
- **Eigene Fristen je Produkt (umgesetzt, Vorgabe vom 25. Dezember 2026):** Produkte regeln Widerruf und Kündigung selbst, nie schlechter als die [gesetzlichen Mindestanforderungen](gesetzliche-mindestfristen.md).
- **Kündigung im Portal (umgesetzt):** [Kündigung nach einem Schaden und Rücknahme der eigenen Kündigung](kundenkuendigung.md) nach Regeln, ohne Mitarbeitende.

### 21. Automatischer Abschluss und Portalzugang, Postfach, Dateien

Drei Pull Requests, damit die volle Testreihe seltener läuft. Erstens [Abschluss samt Identitätsregel](automatischer-abschluss.md) ohne Mitarbeitende (A1, umgesetzt). Zweitens [Unterlagen und Zustimmungen vor dem Antrag](vorvertragliche-unterlagen.md) (Rest von A1) mit der [Einladung ins Portal](portalzugang.md) (A2, umgesetzt). Drittens [Postfach](postfach.md) (A6) und [Dateianhänge](dateianhaenge.md) (A9), umgesetzt, Dateien zu Einsprüchen folgen mit Schritt 22. Regeln und Abnahme der ersten beiden stehen unter [automatische Kundenvorgänge](automatische-kundenvorgaenge.md). Dateien liegen lokal in einem Ordner neben den Datenbanken, das Zielsystem ist ein Objektspeicher mit Schadsoftwareprüfung.

### 22. Einsprüche aufnehmen

Umgesetzt, siehe [Einsprüche aufnehmen](einsprueche.md). Akte, Eingang über Portal und intern, Sperren, Fristen, Arbeitsliste und Hinweise in belastenden Schreiben (A11, A12). Davor entstand die [Übersicht der Mitarbeiterbeteiligung](mitarbeit-automatisierung.md).

### 23. Einsprüche bewerten und entscheiden

Umgesetzt, siehe [Einsprüche bewerten und entscheiden](einspruch-entscheidung.md). Prüfpunkte, Bewertung durch eine unbeteiligte Person, Abhilfe über vorhandene Vorgänge und Antwort (A13).

### 24. E-Mail-Hinweise mit Opt-out

Umgesetzt, siehe [E-Mail-Hinweise](email-hinweise.md) (A7, A8). Lokal schreibt der Versandweg in eine Ablage, ein echter Mailserver kommt erst mit dem öffentlichen Betrieb. Die E-Mail ist ein Hinweis und kein Ersatz für den Zugang des Schreibens.

### 25. Schlichtung, Aufsicht und Gericht

Drei Teile mit je einem eigenen Pull Request (A14):

1. [Verfahren gegen uns](verfahren.md): Schlichtung, Aufsicht und Klagen des Kunden mit bestätigten Fristen, Kosten, Reserve und Umsetzung. **Umgesetzt.**
2. [Abwehr für Kunden](abwehr-fuer-kunden.md), wenn Geschädigte sie verklagen (§§ 100, 101 VVG). Gehört zum Schaden. **Umgesetzt.**
3. [Eigene Klagen und Mahnbescheide](eigene-klagen.md) zu offenen Beiträgen und Rückforderungen, mit Freigabe durch eine zweite Person. **Umgesetzt.**

### 26. Schadenauswertung mit KI

Umsetzung der geplanten [Schadenauswertung](schadenauswertung.md) (A10). Der Zugang zum Modell aus dem [KI-Agenten](ki-agent.md) lässt sich nutzen. Vorher braucht es Leistungstexte im Tarif, eine eigene Messung und E13, weil hier Kundendaten verarbeitet werden.

## Entscheidungen

Die Vorschläge zu E1 bis E9 sind freigegeben.

| Nr. | Frage | Vorschlag |
| --- | --- | --- |
| E1 | Vorlauf der Folgerechnung und Verhalten befristeter Verträge | 30 Tage Vorlauf. Befristete Verträge laufen aus, sofern das Produkt keine Verlängerung vorsieht. |
| E2 | Mahnstufen | Zwei Stufen zu je 14 Tagen ohne Gebühr. Kündigung immer mit menschlicher Freigabe. |
| E3 | Geburtsdatum im Altbestand | Aus dem letzten Antrag übernehmen, wenn eindeutig. Sonst fehlend lassen. |
| E4 | Zahlweisen | Jährlich, vierteljährlich, monatlich. Kein Zuschlag in der Demo. |
| E5 | Wechsel und Todesfall | Offene Posten bleiben beim bisherigen Kunden. Beides nur intern, nicht im Portal. |
| E6 | Löschfristen, Freigabe, Sicherungen | Fristen des Löschkonzepts, Freigabe durch `admin`, Sicherungen 90 Tage. |
| E7 | Alter bei Tarifwechsel und Anpassung | Alter zum Wirksamkeitsdatum, wie bei anderen Neuberechnungen. Nur teurere Anpassungen lösen das Sonderkündigungsrecht aus. |
| E8 | Freigabe von Schadenzahlungen | Zwei Personen, unabhängig vom Betrag. |
| E9 | Steuer und PDF-Werkzeug | Beiträge gelten als Bruttobeträge, der Satz ist eine versionierte Regel. Für PDF wird eine Bibliothek vorgeschlagen, das wäre die erste Laufzeitabhängigkeit. |
| E10 | Rechtsraum, Quellen, Kennzahlen, KI-Dienst | E10a bis E10c freigegeben, siehe [Entwicklungsplan](compliance-entwicklungsplan.md). E10d (KI) teilweise entschieden: offene Modelle auf lokalen oder gemieteten Rechnern, Rechner und Budget offen. E10e (Aufsichtsbericht) offen. |
| E11 | Nächstes Produkt sowie offene Punkte der Privathaftpflicht (mitversicherte Kinder, Alter bei Paaren, maßgeblicher Wohnort) | Offen, braucht deine Angaben. Bis dahin gelten die heutigen Demoregeln. |
| E12 | Nutzerzahl, Verfügbarkeit, Budget | Offen, braucht deine Angaben. Bis dahin bleibt der Betrieb lokal. |
| E13 | Automatische Auswertung von Schadenangaben: Ziele, KI-Dienst und Datenweitergabe, Budget, Verantwortung | Offen, braucht deine Angaben. Bis dahin sind nur die Schnittstellen geplant. |
| E14 | Statistische Modelle für Schadenreserven: Datenmenge, Methodik, Verantwortung | Offen, braucht deine Angaben. Bis dahin gelten Pauschalen. |
| E15 | Kündigungsfristen: tägliche Kündigung des Kunden behalten? | Entschieden am 25. Dezember 2026: für Kunden weiter täglich mit 14 Tagen als günstigere Regel, sofern die Rechtsprüfung das trägt. Fristen des Versicherers nach §§ 11, 38 und 111 VVG berichtigen. |
| E16 | E-Mail: Voreinstellung und Inhalt | Freigegeben am 25. Dezember 2026: Hinweis ohne Vertragsdaten, voreingestellt an, abschaltbar. Werbung nie auf diesem Weg. Die Voreinstellung ist vor dem echten Versand rechtlich zu prüfen. |
| E17 | Einsprüche: Fristen und wer entscheidet | Freigegeben am 25. Dezember 2026: Eingangsbestätigung am selben Tag, Antwort in 14 Tagen, Entscheidung durch eine unbeteiligte Person mit der Rolle `internal`, bei Kündigungen mit `legal`. |
| E18 | Umfang der Gerichtsverfahren | Freigegeben am 25. Dezember 2026: zuerst Schlichtung, Aufsicht und Klagen des Kunden, danach Abwehr für Kunden, zuletzt eigene Klagen und Mahnbescheide. |
| E19 | Unklare Identität beim Abschluss ohne Mitarbeitende | Entschieden am 25. Dezember 2026: Der Antragsteller weist sich über Portal oder Code an die gespeicherte Anschrift nach. Ohne Nachweis nach 14 Tagen eigener neuer Kunde, bei veralteten Angaben endet der Antrag. Doppelte Kunden sind dadurch möglich |
| E20 | Erstattung nach Widerruf ohne zweite Person | Entschieden am 25. Dezember 2026: automatisch, nur auf das Mandatskonto oder ein im Portal genanntes Konto. Schadenzahlungen brauchen weiter zwei Personen (E8). |

## Meilensteine

1. **Beitrag vollständig:** Schritte 1 bis 4
2. **Kundendaten vollständig:** Schritte 5 bis 9
3. **Vertragslebenszyklus vollständig:** Schritte 10 bis 12
4. **Leistungsfall:** Schritt 13
5. **Unterlagen und Bearbeitung:** Schritte 14 und 15
6. **Nach Klärung:** Schritte 16 bis 19
7. **Kundenkontakt und Streitfälle:** Schritte 20 bis 25, Schritt 26 nach E13

Schritt 15 kann jederzeit vorgezogen werden.
