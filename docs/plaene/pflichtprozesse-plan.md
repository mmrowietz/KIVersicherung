# Pflichtprozesse für einen echten Betrieb

Plan zu Schritt 55. Er teilt die Prozesse auf, die das Gesetz verlangt und die in der App fehlen. Grundlage sind die [Gutachten N1 bis N25](../recht/automatisierungsgutachten.md). Den Stand je Schritt zeigt der [Projektstand](../projektstand.md).

## Ziel und Grenzen

- Jeder Teil bildet eine gesetzliche Pflicht so ab, dass Regeln vorbereiten, rechnen und erinnern. Eine Person handelt nur dort, wo eine Vorschrift es verlangt.
- Die App bleibt eine Demo. Sie sendet nichts an Behörden. Meldungen werden vorbereitet und ihre Abgabe wird eingetragen.
- Die Gutachten sind nicht juristisch geprüft. Vor einem echten Betrieb braucht jeder Teil eine anwaltliche Prüfung.

## Reihenfolge

Leitung und Zuständige kommen zuerst, weil spätere Teile Beschlüsse und benannte Personen brauchen. Danach folgen Vorfälle, weil deren Fristen in Stunden laufen.

| Schritt | Inhalt | Gutachten | Umfang | Braucht | Modell und Aufwand |
| --- | --- | --- | --- | --- | --- |
| 74 | Schlüsselfunktionen und Beschlüsse der Geschäftsleitung, lesende Rolle für die Revision | N18 | M | 47 | Opus 5.6, hoch: Rechte und Gewaltenteilung |
| 75 | IT-Vorfälle und Datenpannen mit Fristen, Entwürfen und Schreiben | N20, N21 | L | 74 | Opus 5.6, hoch: Fristen und Einstufung |
| 76 | IT-Betrieb: Sicherung und Wiederherstellung, zweiter Faktor für Mitarbeitende, Systemverzeichnis, Notfallplan, Dienstleister | N20, N19 | L | 74, 75 | Opus 5.6, hoch: Sicherheit der Anmeldung |
| 77 | Datenschutz-Nachweise: Verzeichnis der Verarbeitungen, Folgenabschätzung, Löschplan | N21, N25 | M | 74 | Sonnet 5.6, mittel: überwiegend aus vorhandenen Katalogen |
| 78 | Produkt- und Tariffreigabe mit Zielmarkt, Kennzahlen und Stellungnahme | N1, N2 | L | 74 | Opus 5.6, hoch: sperrt den Verkauf |
| 79 | Falsche Angaben, Gefahrerhöhung, Wegfall des Risikos | N5, N6 | L | 75 | Opus 5.6, hoch: Fristen und Rechte der Kunden |
| 80 | Personenschäden, Renten, Großschäden und Sachverständige | N9, N8 | L | 74 | Opus 5.6, hoch: Gesundheitsdaten |
| 81 | Rückgriff bei Dritten und Betrugshinweise | N7, N10 | M | 80 | Opus 5.6, mittel: baut auf Forderungen und Schadenregeln auf |
| 82 | Reserven, Solvabilität, Berichte der Schlüsselfunktionen und an die Aufsicht | N12, N17, B32 | L | 74, 78 | Opus 5.6, hoch: Rechenregeln |

**Nicht enthalten:** Vertrieb und Vermittler (N3, N4), Rückversicherung, Kapitalanlage, Steuern und Abschluss (N13 bis N16), Hinweisgeberstelle und Werbung (N23, N24) sind Prozesse des Unternehmens außerhalb der App. Regeln für KI (N22) gehören zu den Schritten 64 bis 73. Sanktionen (N11) laufen seit Schritt 51.

## 74. Schlüsselfunktionen und Beschlüsse

