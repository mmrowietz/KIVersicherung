# Öffentlicher Auftritt: Gestaltung und Antragsstrecke

Stand 26. Dezember 2026. **Status: umgesetzt** mit [Schritt 28](umsetzung-aenderungen.md). Eintrag `AP-35` im [Projektstand](../projektstand.md).

## Ablauf

Startseite und `#/antrag` bieten zwei gleichwertige Wege: **Neuen Antrag stellen** und **Antrag bestätigen**. `#/antrag` führt zur neuesten Tarifversion im Neugeschäft.

| Schritt | Inhalt |
| --- | --- |
| Angaben | Postleitzahl, Geburtsdatum, Haushalt, Beginn und Zahlweise. Nur hier werden sie eingegeben |
| Beitrag | Beitrag mit den Angaben, aus denen er folgt. Weiter zum Antrag, als [Angebot](../vertrag/angebote.md) speichern oder Angaben ändern |
| Person | Name, Anschrift, E-Mail und die Frage nach dem Kundenkonto. Die Postleitzahl kommt aus den Angaben |
| Unterlagen | [Unterlagen und Zustimmungen](../vertrag/vorvertragliche-unterlagen.md), unverändert |
| Ergebnis | Antragsnummer und das weitere Vorgehen |

- Die Angaben bleiben beim Vor- und Zurückgehen erhalten. Sie liegen nur im Speicher der Seite und gehen beim Neuladen verloren. Dauerhaft hält sie das Angebot fest.
- Nach dem Speichern läuft der Antrag über das Angebot. So entsteht daraus höchstens ein Antrag. Werden die Angaben geändert, gilt das gespeicherte Angebot nicht für den neuen Antrag.
- Ein Angebotslink steigt beim Schritt „Person“ ein.
- Die Berechnung nutzt das Alter bei Beginn, wie Unterlagen und Antrag. Jede Berechnung wird gespeichert.
- `#/nachweis` öffnet weiter die Bestätigung. Dort steht auch, was ohne Code gilt. Ein falscher Code führt zu derselben Meldung wie eine unbekannte Nummer.
- „Vertrag widerrufen“ steht auf jeder Seite im Menü und in der Fußzeile.

## Ziel 1: Gestaltung

- Der öffentliche Auftritt wirkt insgesamt gepflegter: klarere Hierarchie, einheitliche Abstände, verständliche Sprache, passende Bilder und Icons.
- Alle Seiten folgen einem gemeinsamen Gestaltungssystem, das auch Portal und interne Webapp nutzen. Abweichungen sind begründet.
- Die Gestaltung erfüllt die Barrierefreiheit (Tastatur, Kontrast, Beschriftung, Lesereihenfolge). Maßstab ist das Barrierefreiheitsstärkungsgesetz (BFSG), siehe [KI-Beratung](../ki/ki-beratung-chatbot.md) und [Rechtsfragen](../ki/rechtsfragen-ki-chatbot.md), Frage F1.
- Der Auftritt ist auf Handy und Desktop geprüft.
- Die Gestaltung ändert keine Pflichtinhalte, Widerrufshinweise, Rechtsbehelfshinweise oder Fristen. Diese bleiben in jeder Fassung unverändert.

## Ziel 2: Antrag bestätigen als Teil der Antragsstrecke

- Die Antragsstrecke beginnt mit einer Wahl:
  - **Neuen Antrag stellen:** Tarifdaten eingeben wie bisher,
  - **Antrag bestätigen:** Antragsnummer und Code aus dem Brief eingeben.
- Beide Wege führen in dieselbe Strecke, damit der Kunde nicht zwischen zwei Verfahren wechseln muss. Die Bestätigung erfolgt auf derselben Seitenfolge und mit denselben Schritten wie bisher (Beginn, Beitrag, Zustimmung).
- Die Entscheidung über den Abschluss bleibt bei den bestehenden Regeln ([automatischer Abschluss](../vertrag/automatischer-abschluss.md)). Die Strecke ändert nur die Einstiegsführung.
- Der eigene Menüpunkt entfällt. Die Adresse `#/nachweis` öffnet weiter die Bestätigung, damit Verweise gültig bleiben.
- Wer keinen Code hat, erfährt, wo er steht und was ohne Bestätigung geschieht.
- Beitrag berechnen, Angebot speichern und Antrag stellen werden eine Strecke. Heute gibt der Kunde seine Tarifdaten im Antrag erneut ein.

## Architektur

- `webapp/public-site/`: `entry.mjs` (Startseite, Einstieg, Bestätigung), `application.mjs` (Strecke), `offers.mjs` (Angebotslink), `progress.mjs` (Schrittanzeige), `navigation.mjs` (Menü und Seitentitel), `index.mjs` (Verteilung).
- Die Schnittstellen zur Bestätigung sind unverändert. `POST /api/public/products/quote` nimmt zusätzlich den Beginn entgegen.
- Die Produktseite zeigt Leistungen und führt zur Strecke. Der eingebettete Rechner dort ist entfallen.
- Bedienelemente tragen Schlüssel aus dem [Elementkatalog](../vertrag/elementkatalog.md).
- Symbole und Bild sind eigene Vektorgrafiken im Quelltext.

## Abnahme

| Kriterium | Nachweis |
| --- | --- |
| Beide Wege auf Startseite und Einstieg, keine doppelte Eingabe | `tests/public-application.test.mjs`, Durchlauf im Browser |
| Derselbe Beitrag vor dem Antrag und in den Unterlagen | `tests/test_angebote.py` |
| Falscher Code gibt keine Daten preis | Durchlauf im Browser |
| Text der Zustimmungen unverändert | Vergleich mit fester Vorlage in `tests/public-application.test.mjs` |
| Kontrast (4,5:1, große Schrift und Rahmen 3:1), Beschriftung, Überschriften, doppelte Kennungen, Größe der Bedienflächen | Eigenes Prüfskript im Browser über die öffentlichen Seiten |
| Tastatur | Berechnen und Angebot speichern ohne Maus. Der Fokus springt je Schritt auf die Überschrift |
| Handy (375 Pixel) und Desktop | Kein seitliches Scrollen, Sichtprüfung |

Das Prüfskript ersetzt keine Prüfung mit einem Screenreader oder nach BFSG. Beides steht aus.

## Zusammenhang mit anderen Plänen

- **Messbarkeit ([AP-27](experimente-kundenverhalten.md)):** Gestaltungsvarianten des öffentlichen Auftritts sind nur mit dem dort beschriebenen Register zulässig. Pflichtinhalte bleiben geschützt.
- **Chatbot ([AP-28](../ki/ki-beratung-chatbot.md)):** Ein Einstieg in den Chat kann später neben den beiden Wegen stehen. Der Chat ändert keinen Antrag.

## Entscheidungen

1. **Reihenfolge: entschieden.** Die Wahl steht am Anfang, als Alternative zur Eingabe der Tarifdaten.
2. **Umfang der Gestaltung:** Nach Vorschlag umgesetzt: Startseite und Antragsstrecke. Kopf- und Fußzeile, Farben und Eingabefelder gelten für alle öffentlichen Seiten. Produktübersicht, Widerruf und Zugang sind sonst unverändert.
3. **Bildsprache:** Vorerst eigene Vektorgrafiken ohne fremde Lizenz.
4. **Sprache:** Einfach und verständlich. Offen ist eine zusätzliche Fassung in leichter Sprache.

## Nicht im Umfang

- Neue Produkte oder Preise im öffentlichen Auftritt.
- Änderungen an Pflichtinhalten, Fristen und Hinweisen.
- Änderungen am Abschluss selbst.
