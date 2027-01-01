# Umbauplan: so wenig menschlicher Aufwand wie erlaubt

Freigegeben am 28. Dezember 2026, Eintrag `AP-47`. Den Stand je Schritt zeigt der [Projektstand](../projektstand.md).

**Annahme:** Die [Gutachten](../recht/automatisierungsgutachten.md) sind inhaltlich richtig. Freigegeben ist noch keines. Der Plan ersetzt weder die Freigabe durch die Rolle `legal` noch die juristische Prüfung vor einem echten Betrieb (E33).

## Was die Gutachten bedeuten

1. **Zusagen darf eine Regel allein treffen.** Annahme, volle Zahlung, Erstattung, Berichtigung und Buchung brauchen keinen Menschen.
2. **Nachteile für Kunden entscheidet eine Person.** Das gilt für Ablehnung, Kürzung und Kündigung. Sie sieht den einzelnen Fall und kann anders entscheiden. Sammelfreigaben sind nicht erlaubt. Bei der Ablehnung eines Antrags, eines Widerrufs oder einer Vertragsübertragung genügt eine Person auf Verlangen.
3. **Automatik braucht Aufsicht statt Bearbeitung.** Je Ablauf gibt es eine verantwortliche Person, einen Schalter zum Anhalten, Tests und Stichproben. Einige Beschlüsse fasst nur die Geschäftsleitung.
4. **KI liest, eine Regel entscheidet.** KI darf vorbereiten und Angaben auslesen. Für Nachteile ersetzt sie keine Person.

Der Mensch bearbeitet also keine Vorgänge mehr, sondern entscheidet Ausnahmen und überwacht Abläufe.

## Wirkung in Zahlen

Neben sechs reinen Ersatzwegen (Mitarbeitende erfassen etwas für Kunden) gibt es heute **34 Aufgaben mit Mitarbeitenden**. Ihre 123 Vorgänge sind in den Gutachten einzeln eingestuft: **77 brauchen rechtlich keinen Menschen.** Nach der jeweils strengsten Einstufung bleibt je Aufgabe:

| Künftig nötig | Aufgaben | Welche |
| --- | ---: | --- |
| Niemand, höchstens auf Verlangen oder bei Störungen | 8 | Vertragsübertragung, Zahlungen buchen, Guthaben auszahlen, Rückzahlungen, Versand, Prüfliste, Produktentwicklung, Begründungskatalog |
| Nur Ausnahmen | 18 | Unklare Identität, Geburtsdatum, Dubletten, Datenauskunft, Löschung, Einschränkung, Löschsperre, Einsprüche, Verfahren, Postfach, Todesfall, Mahnsperre, Schadenprüfung, Schadenentscheidung, Abschläge, Schadenzahlung, Konten, Experimente |
| Jeder Fall | 4 | Kündigung wegen Zahlungsverzugs, übrige Kündigungen, eigene Klagen, Klagen gegen Kunden |
| Bestimmte Funktion | 3 | Beitragsanpassung, Rechtsfreigaben, Aufsichtsberichte |
| Ungeklärt | 1 | Marktkatalog, wegen der Freigabe fremder Websites |

**Neu hinzu kommt Arbeit an anderer Stelle:** die Entscheidung über eine Nichtverlängerung (umgesetzt), die Aufsicht über jeden Ablauf mit Stichproben sowie Beschlüsse der Geschäftsleitung (beides umgesetzt).

Wie viel Zeit das spart, lässt sich nicht beziffern, weil Fallzahlen und Bearbeitungszeiten fehlen. Seit Schritt 47 misst die App Fallzahlen, Dauer und den Anteil ohne Menschen je Ablauf.

## Zielbild je Bereich