**Wo eine Person nötig ist:** Wesentliche Entscheidungen brauchen zwei leitende Personen (§ 23 VAG in der Auslegung der BaFin, Gutachten N18). Für jede Schlüsselfunktion steht eine natürliche Person ein (§§ 24, 26, 29, 30, 31 VAG). Datenschutzbeauftragte sind ebenfalls Personen (Art. 37 DSGVO, § 38 BDSG).

**Abnahme:**

1. Ein Beschluss gilt erst, wenn zwei verschiedene Mitglieder der Geschäftsleitung zustimmen. Eine Ablehnung beendet ihn. Wortlaut und Prüfsumme ändern sich danach nicht mehr.
2. Risikocontrolling, Compliance, Versicherungsmathematik, Revision und Datenschutz werden per Beschluss mit Person, Vertretung, Beginn und Nachweis der Eignung besetzt. Frühere Besetzungen bleiben sichtbar.
3. Über die eigene Bestellung stimmt niemand ab.
4. Die Revision verträgt sich mit keiner anderen Funktion, Vertretung oder Rolle. Der Datenschutz verträgt sich nicht mit Geschäftsleitung, Verwaltung und Technik. Das wird beim Vorschlag und bei jeder Zustimmung geprüft. Spätere Widersprüche durch geänderte Rollen zeigt die Seite an.
5. Die Rolle `audit` liest in der internen Steuerung, im Technischen Arbeitsplatz und in der Kontenverwaltung alles und ändert nichts. Sie steht allein, gilt höchstens 365 Tage und braucht eine zweite Freigabe.
6. Die Anzeige an die zuständige Behörde wird mit Tag eingetragen. Bis dahin steht sie im Arbeitskorb.

**Umgesetzt am 1. Januar 2027**, siehe [Leitung und Schlüsselfunktionen](../betrieb/schluesselfunktionen.md).

## 75. IT-Vorfälle und Datenpannen

**Wo eine Person nötig ist:** Ob für Betroffene ein Risiko besteht, beurteilt der Verantwortliche (Art. 33, 34 DSGVO). Die Einstufung als schwerwiegend folgt festen Schwellen (Art. 18 DORA), ob sie erreicht sind, stellt aber eine Person fest. Erkennen, Rechnen, Entwerfen und Erinnern erledigen Regeln.

**Abnahme:**

1. Jede Meldung hält den Zeitpunkt der Kenntnis fest. Ab dann laufen die Fristen auf die Stunde genau.
2. Aus den erfüllten Merkmalen schlägt die Regel vor, ob der Vorfall schwerwiegend ist. Die Person entscheidet mit Begründung. Jede Einstufung bleibt erhalten.
3. Fristen an die Finanzaufsicht: Erstmeldung 4 Stunden nach der Einstufung, spätestens 24 Stunden nach Kenntnis. Zwischenmeldung 72 Stunden nach der Erstmeldung. Abschlussmeldung einen Monat nach der letzten Zwischenmeldung.
4. Frist an die Datenschutzaufsicht: 72 Stunden ab Kenntnis bei einem Risiko. Ohne Risiko bleibt die Begründung gespeichert.
5. Nach einem Drittel, zwei Dritteln und fünf Sechsteln jeder Frist entsteht eine Erinnerung. Bei 72 Stunden sind das 24, 48 und 60 Stunden.
6. Je Meldung entsteht ein Entwurf mit den Pflichtangaben. Fehlendes ist markiert. Mit offenen Markierungen lässt sich die Abgabe nicht eintragen. Eine verspätete Abgabe braucht eine Begründung.
7. Betroffene Kunden erhalten ein Schreiben in einfacher Sprache, jeder höchstens einmal je Vorfall.
8. Ein Vorfall schließt erst, wenn alle nötigen Meldungen und Schreiben erledigt sind. Bei hohem Risiko ohne Schreiben ist ein Grund nach Art. 34 Abs. 3 DSGVO nötig.
9. Eine Regel erkennt auffällig viele gescheiterte Anmeldungen und legt einen Vorfall ohne Namen an.

