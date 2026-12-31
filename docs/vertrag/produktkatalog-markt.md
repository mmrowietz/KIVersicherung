# Produktkatalog des Versicherungsmarktes, Leistungsvergleich und Preiszuordnung

Stand 26. Dezember 2026. **Status:** Katalog, Quellenregister und Leistungsvergleich sind umgesetzt, siehe [Marktkatalog](marktkatalog.md). Nachbau und Preiszuordnung sind an [künstlichen Tarifen](produktentwicklung.md) erprobt, Marktpreise bleiben Entwurf. Eintrag `AP-30` im [Projektstand](../projektstand.md).

## Ziel

1. **Produktkatalog:** Produkte am Markt, erfasst mit Anbieter, Sparte, Leistungen, Bedingungen und Quelle. Er dient der Produktentwicklung.
2. **Leistungsvergleich:** Ein Vergleich in der Webapp zeigt Leistungen nebeneinander, zunächst intern.
3. **Preise:** Perspektivisch hängen an jedem Marktprodukt Preise, die aus Angeboten mit festen Eingaben stammen. Tarife lassen sich dann nachbauen oder als Vergleich nutzen.
4. **Preiszuordnung:** Aus der Kombination von Leistungen und Preisen soll sich abschätzen lassen, welcher Preis auf welche Leistung entfällt.

## Was schon existiert

- Preise je Tarif berechnen sich aus Eingaben: `backend/modules/products/pricing.py` nennt Postleitzahl, Geburtsdatum, Alter, Familienstand und Kinder.
- Versicherungssteuer ist modelliert: `backend/modules/products/insurance_tax.py`.
- Leistungen sind mit Grenzen beschrieben, aber ohne Preis ([Zuordnung zu Leistungen](../schaden/leistungszuordnung-schaden.md)).
- Die Rechtsdatenbank prüft Quellen vor der Anbindung und führt ein Register mit Nutzungsbedingungen und `robots.txt`. Dieses Muster wird übernommen ([Rechtsdatenbank](../recht/rechtsdatenbank.md), Abschnitt „Geprüfte Quellen“).

## Quellen

| Quelle | Inhalt | Zugang | Vorläufige Einordnung |
| --- | --- | --- | --- |
| Produktinformationsblätter (IPID, nur Überblick ohne genaue Grenzen) | Standardisierte Leistungsbeschreibung je Produkt | öffentlich abrufbar, wo der Anbieter sie veröffentlicht | zuerst prüfen, wenig Aufwand, gute Basis |
| Bedingungen der Anbieter | Leistungen, Ausschlüsse, Grenzen | öffentlich, oft als PDF | Text ist urheberrechtlich geschützt, Fakten nicht |
| Vergleichsportale | Tarife und Preise je Profil | Web, teils Schnittstellen | Nutzungsbedingungen streng, Angebot an Schnittstellen prüfen |
| Tarifrechner der Anbieter | Preis je eingegebenem Profil | Web-Formular | Nur mit synthetischen Profilen, siehe unten |

Jede Quelle erhält vor dem ersten Abruf eine Prüfung: Nutzungsbedingungen, `robots.txt` (Befund und Entscheidung), Schnittstellen, Abrufgrenzen, Lizenz für Speicherung und Auswertung. Ergebnis und Datum stehen im Register. Eine Quelle ohne Freigabe wird nicht abgerufen.

## Grundsätze

1. **Keine Umgehung:** `robots.txt` ist keine automatische Grenze. Ob eine Quelle sie berücksichtigt, wird je Quelle geprüft und freigegeben. Ein Abruf, den die Quelle ausdrücklich untersagt, findet nicht statt. Bot-Schutz wird nicht aktiv umgangen. Abrufe werden so getaktet, dass er nicht ausgelöst wird, etwa durch Abrufgrenzen je Quelle.
2. **Keine echten Personen:** Tarifrechner bekommen nur synthetische Profile. Echte Kundendaten werden nie in fremde Formulare eingegeben.
3. **Rohdaten archivieren:** Jeder Abruf wird mit Quelle, Zeitpunkt, Prüfsumme und Originalinhalt gespeichert. So bleibt eine Auswertung nachvollziehbar, auch wenn die Quelle sich ändert.
4. **Historisieren:** Preise und Leistungen gelten für einen Zeitpunkt und ein Eingabeprofil. Frühere Stände bleiben erhalten.
5. **Fakten, keine Texte kopieren:** Preise und Leistungsmerkmale werden strukturiert erfasst. Wörtliche Übernahme fremder Bedingungstexte ist nicht vorgesehen.
6. **Trennung vom Bestand:** Marktdaten liegen in einer eigenen Datenbank (`market.db`), getrennt von Vertrags- und Kundendaten.