| Bereich | Läuft künftig ohne Menschen | Bleibt beim Menschen |
| --- | --- | --- |
| Antrag und Abschluss | Unverändert automatisch | Prüfung auf Verlangen nach einer Ablehnung, unklare Identität |
| Kundendaten | Geburtsdatum ohne Folgen für die Annahme, bestätigte Dubletten | Berichtigung, mit der der Vertrag nicht zustande gekommen wäre |
| Vertrag | Übertragung mit Zustimmung beider Kunden, Verlängerung | Nichtverlängerung, Prüfung im Todesfall |
| Beitrag | Zahlungseingang, Rücklastschrift, Auszahlung, Mahnung, Stundung nach Regel | Kündigung und Rücktritt, vorzeitiges Ende einer Mahnsperre, Klage |
| Beitragsanpassung | Berechnung, Mitteilung, Ausführung | Beschluss durch zwei leitende Personen |
| Schaden | Aufnahme, Rückfragen, Zuordnung, volle Zusage und Zahlung eindeutiger kleiner Sachschäden | Ablehnung, Kürzung, Personenschäden, Widersprüche, Beträge über der Grenze |
| Einspruch und Verfahren | Eindeutige Abhilfe, Erinnerungen, Umsetzung klarer Urteile | Zurückweisung, Vergleich, Rechtsmittel, Bestätigung von Fristen |
| Postfach und Versand | Einordnung, einfache Antworten, neue Zustellversuche | Unklare Anliegen, mögliche Kündigungen und Beschwerden |
| Datenschutz | Auskunft, eindeutige Löschung, planmäßiger Löschlauf | Ablehnung, Angaben über Dritte, Abbruch eines Löschlaufs |
| Recht und Aufsicht | Abruf, Vorsortierung, Entwürfe, Vollständigkeitsprüfung, Übermittlung | Freigabe durch Compliance, Genehmigung durch die Geschäftsleitung |

## Eigene Kontrollen

Diese Kontrollen verlangt kein ausgewertetes Gesetz (E32). **Am 28. Dezember 2026 wie empfohlen entschieden.** Bis zum genannten Schritt gilt die heutige Kontrolle weiter.

| Nr. | Heutige Kontrolle | Entscheidung | Ersatz | Vor Schritt |
| --- | --- | --- | --- | --- |
| E37 | Zweite Person bei jeder Schadenzahlung (E8) | **Entfällt** für automatisch zugesagte Schäden bis zur Grenze aus E38. Sonst bleibt sie | Tageslimit, geprüfte Bankverbindung, Sperre gegen doppelte Zahlung, Abgleich mit dem Konto, Stichprobe | 52 |
| E38 | Keine Betragsgrenze für Automatik | **500 € je Schaden, 5.000 € je Tag** als Startwerte der Demo. Fachlich nicht hergeleitet, im echten Betrieb beschließt die Geschäftsleitung | Grenze steht in der versionierten Regel | 52 |
| E39 | Admin gibt jeden Löschlauf frei | **Entfällt** | Fester Plan, Obergrenze je Lauf, Sicherung, Abbruch bei ungewöhnlicher Menge | 50 |
| E40 | Zweite Person bei eigenen Klagen | **Entfällt.** Die Regel schlägt vor, eine sachkundige Person gibt frei | Feste Merkmale für Vorschläge | 50 |
| E41 | Zweite Person bestätigt jede Frist | **Bleibt**, bis die Erkennung über längere Zeit fehlerfrei war. Eine versäumte Frist ist kaum zu heilen | Neue Entscheidung nach gemessenen Ergebnissen | 53 |
| E42 | Zweite Person bei jedem Experiment | **Entfällt** innerhalb einer freigegebenen Art von Tests | Regel prüft Element, Dauer, Datenumfang und Abbruch | 54 |
| E43 | Bestätigung jedes erkannten Tarifs (E28) | **Entfällt später:** ab 200 geprüften Angaben mit höchstens 2 Prozent Fehlern | Kennzeichen „automatisch erkannt“ | 54 |
| E44 | Mitarbeitende entscheiden über Stundungen | **Regel:** bis 30 Tage, einmal in zwölf Monaten, ohne laufendes Kündigungsverfahren. Alles andere entscheidet eine Person | Sperre mit Enddatum | 50 |
| E45 | Ablehnung oder Kürzung auch mit Einwilligung nur durch Personen | **Bleibt.** Erst nach anwaltlicher Prüfung neu entscheiden | – | 56 |

Erhalten bleiben auch die unbeteiligte Person bei Einsprüchen und die Freigabe neuer Begründungen durch `legal`. Beides kostet wenig und macht Entscheidungen glaubwürdig.

## Schritte