**Quellen außerhalb der Rechtsdatenbank:** Die Fristen stehen in Art. 5 der Delegierten Verordnung (EU) 2025/301, die Pflichtangaben in Art. 1 bis 4, die Schwellen in Art. 1 bis 9 der Delegierten Verordnung (EU) 2024/1772. Beide wurden am 1. Januar 2027 auf EUR-Lex im Wortlaut gelesen. Sie sollen in Schritt 76 in die Rechtsdatenbank.

**Umgesetzt am 1. Januar 2027**, siehe [Vorfälle und Datenpannen](../betrieb/vorfaelle.md).

## 76. IT-Betrieb und Notfall

**Wo eine Person nötig ist:** Das Leitungsorgan genehmigt Strategie und Notfallplan (Art. 5 DORA).

**Abnahme:**

1. Sicherungen entstehen täglich von selbst und liegen getrennt vom Bestand. Jede Woche stellt ein Lauf eine Sicherung zur Probe wieder her und vergleicht sie.
2. Mitarbeitende melden sich mit einem zweiten Faktor an (E66).
3. Das Systemverzeichnis entsteht aus Code und Konfiguration: Datenbanken, Schnittstellen, Dienstleister, Abhängigkeiten.
4. Der Notfallplan ist ein Beschluss nach Schritt 74 und wird jährlich neu vorgelegt.
5. Ausgliederungen stehen mit beauftragter Person im Verzeichnis (§ 32 VAG, Art. 28 DORA).
6. Die beiden Delegierten Verordnungen stehen in der Rechtsdatenbank.

