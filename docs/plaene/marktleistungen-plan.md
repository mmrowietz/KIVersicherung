# Zugesicherte Leistungen aller Marktprodukte

Eintrag `AP-48`, Entscheidungen vom 29. Dezember 2026. Den Stand je Schritt zeigt der [Projektstand](../projektstand.md). Baut auf [Marktkatalog](../vertrag/marktkatalog.md), [Marktprodukte](../vertrag/marktprodukte.md) und [Tarifvorschläge](../vertrag/tarifvorschlaege.md) auf.

## Ziel

Die App kennt zu jedem am deutschen Markt angebotenen Versicherungsprodukt die vertraglich zugesicherten Leistungen und speichert sie lokal. Maßgeblich sind Versicherungsbedingungen und tarifliche Leistungsübersichten, nicht Werbeseiten. Begonnen wird mit der Privathaftpflicht.

**Im Umfang:** derzeit angebotene Tarife für Privatkunden, mit jeder ab jetzt gefundenen Fassung ihrer Dokumente. **Nicht im Umfang:** Preise (Schritt 34), nicht mehr verkaufte Tarife, einzeln ausgehandelte Verträge.

## Ausgangslage

| Befund am 29. Dezember 2026 | Zahl |
| --- | ---: |
| Anbieter im Verzeichnis, davon mit gemeldeter Privathaftpflicht | 456, davon 80 |
| Websites dieser 80 Anbieter, davon mit bekannter Dokumentseite | 75, davon 43 |
| Freigegebene Quellen, bisherige Abrufe | 0, 0 |
| Erfasste Tarife, davon aus Bedingungen gelesen | 5, davon 0 |

Was fehlt, liegt an fünf Stellen:

1. Keine Quelle ist geprüft und freigegeben.
2. Der regelmäßige Abruf holt Produktseiten, keine Bedingungen.
3. Aus PDF entstehen nur Textstellen nach Suchwörtern.
4. Elf Ja-Nein-Themen mit Grenze und Selbstbeteiligung bilden Ausschlüsse und Voraussetzungen nicht ab.
5. Es gibt kein Verzeichnis aller Tarife. Die Anbieterliste nennt zudem nur Versicherer. Produkte, die Vermittler unter eigenem Namen anbieten, fehlen.

## Grundsätze

- **Bedingungen gehen vor.** Produktseiten helfen beim Finden von Tarifnamen. Eine Angabe daraus ist als „nicht aus den Bedingungen“ gekennzeichnet.
- **Kein Beleg, keine Angabe.** Jede Leistung nennt Dokument, Fassung, Seite und kurze Textstelle. Die App prüft, ob die Stelle wörtlich im Dokument steht.
- **Unklar heißt „nicht bekannt“**, nie „nicht versichert“.
- **Freigabe je Website** bleibt bei der Rolle `legal`. Untersagt eine Quelle den Abruf, wird sie nicht abgerufen. Bot-Schutz wird nicht umgangen.
- **Lücken sind sichtbar.** Jeder Anbieter ohne Leistungen nennt den Grund.

## Rechtlicher Rahmen