Umfang wie im [Umsetzungsplan](umsetzungsplan.md): S, M, L. „Rang“ verweist auf die [Rangliste](../recht/automatisierungsgutachten.md#rangliste-der-möglichen-automatisierungen).

| Schritt | Inhalt | Rang | Umfang | Braucht | Entscheidung | Modell und Aufwand |
| --- | --- | --- | --- | --- | --- | --- |
| 46 | Abweichungen vom Gesetz beheben | – | M | – | – | Opus 5.6, mittel: wenig Code, aber Fristen und Beweisfragen |
| 47 | Aufsicht über automatische Abläufe | – | L | – | – | Opus 5.6, hoch: Grundlage für alles Weitere, neue Rollen und Rechte |
| 48 | Ein Arbeitskorb für alle Entscheidungen | – | M | 46, 47 | – | Sonnet 5.6, mittel: führt vorhandene Daten und Seiten zusammen |
| 49 | Kunden erledigen mehr im Portal | 1, 2, 5, 6 | L, zwei Teile | 47 | – | Opus 5.6, hoch: Zugang, Identität und persönliche Daten |
| 50 | Folgearbeiten laufen von selbst | 3, 4, 8, 9, 12, 13 | L | 47 | E39, E40, E44 | Sonnet 5.6, hoch: viele kleine Regeln nach bekannten Mustern |
| 51 | Bankdaten und Sanktionsprüfung | 7 | L | 47 | – | Opus 5.6, hoch: Fehler bewegen Geld oder sperren Unbeteiligte |
| 52 | Eindeutige kleine Schäden ohne Person | 10, 11 | L | 47, 48, 51 | E37, E38 | Opus 5.6, hoch: größte Wirkung auf Kunden |
| 53 | Post und Schäden mit KI vorbereiten | 14 | L | 47, 26 | E10d, E13, E41 | Opus 5.6, hoch: Messung und Schutz vor Fehlern der KI |
| 54 | Interne Abläufe: Markt, Experimente, Konten, Produktideen | 15, 16, 17 | M | 47 | E42, E43 | Sonnet 5.6, mittel: überschaubare Regeln ohne Kundenentscheidung |
| 55 | Pflichtprozesse für einen echten Betrieb | – | mehrere L | 47 | eigener Plan | Opus 5.6, hoch für den Plan, danach je Teil |
| 56 | Automatische Ablehnung mit Einwilligung | – | L | 52, 53, Rechtsprüfung | E45 | erst nach der Entscheidung |

**Reihenfolge:** 46 und 47 zuerst, danach 48. 49, 50 und 51 sind voneinander unabhängig. Empfohlen ist 50 vor 49, weil es am schnellsten wiederkehrende Arbeit spart. Jeder Schritt ist ein Pull Request, 49 sind zwei. Außer 53, 55 und 56 brauchen sie weder ein KI-Modell noch Ausgaben.

### 46. Abweichungen vom Gesetz beheben

- **Verlängerung** um höchstens ein Jahr. Prüfung drei Monate vor dem Ende. Spricht eine Regel dagegen, entscheidet eine Person (B8).
- **Schadenmeldung:** Das Schreiben nennt fehlenden Schutz als vorläufigen Befund, über den noch eine Person entscheidet (B15).
- **Letzte Mahnung:** Den Zugang nachweisen, durch Abruf im Portal oder Zustellnachweis der Post. Ohne Nachweis entsteht kein Kündigungsvorschlag (B10, B13). Die Post bleibt simuliert.

**Abnahme:** Eine Produktversion mit mehr als einem Jahr Verlängerung wird abgelehnt. Kein Vertrag endet nur, weil eine Regel gegen die Verlängerung spricht. Entscheidet niemand rechtzeitig, verlängert er sich.

**Umgesetzt am 28. Dezember 2026.** Die Prüfung beginnt 130 statt rund 90 Tage vor dem Ende, weil die ordentliche Kündigung drei Monate vorher zugehen muss. Einzelheiten: [Verlängerung](../vertrag/vertragsverlaengerung.md), [Nachweis des Zugangs](../betrieb/dokumentenversand.md#nachweis-des-zugangs), [Schadenmeldung](../schaden/schadenmeldung.md).

### 47. Aufsicht über automatische Abläufe

- **Verzeichnis:** je Ablauf Zweck, Regelversion, verantwortliche Person, Vertretung und rechtliche Grundlage.
- **Schalter** zum Anhalten je Ablauf, mit Begründung. Angehaltene Fälle warten bei einer Person.
- **Freigabe** neuer Regeln erst nach dokumentiertem Test. Entscheidungen über Kunden brauchen zusätzlich eine Folgenabschätzung.
- **Messung:** Fallzahlen, Dauer, Anteil ohne Menschen und Abweichungen vom Vorschlag, nie je Mitarbeitendem.
- **Stichproben** zieht eine Regel, das Ergebnis wird gespeichert.
- **Rolle Geschäftsleitung:** Beitragsanpassungen beschließen zwei leitende Personen (B7, N18). Sie erhalten regelmäßig einen Bericht.

**Abnahme:** Jeder automatische Ablauf steht im Verzeichnis, sonst schlägt ein Test fehl. Ein angehaltener Ablauf entscheidet nichts mehr und verliert keinen Fall. Eine einzelne Person kann keine Beitragsanpassung beschließen.

**Umgesetzt am 29. Dezember 2026.** Zusätzlich hält ein angehaltener Abschluss auch die Prüfung beim Eingang eines Antrags zurück. Einzelheiten: [Aufsicht über automatische Abläufe](../betrieb/aufsicht-automatik.md), [Beitragsanpassung](../vertrag/beitragsanpassung.md).

### 48. Ein Arbeitskorb für alle Entscheidungen

- Eine Liste für alle Fälle, die eine Person brauchen, sortiert nach gesetzlicher Frist.
- Je Fall eine Seite mit Grund, Aufbereitung, Belegen und passenden Begründungen aus Schritt 44.
- Fälle verschwinden, sobald ihr Grund entfällt. Vor Fristablauf geht eine Erinnerung an die Vertretung.
- Keine gemeinsame Freigabe mehrerer Fälle und keine vorausgewählte Entscheidung.

**Abnahme:** Jede verbleibende menschliche Entscheidung aus den Gutachten erscheint im Korb oder hat eine begründete Ausnahme. Für den Normalfall reicht eine Seite. Die bisherigen Fachseiten bleiben erreichbar.

**Umgesetzt am 29. Dezember 2026.** Die Seite eines Falls ist die vorhandene Fachseite mit Aufbereitung und Begründungen, darüber Grund und Frist. Einzelheiten: [Arbeitskorb](../betrieb/arbeitskorb.md).

### 49. Kunden erledigen mehr im Portal

- **Teil 1, Zugang und Daten:** zweiter Faktor für Datenauskunft, Anschrift, Bankverbindung und E-Mail-Adresse (B25). Danach Auskunft, Löschersuchen, Einschränkung (B23), Geburtsdatum (B4) und Dubletten (B2).
- **Teil 2, Verträge:** Übertragung mit Code, Unterlagen und Zustimmung beider Kunden (B5). Todesfall online melden: Mahnungen und Lastschriften ruhen sofort, eine Person prüft die Urkunde (B6).

**Abnahme:** Eine vollständige Auskunft entsteht ohne Mitarbeitende. Ohne zweiten Faktor gibt das Portal sie nicht heraus. Eine Übertragung ohne Zustimmung eines Beteiligten ist unmöglich. Eine falsche Todesmeldung bleibt ohne dauerhafte Folgen.

**Teil 1 umgesetzt am 29. Dezember 2026.** Der zweite Faktor ist ein Code per E-Mail oder Brief, Zielsystem sind Passkeys. Er gilt auch für Name, Geburtsdatum und Erstattungskonto. Texte von Mitarbeitenden sieht vor der Herausgabe eine Person durch, der Rest der Auskunft kommt sofort. Einzelheiten: [Eigene Daten im Kundenportal](../kunden/kundenportal-daten.md).

**Teil 2 umgesetzt am 1. Januar 2027**, siehe [Übertragung im Portal](../kunden/versicherungsnehmerwechsel.md#übertragung-im-portal) und [Online-Meldung](../kunden/todesfall.md#online-meldung).

### 50. Folgearbeiten laufen von selbst

- **Schaden:** Der Zahlungsvorschlag entsteht mit der Entscheidung (B18).
- **Mahnung:** Stundung nach Regel im Portal, Sperre endet von selbst (B13).
- **Einspruch:** Eindeutige Fälle zugunsten des Kunden sofort erledigen (B20). Urteile mit festem Betrag nach Rechtskraft zur Zahlung vorschlagen (B21).
- **Forderung:** Klagevorschlag nach festen Merkmalen und Warnung vor der Verjährung (B14).
- **Versand und Prüfliste:** Zustellung nach Regel wiederholen, fehlende Dokumente nachholen (B22, B24).
- **Löschlauf** nach festem Plan (B23).

**Abnahme:** Jede Regel ist versioniert und protokolliert. Keine Regel lehnt etwas ab oder verschlechtert die Lage eines Kunden. Ein Löschlauf über der Obergrenze bricht ab, ohne etwas zu löschen.

**Stand 29. Dezember 2026:** umgesetzt, siehe [Folgearbeiten](../betrieb/folgearbeiten.md). Am 1. Januar 2027 kam das Nacherzeugen fehlender Dokumente dazu, siehe [Folgearbeiten](../betrieb/folgearbeiten.md#fehlende-dokumente-nacherzeugen).

### 51. Bankdaten und Sanktionsprüfung

**Umgesetzt** am 1. Januar 2027 mit erfundenen Auszügen und einer erfundenen Liste, siehe [Zahlungsverkehr](../zahlung/zahlungsverkehr.md). Keine Bank ist angebunden.

- Kontoauszüge einlesen und Zahlungen, Rücklastschriften und Rückzahlungen zuordnen (B12, B18).
- Bei unklarer Zuordnung beim Zahler nachfragen und so lange weder mahnen noch kündigen.
- Alle Guthaben nach derselben Regel auszahlen, täglich Bank und Buchung vergleichen.
- Namen vor jeder Auszahlung und bei jeder neuen Liste prüfen. Treffer halten die Zahlung an, eine Person klärt sie am selben Tag (N11).

**Abnahme:** Dieselbe Datei doppelt eingelesen bucht nichts doppelt. Ohne aktuelle Prüfung verlässt keine Zahlung das System. Getestet wird mit erfundenen Auszügen und Listen, echtes Geld fließt weiterhin nicht. Die echte Anbindung einer Bank braucht einen eigenen Beschluss.

### 52. Eindeutige kleine Schäden ohne Person

**Umgesetzt** am 1. Januar 2027, siehe [Kleine Schäden nach Regel](../schaden/kleine-schaeden.md). Die Regel startet in Stufe 1. Stufe 2 braucht die Freigabe der Geschäftsleitung, der Entwurf der [Folgenabschätzung](../recht/folgenabschaetzung-kleine-schaeden.md) ist noch zu prüfen.

Die Regel sagt nur voll zu, wenn **alles** erfüllt ist: Schutz am Schadentag, eindeutige Zuordnung, Sachschaden, belegte Forderung, Betrag unter der Grenze, Hergang und Verantwortung vom Kunden bestätigt, keine Auffälligkeit (B16, B17). Sonst geht der Fall mit genauem Grund in den Arbeitskorb.

- **Stufe 1:** Die Regel rechnet nur mit und wird mit den Entscheidungen von Personen verglichen.
- **Stufe 2:** Sie entscheidet und zahlt bis zur Grenze, mit Stichproben.
- Auffälligkeiten sind nachvollziehbare Tatsachen, etwa dieselbe Rechnung in zwei Schäden (N10). Sie führen zu einer Person, nie zu einer Ablehnung.

**Abnahme:** Die Regel lehnt nie ab und kürzt nie. Personenschäden und Fälle mit Kindern erreichen immer eine Person. Stufe 2 startet nur mit Folgenabschätzung, Freigabe aus Schritt 47 und ohne falsche Zusage im Testbestand.

### 53. Post und Schäden mit KI vorbereiten

**Umgesetzt** am 1. Januar 2027 für erfundene Texte, siehe [Post mit KI vorbereiten](../betrieb/post-mit-ki.md). Schäden bereitet [Schritt 26](../schaden/schadenauswertung.md) auf. Ein echtes Modell ist noch nicht gemessen.

Baut auf den geplanten Schritten [26, 33 und 45](../betrieb/umsetzung-aenderungen.md#schritte) auf.

- Nachrichten einordnen. Mögliche Kündigungen, Widerrufe und Einsprüche gehen sofort an eine Person (B22).
- Einfache Fragen beantworten, als KI gekennzeichnet und mit einem Weg zu einem Menschen (N3).
- Schreiben von Gerichten auslesen und Fristen vorschlagen (B21). Schäden für Personen aufbereiten.
- Vor dem Einsatz messen, bei schlechter Qualität auf den Ablauf ohne KI zurückfallen (N22).

**Abnahme:** Im Testbestand geht keine Kündigung und keine Frist unbemerkt verloren. Ohne Modell läuft alles wie vorher. Schäden mit Gesundheitsdaten bleiben ausgenommen (E36).

### 54. Interne Abläufe

- **Experimente** innerhalb einer freigegebenen Art starten (B27).
- **Tarife** ohne Bestätigung übernehmen, sobald E43 erfüllt ist (B28).
- **Konten** aus einer Personaldatei anlegen und bei Austritt sperren. Besondere Rechte bleiben befristet und einzeln freigegeben (B26).
- **Produktideen** nach Änderungen selbst neu berechnen (B29).

**Abnahme:** Kein besonderes Recht entsteht ohne Freigabe. Fremde Websites werden weiter nur nach Prüfung durch `legal` abgerufen.

**Akzeptanzkriterien der Umsetzung (1. Januar 2027):**

1. **Testart:** Zwei Personen, eine mit der Rolle `legal`, geben eine Art frei: Elemente, längste Laufzeit, erlaubte Kennzahlen, Abbruchregel und Abwägung. Ein Experiment innerhalb der Art startet ohne eigene Freigabe. Elemente der Stufe `rights` starten nie von selbst. Liegt eine Variante nach der Abbruchregel schlechter, schaltet die Regel sie ab.
2. **Tarife:** Erst ab 200 von Personen geprüften Vorschlägen mit höchstens 2 Prozent Fehlern übernimmt die Regel eindeutige Vorschläge. Jeder zwanzigste bleibt bei der Person, damit die Quote gemessen bleibt. Steigt sie, hört die Regel auf. Übernahmen sind als „automatisch erkannt“ gekennzeichnet.
3. **Konten:** Aus der Personaldatei entstehen Konten nur mit der Rolle `internal`. Am Austrittstag wird das Konto gesperrt. Besondere Rechte vergibt und entzieht weiter ein Mensch, der letzte Administrator bleibt aktiv.
4. **Produktideen:** Nach neuen Schadensätzen, Regeln oder Produktversionen rechnet der Tageslauf jede Idee neu. Ohne Änderung entsteht kein Eintrag.
5. Jeder neue Ablauf steht in der Aufsicht, lässt sich anhalten und braucht in bestehenden Beständen eine Freigabe.

**Umgesetzt am 1. Januar 2027.** Einzelheiten: [Testarten](../betrieb/experimente.md#testarten-schritt-54-e42), [Tarifübernahme](../vertrag/tarifvorschlaege.md#übernahme-ohne-bestätigung-schritt-54-e43), [Personaldatei](../betrieb/konten-personaldatei.md), [Leistungsideen](../vertrag/produktentwicklung.md#neu-rechnen-von-selbst-schritt-54). Die [Befristung besonderer Rechte](../betrieb/besondere-rechte.md) folgte am selben Tag.

### 55. Pflichtprozesse für einen echten Betrieb

Diese Prozesse sparen keinen Aufwand, das Gesetz verlangt sie: Notfälle und IT-Vorfälle (N20), Datenpannen (N21), Produktfreigabe (N1), Tarif (N2), falsche Angaben (N5), Personenschäden (N9), Aufsichtsberichte (B32) und weitere. Für die Demo sind sie nicht nötig. Der [Plan für Pflichtprozesse](pflichtprozesse-plan.md) teilt sie in die Schritte 74 bis 82 mit Abnahme, Umfang und Modell. Umgesetzt sind die Schritte 74 und 75.

### 56. Automatische Ablehnung mit Einwilligung

Nicht zur Umsetzung freigegeben (E45). Die Gutachten halten diesen Weg höchstens für Schäden mit ausdrücklicher, freiwilliger Einwilligung für möglich und verlangen vorher eine anwaltliche Prüfung (G1, B17). Kündigungen bleiben auch dann bei einer Person.

## Leitplanken für jeden Schritt

1. Im Zweifel geht der Fall an eine Person und nie in eine Ablehnung.
2. Eine neue Regel rechnet zuerst mit, ohne zu wirken, wenn sie über Geld oder Rechte von Kunden entscheidet.
3. Jede Entscheidung speichert Regelversion, Angaben, Ergebnis und rechtliche Grundlage.
4. Nach jedem Schritt werden Vorgangskatalog, Mitarbeiterbeteiligung und betroffene Gutachten angepasst. Geänderte Vorgänge brauchen eine neue Einstufung.
5. Eine Automatik wird erst eingeschaltet, wenn `legal` die zugehörigen Gutachten freigegeben hat.

## Grenzen

- **Zwei Hürden bleiben auch bei richtigen Gutachten:** Die Freigabe fremder Websites (B28) ist ungeklärt, und offene Punkte einzelner Gutachten brauchen fehlende Quellen.
- **Ganz ohne Menschen geht es nicht.** Ein echter Versicherer braucht mindestens zwei leitende Personen und Verantwortliche für vier Schlüsselfunktionen (N18).
- **Bloßes Bestätigen zählt nicht.** Lehnt nie jemand einen Vorschlag ab, ist zu prüfen, ob die Entscheidung in Wahrheit automatisch fällt.
- Bank, Post und Personalverwaltung sind in der Demo simuliert.