**Umgesetzt am 1. Januar 2027**, siehe [IT-Betrieb und Notfall](../betrieb/it-betrieb.md) und [Zweiter Faktor](../kunden/zugriff-und-konten.md#zweiter-faktor).

## 77. Datenschutz-Nachweise

**Wo eine Person nötig ist:** Der Verantwortliche bestätigt Verzeichnis und Folgenabschätzung und holt den Rat der Datenschutzbeauftragten ein (Art. 30, 35 DSGVO).

**Abnahme:** Das Verzeichnis der Verarbeitungen entsteht aus Vorgangskatalog, Datenbestandskatalog und Personenbezugskatalog. Eine neue Verarbeitung fällt beim Test auf. Automatische Entscheidungen laufen in neuen Beständen erst nach gespeicherter Folgenabschätzung. Der Löschplan nennt je Datenart Frist und Vorschrift.

**Umgesetzt am 1. Januar 2027**, siehe [Datenschutz-Nachweise](../recht/datenschutz-nachweise.md).

## 78. Produkt- und Tariffreigabe

**Wo eine Person nötig ist:** Zwei leitende Personen geben jedes Produkt und jede wesentliche Änderung frei (§ 23 Abs. 1a VAG). Die Versicherungsmathematik nimmt Stellung (§ 31 Abs. 2 VAG).

**Abnahme:** Ohne gültige Freigabe entsteht für eine Produktversion kein neues Angebot, bestehende Verträge laufen weiter. Gespeichert sind Zielmarkt, Vertriebsweg, Prüfung des Tarifs und Stellungnahme. Kennzahlen je Produkt entstehen von selbst, eine Regel verlangt bei Abweichung oder nach einem Jahr eine neue Prüfung.

**Umgesetzt am 1. Januar 2027**, siehe [Produkt- und Tariffreigabe](../vertrag/produktfreigabe.md).

## 79. Falsche Angaben und Gefahrerhöhung

**Umgesetzt am 1. Januar 2027**, siehe [Falsche Angaben, Gefahrerhöhung und Wegfall des Risikos](../vertrag/anzeigepflicht.md).

**Wo eine Person nötig ist:** Rücktritt, Kündigung und Anfechtung wirken gegen den Kunden und brauchen die Bewertung seines Verschuldens (§§ 19 bis 22 VVG, Art. 22 DSGVO).

**Abnahme:** Der Tag der Kenntnis ist gespeichert, die Monatsfrist (§ 21 VVG) läuft sichtbar. Der Kunde wird vorher angehört. Eine Regel berechnet Folgen und Schreiben. Den Wegfall des Risikos meldet der Kunde im Portal.

## 80. Personenschäden, Renten und Großschäden

**Umgesetzt am 1. Januar 2027**, siehe [Personenschäden, Großschäden, Renten und Sachverständige](../schaden/personenschaeden-renten.md).

**Wo eine Person nötig ist:** Über Personenschäden entscheidet immer eine Person (Gutachten N9).

**Abnahme:** Gesundheitsdaten liegen getrennt und sind nur für Zuständige lesbar, jeder Zugriff wird protokolliert. Schäden über der Grenze (E67) brauchen zwei leitende Personen. Renten laufen nach Plan und werden regelmäßig geprüft. Sachverständige erhalten nur die nötigen Angaben.

## 81. Rückgriff und Betrugshinweise

**Umgesetzt am 2. Januar 2027**, siehe [Rückgriff bei Dritten und Betrugshinweise](../schaden/rueckgriff.md).

**Wo eine Person nötig ist:** Ein Betrugshinweis darf nie allein zur Ablehnung führen (Art. 22 DSGVO). Rückgriffe nutzen den vorhandenen Ablauf für eigene Forderungen.

**Abnahme:** Nach jeder Zahlung prüft eine Regel, ob ein Dritter haftet (§ 86 VVG). Hinweise nennen die auslösenden Tatsachen, haben eine Löschfrist und werden auf Fehlalarme gemessen.

## 82. Reserven, Solvabilität und Berichte

**Wo eine Person nötig ist:** Die Leitung genehmigt Berichte an die Aufsicht, die Versicherungsmathematik überwacht die Rückstellungen (§§ 31, 43 VAG).

**Abnahme:** Rückstellungen entstehen nach versionierten Regeln mit Rückvergleich. Die Solvabilität wird mit der Standardformel überschlagen und als Näherung gekennzeichnet. Jede Schlüsselfunktion legt mindestens jährlich einen vorbereiteten Bericht vor.

## Offene Entscheidungen

| Nr. | Frage | Vorschlag | Betrifft |
| --- | --- | --- | --- |
| E66 (entschieden am 1. Januar 2027) | Welcher zweite Faktor für Mitarbeitende? | Code aus einer Authenticator-App, weil er ohne Kosten und Zusatzgerät funktioniert | 76 |
| E67 | Ab welcher Höhe ist ein Schaden ein Großschaden? | 50.000 Euro | 80 |

Die Gutachten empfehlen als Rückfall eine automatische Erstmeldung kurz vor Ablauf der 72 Stunden. Das setzt einen echten Meldeweg voraus und bleibt deshalb außen vor.

## Übergangslösungen

| Heute | Zielsystem | Auslöser | Schnittstelle | Übernahme der Daten | Abnahme des Wechsels |
| --- | --- | --- | --- | --- | --- |
| Abgabe einer Meldung wird eingetragen | Meldeportale der BaFin und der Datenschutzaufsicht | Echter Betrieb | `incident_store.submit` | Gespeicherte Meldungen bleiben, neue erhalten das Zeichen der Behörde | Testmeldung im Testsystem der Behörde wird angenommen |
| Regel für Anmeldungen prüft stündlich in der App | Zentrale Überwachung von Protokollen | Mehr als ein Server | `incident_store.detect` | Keine, Vorfälle bleiben in der App | Ein nachgestellter Angriff erzeugt genau einen Vorfall |
| Erinnerungen stehen auf der Seite und im Arbeitskorb | Rufbereitschaft mit Anruf oder Nachricht | Echter Betrieb | `incident_store.remind` | Keine | Eine Testerinnerung erreicht die Bereitschaft nachts |