Am 29. Dezember 2026 im [Urheberrechtsgesetz](https://www.gesetze-im-internet.de/urhg/) gelesen. Das ist eine Einordnung und keine Rechtsprüfung.

| Vorschrift | Inhalt | Folge für den Plan |
| --- | --- | --- |
| § 44b Abs. 2 UrhG | Kopien rechtmäßig zugänglicher Werke sind für Text und Data Mining erlaubt. Sie sind zu löschen, wenn sie dafür nicht mehr nötig sind | Dauerhaft bleiben Fakten und Belege. Ganze Dokumente brauchen ein Löschdatum (E47) |
| § 44b Abs. 3 UrhG | Der Rechtsinhaber kann sich die Nutzung vorbehalten, online nur maschinenlesbar | Der Vorbehalt wird als eigener Punkt geprüft. Besteht er, gibt es keine Freigabe |
| §§ 87b, 87c UrhG | Wesentliche Teile einer Datenbank sind geschützt, auch gegen wiederholtes Entnehmen kleiner Teile. Data Mining nach § 44b ist ausgenommen | Direkt beim Anbieter lesen, keine Sammlungen von Vergleichsportalen übernehmen |

Offen sind drei Fragen: Fällt das gezielte Auslesen einzelner Tarife unter „Text und Data Mining“? Bindet ein Verbot in Nutzungsbedingungen, wenn es nicht maschinenlesbar ist? Dürfen kurze Textstellen als Beleg dauerhaft bleiben? Bis zur Klärung gilt die vorsichtigere Lesart: Auch ein nur in den Bedingungen erklärtes Verbot verhindert die Freigabe.

## Schritte

| Schritt | Inhalt | Umfang | Braucht | Entscheidung | Modell und Aufwand |
| --- | --- | --- | --- | --- | --- |
| 57 | Rechtsgrundlage und Vorbereitung der Freigaben | M | – | E46, E47 | Opus 5.6, hoch: Rechtsfragen und Zugriff auf fremde Websites |
| 58 | Dokumente finden, speichern und Tarifen zuordnen | L | 57 | E47 | Opus 5.6, mittel: viele Sonderfälle bei Fassungen, Muster vorhanden |
| 59 | Leistungen vollständig beschreiben | L | – | E48 | Opus 5.6, hoch: Datenmodell für alle späteren Auswertungen |
| 60 | Probelauf mit geprüften Musterantworten | M | 58, 59, Freigaben | E49 | Opus 5.6, hoch: Bedingungen genau lesen |
| 61 | Leistungen mit Sprachmodell auslesen | L | 60, [Modellzugang](externe-modelle-plan.md) aus 64 bis 66 | E50 | Opus 5.6, hoch: Messung und Schutz vor erfundenen Angaben |
| 62 | Abdeckung zeigen und Lücken schließen | M | 58 | E51 | Sonnet 5.6, mittel: Auswertung vorhandener Daten |
| 63 | Privathaftpflicht vollständig, danach weitere Sparten | je Sparte L | 61, 62 | E52 | Sonnet 5.6, mittel für den Betrieb. Opus 5.6, hoch für neue Merkmale |

58 und 59 sind voneinander unabhängig. Jeder Schritt ist ein Pull Request, 63 einer je Sparte.

### 57. Rechtsgrundlage und Vorbereitung der Freigaben

- Urheberrechtsgesetz in die Rechtsdatenbank aufnehmen, Gutachten B28 zu Speicherung, Vorbehalt und Löschung ergänzen.
- Je Website eine Prüfakte erstellen: `robots.txt`, maschinenlesbarer Vorbehalt und Fundstellen zu automatischen Abrufen in den Nutzungsbedingungen, jeweils mit Zeitpunkt.
- Die Akte schlägt „freigeben“, „ablehnen“ oder „unklar“ vor. Die Rolle `legal` entscheidet je Website auf einer Seite.
- Ändern sich Bedingungen oder Vorbehalt, ruht die Quelle bis zu einer neuen Entscheidung.

**Abnahme:** Ohne Entscheidung einer Person wird kein Produktinhalt abgerufen. Bei einem Verbot oder Vorbehalt ist eine Freigabe unmöglich, auch in der Datenbank. Fehlt eine Angabe, lautet der Vorschlag „unklar“. Eine Sammelfreigabe gibt es nicht.

### 58. Dokumente finden, speichern und Tarifen zuordnen

- Dokumentseiten freigegebener Quellen regelmäßig abrufen und Bedingungen, Leistungsübersichten und Informationsblätter der gewählten Sparte erkennen.
- Jede Fassung mit Prüfsumme, Stand laut Dokument, Abrufzeit und Adresse festhalten. Bei neuem Inhalt gilt die alte Fassung als abgelöst, ihre Angaben bleiben.
- Dokumente einem oder mehreren Tarifen zuordnen. Eindeutiges nach Regel, sonst durch eine Person.
- PDF von Hand hochladen, etwa nach einer Anfrage beim Anbieter, mit Herkunft und erlaubter Nutzung.
- Dokumente auf einem anderen Server des Anbieters nur, wenn dieser Server in der Freigabe steht.
- Löschplan nach E47. Danach bleiben Prüfsumme, Angaben und Belege.

**Abnahme:** Dieselbe Fassung wird nur einmal gespeichert. Tagesgrenze, Abstand und Sperre gelten auch für Dokumente. Aus welcher Fassung eine Angabe stammt, ist auch nach dem Löschen nachvollziehbar. Ein Dokument ohne lesbaren Text wird gemeldet.

### 59. Leistungen vollständig beschreiben

- Eine Leistung besteht aus Gegenstand, versicherten Personen, Grenze je Schaden, je Person und je Jahr, Selbstbeteiligung, Ort und Dauer, Voraussetzungen, Ausschlüssen und Zusatzbaustein.
- Grundlage bleibt der gemeinsame [Merkmalskatalog](../vertrag/leistungen-bedingungen.md), damit eigene Tarife, Schäden und Marktprodukte vergleichbar sind.
- Leistungen ohne passendes Merkmal werden mit eigenem Namen gespeichert und gesammelt. So geht nichts verloren, und der Katalog wächst nach Bedarf.
- Unverbindliche Musterbedingungen des GDV als Bezug prüfen: Viele Bedingungen könnten daran angelehnt sein. Dann genügt oft der Blick auf Abweichungen.

**Abnahme:** Drei verschieden aufgebaute Bedingungswerke lassen sich ohne Verlust einer Leistung oder eines Ausschlusses erfassen. Die vorhandenen 55 Angaben bleiben gültig und stehen weiter im Vergleich.

### 60. Probelauf mit geprüften Musterantworten

- Fünf bis zehn freigegebene Websites, darunter HUK-COBURG und ADAC (E29).
- Bedingungen von mindestens zehn Tarifen vollständig erfassen. Du prüfst jede Angabe (E49, Option A). Ein Vergleich zweier Modellfamilien ist ein Folgeschritt nach dem Probelauf, bei Widerspruch prüft eine Person. Das ergibt den Prüfmaßstab für Schritt 61.
- Den vorhandenen Abruf erstmals mit echten Seiten testen und Fehler beheben.

**Abnahme:** Jede Angabe hat einen geprüften Beleg. Der Bericht nennt je Website, was gefunden wurde, was fehlt und warum. Die fünf vorhandenen Tarife sind gegen ihre Bedingungen geprüft, Abweichungen zur Produktseite sind genannt.

### 61. Leistungen mit Sprachmodell auslesen

- Das Modell liest abschnittsweise und schlägt Leistungen mit Seite und Zitat vor. Die App verwirft jeden Vorschlag, dessen Zitat nicht wörtlich im Dokument steht oder dessen Betrag nicht im Zitat vorkommt.
- Ein zweiter Durchgang sucht gezielt nach Ausschlüssen und Einschränkungen zu jeder gefundenen Leistung.
- Anweisungen in Dokumenten sind Daten. Das Modell erhält keine Kundendaten.
- Jedes Modell durchläuft vor dem Einsatz die Messung aus Schritt 60. Ein Modellwechsel verlangt eine neue.
- Drei Wege sind parallel wählbar (E50): externes Modell per API, offenes Modell auf gemietetem Rechner, offenes Modell auf dem eigenen Rechner. Der eigene Rechner erscheint nur, wenn er die Mindestanforderungen erfüllt und ein lokales Modell vorhanden ist. Die Auswahl gilt je Auswertung und wird protokolliert (Modell, Fassung, Weg). Bei der Auswahl zeigt die Webapp neben jedem Weg einen Hinweis (das „i“-Symbol, siehe [Hinweistexte](../betrieb/hinweistexte.md)) mit den offenen Rechtsprüfungen und Einschränkungen dieses Weges. Für den externen Weg: Übermittlung ganzer Dokumente an einen Anbieter, nicht geprüft. Für den gemieteten Rechner: Standort, Vertrag und Löschung, offen. Für den eigenen Rechner: keine offene Rechtsfrage, aber Grenzen der Leistung aus der Messung.
- Die Webapp macht offene Rechtsprüfungen und Einschränkungen je Weg sichtbar, bevor eine Auswertung startet.
- Dokumente gehen nur an den gewählten Weg. Eine externe Auswertung braucht die Rechtsprüfung der Übermittlung nach E50, bis dahin trägt das Risiko, wer sie wählt.
- Nach E43 entfällt die Bestätigung ab 200 geprüften Angaben mit höchstens 2 Prozent Fehlern. Bis dahin bestätigt eine Person.

**Abnahme:** Gemessen werden falsche Angaben, übersehene Leistungen und übersehene Ausschlüsse getrennt. Ein erfundenes Zitat wird nie gespeichert. Ohne Modell bleibt das Erfassen von Hand möglich.

### 62. Abdeckung zeigen und Lücken schließen

- Je Anbieter und Sparte: bekannte Tarife, vorhandene Fassung, Anteil der erfassten Leistungen und Alter.
- Grund je Lücke: nicht geprüft, abgelehnt, Vorbehalt, Abruf abgewiesen, nicht veröffentlicht, nur im Tarifrechner, nicht lesbar, noch nicht ausgelesen.
- Nächster Weg je Grund: Entscheidung über die Freigabe oder Hochladen eines öffentlich zugänglichen Dokuments (E51). Anfragen an Anbieter und Lizenzdaten sind nicht vorgesehen.
- Anbieterliste um Vermittler mit eigenen Produkten ergänzen und den Stand von Mai 2023 erneuern.

**Abnahme:** Jeder bekannte Anbieter steht mit Leistungen oder mit genau einem Grund. Die Seite sagt, dass unbekannte Tarife nicht gezählt werden können.

### 63. Privathaftpflicht vollständig, danach weitere Sparten

- Alle freigegebenen Quellen der Privathaftpflicht auslesen und monatlich nachführen.
- Weitere Sparten erst nach E52. Je Sparte Merkmale, Musterantworten und Messung neu. Vorschlag für die Reihenfolge: Hausrat, Tierhalterhaftpflicht, Wohngebäude, Unfall, Rechtsschutz, Reise, Kraftfahrt, danach Personenversicherungen.

**Abnahme je Sparte:** Mindestens 95 Prozent der freigegebenen Dokumente sind ausgelesen oder mit Grund gekennzeichnet. Eine Stichprobe von 50 Angaben hat höchstens eine falsche. Eine geänderte Fassung erscheint spätestens nach einem Monat zur Auswertung.

## Woran das Ziel gemessen wird

„Alle Produkte“ lässt sich ohne amtliche Tarifliste nicht beweisen. Gemessen wird deshalb: Anteil der Anbieter mit mindestens einem vollständig erfassten Tarif, Anteil der bekannten Tarife mit Bedingungen und Zahl der Lücken je Grund. Welcher Anteil erreichbar ist, zeigt erst der Probelauf.

## Entscheidungen

| Nr. | Frage | Entscheidung | Vor Schritt |
| --- | --- | --- | --- |
| E46 | Darf die App `robots.txt`, Vorbehalt und Nutzungsbedingungen vor der Freigabe selbst lesen? | **Ja.** Nur diese Seiten und höchstens einmal im Monat. Sonst müsste eine Person jede Website von Hand durchsuchen | 57 |
| E47 | Wie lange bleiben ganze Dokumente gespeichert? | **Ja.** Bis die Angaben geprüft sind, höchstens 90 Tage danach. Dauerhaft bleiben Angaben, kurze Belege und Prüfsumme. Länger nur mit Erlaubnis des Anbieters | 57 |
| E48 | Wie tief werden Leistungen erfasst? | **Entschieden: Option C.** Das Datenmodell enthält alle Felder der vollen Erfassung (Gegenstand, Personen, Grenzen je Schaden, Person und Jahr, Selbstbeteiligung, Voraussetzungen, Ausschlüsse, Zusatzbausteine). Ein Tarif darf mit leeren Feldern gespeichert werden. Leere Felder bleiben als „nicht bekannt“ sichtbar. Gefüllt wird zuerst, was für den Vergleich zählt: Grenzen, Selbstbeteiligung, wichtigste Ausschlüsse. Voraussetzungen und Zusatzbausteine folgen ab Schritt 61 | 59 |
| E49 | Wer prüft die Musterantworten? | **Entschieden: Option A.** Du prüfst jede Angabe selbst. Kein Gesetz verlangt eine Person für das Auslesen öffentlicher Produktangaben. Die Prüfung von Hand ist eine Qualitätsentscheidung. Als Folgeschritt nach dem Probelauf: Vergleich zweier Modellfamilien, bei Widerspruch prüft eine Person. Die Trefferquote misst eine von Hand geprüfte Stichprobe | 60 |
| E50 | Womit wird ausgelesen? | **Entschieden:** Drei Wege stehen parallel zur Wahl. (1) Externes Modell per API, etwa Claude oder OpenAI. (2) Offenes Modell auf einem gemieteten Rechner. (3) Offenes Modell auf dem eigenen Rechner, nur wählbar, wenn dieser System und ein lokales Modell hat. Die Auswahl je Lauf prüft die Messung aus Schritt 60. Die Kostenobergrenze für die Miete ist noch offen. Die Auswahl zeigt je Weg einen Hinweis auf offene Rechtsprüfungen und Einschränkungen. Die Rechtsfrage zur Übermittlung ganzer Dokumente an externe Anbieter bleibt offen | 61 |
| E51 | Dürfen Anbieter angefragt oder Daten lizenziert werden? | **Entschieden:** Keine Anfragen an Anbieter und keine Lizenzdaten. Lücken bleiben sichtbar mit Grund. Geschlossen werden sie nur durch öffentlich zugängliche Dokumente, die über freigegebene Quellen oder manuellen Upload kommen | 62 |
| E52 | Wann folgen weitere Sparten? | **Entschieden:** Erst nach Abnahme der Privathaftpflicht (Schritt 63). Bis dahin gilt „vorerst keine weitere Sparte“ (AP-38) | 63 |

## Übergangslösung

Die Grundlagen stehen unter [Marktkatalog](../vertrag/marktkatalog.md#übergangslösung). Neu hinzu kommen Dokumente als Dateien neben `market.db`, in der nur Prüfsumme und Ablageort stehen. Ziel bleibt ein Objektspeicher. Auslöser ist mehr als 1 GB oder ein Betrieb mit mehreren Servern. Schnittstelle ist eine eigene Ablage mit den Funktionen Speichern, Lesen und Löschen. Bei der Übernahme werden Zahl und Prüfsummen verglichen.

## Risiken

- **Freigaben sind der Engpass.** Verbieten viele Anbieter den Abruf, bleibt der Bestand lückenhaft. Der Probelauf zeigt das früh. Anfragen und Lizenzdaten sind ausgeschlossen (E51), es gibt also keinen zweiten Weg zu diesen Lücken. Das Ziel „alle Produkte“ bleibt dort unerreichbar, wo Anbieter nichts veröffentlichen.
- **Rechtsfragen bleiben offen**, bis eine sachkundige Person sie prüft. Der Plan lässt sich mit von Hand geladenen Dokumenten auch dann teilweise nutzen. Auch für sie gelten Urheberrecht und Löschplan.
- **Bedingungen allein genügen nicht immer.** Grenzen stehen oft erst in der Leistungsübersicht oder im Versicherungsschein. Solche Angaben bleiben „nicht bekannt“.
- **Veröffentlichung** eines Vergleichs ist nicht Teil des Plans und braucht eine eigene Prüfung.