## Preiszuordnung: was sich ableiten lässt und was nicht

Ein Marktpreis setzt sich aus mehreren Teilen zusammen:

Preis = Risikoprämie (abhängig von Leistungen und Profil) + Verwaltungskosten + Vertriebskosten und Provision + Versicherungssteuer + Zuschläge und Rabatte

Aus Angeboten sieht man nur die Summe. Ob eine Leistung 10 oder 20 Euro kostet, lässt sich aus einem einzelnen Preis nicht trennen. Daraus folgt:

- **Eingaben festhalten:** Jeder Preis gehört zu einem festen Profil (Postleitzahl, Alter, Familienstand, Kinder, Deckungssumme, Selbstbeteiligung, Zahlweise). Ohne diese Angabe ist der Preis nicht vergleichbar.
- **Kontrollierte Variation:** Mehrere Profile und Leistungsvarianten werden systematisch abgefragt, damit sich der Einfluss einzelner Leistungen zeigen lässt.
- **Schätzung mit Unsicherheit:** Die Zuordnung ist ein Regressionsproblem mit Annahmen. Die Ergebnisse sind Schätzungen mit Bandbreite, keine Fakten.
- **Varianten desselben Anbieters:** Am meisten sagt der Unterschied zwischen zwei Tarifen eines Anbieters beim selben Profil. Kosten, die beide gleich treffen, fallen dabei heraus. Vergleiche zwischen Anbietern vermischen Leistung, Kosten und Preisstrategie.
- **Prüfung mit erfundenen Tarifen:** Auch im eigenen Tarif haben Leistungen keinen eigenen Preis. Er trennt nur Schadenkosten und Fixkosten. Die Methode wird deshalb an künstlichen Tarifen geprüft, deren Preis je Leistung vorgegeben ist.
- **Pakete:** Treten Leistungen nur gemeinsam auf, lässt sich nur der Preis des Pakets schätzen. Die Auswertung sagt das, statt einen Einzelpreis zu erfinden.
- **Eigene Schadendaten:** Die [Zuordnung von Schäden zu Leistungen](../schaden/leistungszuordnung-schaden.md) liefert später Schadenkosten je Leistung. Erst sie erlauben eine Gegenprobe zur Marktschätzung.
- **Unbekannte Kostenanteile:** Verwaltungskosten, Provisionen, Rückversicherung und Gewinnmarge sind nicht beobachtbar. Sie bleiben Annahmen mit eigener Quelle und Unsicherheit, bis eigene Kostendaten vorliegen. Sie werden nie stillschweigend in eine Leistung eingerechnet.
- **Tarifeingaben:** Zu jedem Markttarif müssen die dort verwendeten Eingaben erfasst werden. Sie sind Teil des Vergleichs. Ein Vergleich ohne gleiche Eingaben ist nicht zulässig.

## Nachbau von Tarifen

Vorgabe: Tarife werden als Rechenmodell nachgebaut, das aus den Eingaben des Tarifs den Beitrag schätzt. Jedes Modell nennt seine Abweichung bei Profilen, mit denen es nicht erstellt wurde. Es dient Vergleich und Entwicklung. Das Kopieren von Bedingungstexten oder ein Eins-zu-eins-Abbild eines fremden Tarifs ist nicht Ziel. Ob der Nachbau rechtlich zulässig ist, ist zu prüfen (siehe Rechtsfragen).

## Architektur

- Modul `backend/modules/market/`:
  - `catalog`: Anbieter, Produkte, Leistungen mit Quelle und Version,
  - `sources`: je Quelle eine Anbindung mit Prüfstatus, Abrufgrenze und dem Ergebnis der `robots.txt`-Prüfung,
  - `snapshots`: Rohdaten mit Prüfsumme und Zeitpunkt,
  - `quotes`: Preise je Profil und Zeitpunkt,
  - `extraction`: strukturierte Leistungsmerkmale aus Dokumenten, mit Verweis auf die Textstelle. Ein lokales Sprachmodell kann dabei helfen (siehe [KI-Beratung](../ki/ki-beratung-chatbot.md), lokaler Betrieb). Jede Extraktion wird manuell gegengeprüft,
  - `inference`: Preiszuordnung mit ausgewiesenen Annahmen und Unsicherheit.
