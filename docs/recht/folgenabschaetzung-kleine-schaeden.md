# Folgenabschätzung: kleine Schäden nach Regel

**Entwurf** vom 1. Januar 2027, erstellt von Claude Opus 5.6, für die Regel `kleinschaden-demo-v2`, ergänzt am 2. Januar 2027. Er ist weder anwaltlich noch durch einen Datenschutzbeauftragten geprüft. Ohne diese Prüfung darf die Regel nicht mit echten Kunden starten. Aufbau nach Art. 35 Abs. 7 DSGVO. Den Ablauf beschreibt [Kleine Schäden nach Regel](../schaden/kleine-schaeden.md).

## Verarbeitung und Zweck

Die Regel vergleicht die Angaben des Kunden mit Vertrag, Schadendialog und anderen Schäden. Sie sagt kleine Sachschäden voll zu oder gibt sie an eine Person. Zweck ist eine schnelle Leistung und der Schutz vor doppelten Forderungen.

| Daten | Herkunft | Aufbewahrung |
| --- | --- | --- |
| Forderung, Rechnung, Beleg, Empfänger, Verantwortung, Beteiligung eines Kindes | Kunde, freiwillig | wie der Schaden |
| Ergebnis der Regel mit Gründen | Regel | wie der Schaden |
| Auffälligkeit: gleiche Datei, gleiche Rechnung, gleicher Tag | Vergleich aller Schäden mit offener Entscheidung, auch ohne bestätigte Forderung | 180 Tage, zutreffende ein Jahr nach der Prüfung |

Betroffen sind Kunden, geschädigte Personen und Aussteller der Rechnungen. Rechtsgrundlage für Prüfung und Zahlung ist der Vertrag (Art. 6 Abs. 1 Buchst. b DSGVO), für Daten der Geschädigten und für den Vergleich das berechtigte Interesse (Buchst. f).

## Notwendigkeit und Verhältnismäßigkeit

- Die Regel nutzt nur Angaben, die auch eine Person für die Entscheidung braucht. Herkunft, Wohnort, Alter und Schadenhäufigkeit zählen nicht.
- Sie berechnet keinen Wert über eine Person und enthält keine KI.
- Die Bestätigung ist freiwillig. Ohne sie prüft eine Person.
- Volle Zusagen erlaubt § 37 Abs. 1 Nr. 1 BDSG ohne Person. Nachteile entscheidet immer eine Person, siehe Gutachten B17 und N10.

## Risiken und Maßnahmen

| Risiko für Betroffene | Maßnahme | Verbleibendes Risiko |
| --- | --- | --- |
| Falscher Verdacht durch eine harmlose Übereinstimmung | Nur nachprüfbare Tatsachen, keine Ablehnung durch die Regel, Anhörung vor „Trifft zu“, keine Kürzung oder Ablehnung bei offenem Hinweis, Klärung in 14 Tagen, Messung der Fehlalarme mit Abschaltung durch die Geschäftsleitung, Löschfristen | gering: der Kunde wartet länger |
| Zusage trotz Personenschaden, Gesundheitsangaben oder Kind | Schadenart, Wortliste im Freitext, ausdrückliche Frage nach Kindern | mittel: Umschreibungen können durchrutschen, Stichprobe nötig |
| Anerkennung gegen den Willen des Kunden | Verantwortung wird ausdrücklich gefragt, wer bestreitet, kommt zu einer Person | gering |
| Folgen einer Zusage für den Vertrag, etwa Kündigung nach dem Schaden | Gleiche Folgen wie bei einer Entscheidung durch eine Person | gering, im Hinweistext nicht genannt |
| Zahlung an eine falsche Person | Name muss zur Meldung passen, Sanktionsprüfung, feste Grenzen | mittel, bis Kontoinhaber geprüft werden |
| Mitarbeitende folgen der Regel ungeprüft | In Stufe 1 bleibt das Ergebnis bis zur Entscheidung verborgen | gering |
| Unzulässiger Zugriff auf Belege | Zugriff nur für eigene Schäden und Mitarbeitende, Prüfung jeder Datei | gering |

## Offen vor dem Start

1. Stellungnahme des Datenschutzbeauftragten und fachliche Prüfung des Testbestands.
2. Information der geschädigten Personen nach Art. 14 DSGVO.
3. Entscheidung, ob der Hinweis auch das Kündigungsrecht nach dem Schaden nennt.
4. Prüfung, ob der Vergleich aller Schäden ohne freiwillige Bestätigung verhältnismäßig ist.
5. Festlegung, wie viele verglichene Fälle aus Stufe 1 für die Freigabe genügen.
