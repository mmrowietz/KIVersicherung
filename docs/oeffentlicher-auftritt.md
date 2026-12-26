# Öffentlicher Auftritt: Gestaltung und Antragsstrecke

Stand 26. Dezember 2026. **Status: Entwurf, noch nicht freigegeben.** Eintrag `AP-35` in der [Änderungsplanung](aenderungsplanung.md). Umgesetzt wird nichts.

## Ist-Stand (geprüft im Code)

- Der öffentliche Auftritt liegt in `webapp/public-site/`: `index.mjs` (Startseite, Antragsstrecke, Seite „Antrag bestätigen“), `offers.mjs` und `withdrawal.mjs` (öffentlicher Widerruf).
- „Antrag bestätigen“ ist eine eigene Seite. Sie ist nicht Teil der normalen Antragsstrecke. Der Kunde öffnet sie über den Menüpunkt `#/nachweis` und gibt Antragsnummer und Code aus dem Brief ein ([automatischer Abschluss](automatischer-abschluss.md)).
- Die Gestaltung teilt Stil und Komponenten mit dem Kundenportal und der internen Webapp, ist aber für den öffentlichen Auftritt nicht eigenständig gepflegt.

## Ziel 1: Gestaltung

- Der öffentliche Auftritt wirkt insgesamt gepflegter: klarere Hierarchie, einheitliche Abstände, verständliche Sprache, passende Bilder und Icons.
- Alle Seiten folgen einem gemeinsamen Gestaltungssystem, das auch Portal und interne Webapp nutzen. Abweichungen sind begründet.
- Die Gestaltung erfüllt die Barrierefreiheit (Tastatur, Kontrast, Beschriftung, Lesereihenfolge). Maßstab ist das Barrierefreiheitsstärkungsgesetz (BFSG), siehe [KI-Beratung](ki-beratung-chatbot.md) und [Rechtsfragen](rechtsfragen-ki-chatbot.md), Frage F1.
- Der Auftritt ist auf Handy und Desktop geprüft.
- Die Gestaltung ändert keine Pflichtinhalte, Widerrufshinweise, Rechtsbehelfshinweise oder Fristen. Diese bleiben in jeder Fassung unverändert.

## Ziel 2: Antrag bestätigen als Teil der Antragsstrecke

- Die Antragsstrecke beginnt mit einer Wahl:
  - **Neuen Antrag stellen:** Tarifdaten eingeben wie bisher,
  - **Antrag bestätigen:** Antragsnummer und Code aus dem Brief eingeben.
- Beide Wege führen in dieselbe Strecke, damit der Kunde nicht zwischen zwei Verfahren wechseln muss. Die Bestätigung erfolgt auf derselben Seitenfolge und mit denselben Schritten wie bisher (Beginn, Beitrag, Zustimmung).
- Die Entscheidung über den Abschluss bleibt bei den bestehenden Regeln ([automatischer Abschluss](automatischer-abschluss.md)). Die Strecke ändert nur die Einstiegsführung.
- Der eigene Menüpunkt entfällt. Die Adresse `#/nachweis` öffnet weiter die Bestätigung, damit Verweise gültig bleiben.
- Wer keinen Code hat, erfährt, wo er steht und was ohne Bestätigung geschieht.
- Beitrag berechnen, Angebot speichern und Antrag stellen werden eine Strecke. Heute gibt der Kunde seine Tarifdaten im Antrag erneut ein.

## Architektur

- `webapp/public-site/index.mjs`: Wahl am Anfang der Antragsstrecke, Seite „Antrag bestätigen“ wird ein Schritt dieser Strecke.
- Die Schnittstellen zur Bestätigung bleiben unverändert (`confirm_start` und die Routen des automatischen Abschlusses).
- Gestaltung: gemeinsames Stylesheet und Komponenten, geprüft mit einem Gestaltungsbericht je Seite.

## Abnahme (Entwurf)

- Die Startseite zeigt die Wahl „neuer Antrag“ und „Antrag bestätigen“. Beide Wege erreichen die Zustimmung zum Beginn.
- Ein Test mit falschem Code führt zu einer klaren Meldung, ohne Daten preiszugeben.
- Pflichtinhalte und Hinweise sind in jeder Fassung identisch. Ein Test vergleicht sie mit der Vorlage.
- Alle Seiten bestehen eine automatische Barrierefreiheitsprüfung und eine Tastaturbedienung.
- Die Seiten sind auf Handy und Desktop geprüft.
- Die Dokumentation der Antragsstrecke ([Neuantragsstrecke](neuantragsstrecke.md)) und diese Datei sind aktualisiert.

## Zusammenhang mit anderen Plänen

- **Messbarkeit ([AP-27](experimente-kundenverhalten.md)):** Gestaltungsvarianten des öffentlichen Auftritts sind nur mit dem dort beschriebenen Register zulässig. Pflichtinhalte bleiben geschützt.
- **Chatbot ([AP-28](ki-beratung-chatbot.md)):** Ein Einstieg in den Chat kann später neben den beiden Wegen stehen. Der Chat ändert keinen Antrag.

## Offene Entscheidungen

1. **Reihenfolge: entschieden.** Die Wahl steht am Anfang, als Alternative zur Eingabe der Tarifdaten.
2. **Umfang der Gestaltung:** Nur Startseite und Antragsstrecke zuerst, oder der gesamte öffentliche Auftritt auf einmal? Vorschlag: zuerst Startseite und Antragsstrecke.
3. **Bildsprache:** Eigene Bilder oder lizenzierte Bilder? Die Lizenz ist zu prüfen.
4. **Sprache:** Bleibt die Sprache einfach und verständlich, oder wird sie zusätzlich in leichter Sprache angeboten?

## Nicht im Umfang

- Neue Produkte oder Preise im öffentlichen Auftritt.
- Änderungen an Pflichtinhalten, Fristen und Hinweisen.
- Änderungen am Abschluss selbst.