- Webapp: Leistungsvergleich als interne Seite, zuerst ohne öffentlichen Zugang.
- Keine Verbindung zu Kundendaten oder Verträgen.

## Abnahme (Entwurf)

- Jede Quelle hat einen Prüfstatus. Ein Abruf ohne Freigabe scheitert.
- Abrufgrenzen gelten vor jedem Abruf. Eine Quelle, die den Abruf ausdrücklich untersagt, wird nicht abgerufen. Ein Test mit einer solchen Quelle scheitert.
- Jeder Preis verweist auf Quelle, Zeitpunkt, Profil und Rohdaten.
- Ein Vergleich zeigt nur Produkte mit gleichen Eingaben nebeneinander.
- Die Preiszuordnung nennt Annahmen und Unsicherheit. Sie wird an künstlichen Tarifen mit bekannten Preisen je Leistung geprüft.
- Die Webapp zeigt Leistungen und Preise, Quelle und Stand.
- Keine Kundendaten im Marktbestand. Ein Test prüft die Trennung.
- Datenbankspezifikation, Wissensdatei und Dokumentation sind aktualisiert.

## Rechtliche Fragen (zu prüfen)

- **Datenbankrecht und Text und Data Mining:** Schutz von Datenbanken (§§ 87a ff. UrhG) und die Ausnahme für Text und Data Mining (§ 44b UrhG) mit Nutzungsvorbehalt. Wann ist eine Entnahme zulässig?
- **Nutzungsbedingungen:** Ist ein Verbot von Abrufen in den Bedingungen der Portale und Anbieter bindend, und wie wirkt es auf die Auswertung?
- **Wettbewerbsrecht:** Ist der Nachbau eines Tarifs eine unlautere Nachahmung (§ 4 Nr. 3 UWG)? Gilt das auch, wenn nur Leistungsmerkmale und keine Texte übernommen werden?
- **Kartellrecht:** Preisbeobachtung der Wettbewerber ist grundsätzlich zulässig. Ab welcher Nutzung entsteht ein Problem, etwa bei abgestimmtem Verhalten?
- **Synthetische Profile:** Ist die Nutzung fremder Tarifrechner mit fiktiven Profilen zulässig? Entstehen Pflichten, etwa wenn ein Formular Angaben verlangt, die ein Vergleichsportal speichert?
- **Verwendung der Ergebnisse:** Dürfen Preisvergleiche in der Webapp gezeigt werden, auch öffentlich? Gilt dann eine Pflicht zur Quellenangabe?
- **Vergleichsportale:** Gibt es Schnittstellen mit Lizenzen, die den Abruf ersetzen?

## Offene Entscheidungen

1. **Märkte:** Deutschland, nach Vorschlag umgesetzt.
2. **Sparten:** Privathaftpflicht, nach Vorschlag umgesetzt.
3. **Quellen:** Welche Quellen werden zuerst geprüft? Vorschlag: IPID und Anbieter-Bedingungen, danach Tarifrechner.
4. **Nachbau: entschieden.** Tarife werden perspektivisch nachgebaut. Offen ist nur die rechtliche Prüfung.
5. **Annahmen für Kosten:** Woher stammen Annahmen zu Verwaltungskosten und Provisionen, und wie werden sie gekennzeichnet?
6. **Öffentlichkeit:** Vergleich nur intern, oder später auch für Kunden?
7. **Abrufhäufigkeit:** Vorschlag: monatlich, mit Quellenbegrenzung.
8. **Speicherdauer** der Rohdaten. Vorschlag: so lange wie der Vergleich genutzt wird, danach Archiv mit Zeitstempel.

## Nicht im Umfang

- Automatische Veröffentlichung von Preisen.
- Abruf von Quellen ohne Prüfung.
- Preisempfehlungen für den eigenen Tarif ohne Freigabe durch eine Person.
- Einsatz echter Kundendaten.
