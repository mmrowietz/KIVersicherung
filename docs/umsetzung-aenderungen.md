# Bewertung und Umsetzung der Änderungsplanung

Stand 26. Dezember 2026. **Status: Vorschlag, noch nicht freigegeben.** Grundlage ist die [Änderungsplanung](aenderungsplanung.md). Freigegebene Schritte wandern in den [Umsetzungsplan](umsetzungsplan.md), dessen Arbeitsweise und Größen (S, M, L) auch hier gelten.

## Bewertung

**Tragfähig:** Die Vorhaben passen zusammen. Leistungen, Schäden, Marktvergleich und Beratung brauchen dieselbe Grundlage: fein beschriebene Leistungen je Produktversion.

**Schwächen der Sammlung:**

1. **Die Grundlage fehlt.** Das Produkt kannte vor Schritt 29 zwei Leistungen ohne Bedingungen und vier Schadenarten. Eine Zuordnung zu mehreren Leistungen, ein Marktvergleich oder ein Chatbot hätten damit kaum Inhalt. AP-10 stand als kleiner Nachtrag in der Liste und ist der wichtigste Eintrag.
2. **KI ist nicht der erste Schritt.** Dialog, Zuordnung und Vergleich funktionieren zuerst mit festen Fragen und Regeln. Ein Modell verbessert sie später, und die Regeln dienen dann als Prüfmaßstab.
3. **Mehrere Ziele brauchen echte Daten.** A/B-Tests, As-if-Vorhersagen und Schadenkosten je Leistung lassen sich in der Demo nur technisch prüfen. Fachliche Aussagen entstehen erst mit echten Kunden und Schäden.
4. **Preise je Leistung bleiben Schätzungen.** Marktpreise enthalten unbekannte Kosten. Belastbar sind vor allem Unterschiede zwischen Tarifen desselben Anbieters.
5. **Einträge waren ungleich groß und ohne Rangfolge.** Vier große Vorhaben standen neben Einzelkorrekturen.

## Reihenfolge

| Schritt | Inhalt | Einträge | Umfang | Braucht | Entscheidung |
| --- | --- | --- | --- | --- | --- |
| 27 | Kleine Änderungen | AP-1, 2, 23, 31, 34, 36, 37 | M | – | E21 |
| 28 | Öffentlicher Auftritt und Antragsstrecke | AP-35, Elementkatalog aus AP-27 | L | 27 | – |
| 29 | Leistungen und Bedingungen im Produkt | AP-10 | L | – | E22 |
| 30 | Schadendialog und Zuordnung zu Leistungen, ohne KI | AP-29 (Teil 1), AP-17 | L | 29 | E23 |
| 31 | Marktkatalog und Leistungsvergleich | AP-30 (Teil 1) | L | 29 | E24 |
| 32 | Kundenverhalten messen, A/B-Tests im Portal | AP-27 | L | 28 | E25 |
| 36 | Marktprodukte erkunden und abrufen | AP-39 | L | 31 | – |
| 37 | Anbieter mit Website und Fundstellen | AP-40 | M | 36 | – |
| 38 | Übersicht der Anbieter in der Privathaftpflicht | AP-42 | S | 37 | – |
| 39 | Tarife automatisch vorschlagen | AP-43 | L | 37, 38 | E28, E29 |
| 40–43 | Gutachten zur Automatisierung aller Prozesse | AP-44 | je L, 41 M | – | – |
| 44 | Begründungskatalog und Fallaufbereitung nach Regeln | AP-45 | L | – | E34, E35 |
| 45 | Fallaufbereitung durch KI | AP-45, 11, 14 | L | 44, 26 | E10d, E13, E36 |
| 26 | Schadenauswertung mit KI, gemeinsamer Modellzugang | AP-11, 14 | L | 30 | E10d, E13 |
| 33 | Chatbot: Website, dann Portal | AP-28 | L | 26, 29 | E10d, E12, E26 |
| 34 | Marktpreise, Tarifnachbau, Preis je Leistung | AP-30 (Teil 2) | L | 31 | E24 |
| 35 | As-if-Auswertung und Schadenkosten je Leistung | AP-29 (Teil 2) | L | 30, 26 | E27 |
| 46–56 | **46 bis 48, 49 Teil 1 und 50 umgesetzt.** Umbau auf wenig menschlichen Aufwand, [eigener Plan](automatisierungsumbau.md#schritte) mit Umfang, Abhängigkeiten und Abnahme je Schritt | AP-47 | M bis L | siehe Plan | E37 bis E45 |
| 57–63 | Zugesicherte Leistungen aller Marktprodukte, [eigener Plan](marktleistungen-plan.md#schritte), Vorschlag | AP-48 | M bis L | siehe Plan | E46 bis E52 |

Die Schritte 27 bis 31 brauchen weder ein KI-Modell noch Ausgaben. Schritt 29 kann vor 28 beginnen, falls die Produktseite wichtiger ist als der Auftritt. Jeder Schritt ist ein Pull Request. Schritt 33 wird geteilt.

## Schritte

### 27. Kleine Änderungen

**Umgesetzt** am 26. Dezember 2026.

- **Angebotsgültigkeit** je Produktversion, siehe [Entwurf](angebotsgueltigkeit.md).
- **Rechtsabrufe** aus der Webapp starten, siehe [Entwurf](rechtsdatenbank-abrufe.md).
- **EIOPA:** Offene Dokumente nach Bedeutung für das Projekt ordnen, damit die wenigen Abrufe am Tag die wichtigen Dokumente holen. Die Seite nennt die Zahl offener Dokumente.
- **Mitarbeiterbeteiligung** unter „Technischer Arbeitsplatz“. Der technische Bereich bleibt lesend. Das Anlegen fehlender Prüfaufträge wandert deshalb zur Rechtsdatenbank im internen Bereich. Alte Adressen leiten weiter.
- **DeckRV und RechVersV** ins Register aufnehmen.
- **Testfehler** zum 28. und 29. Februar 2028: Ursache klären und beheben, ohne den Test abzuschwächen.

**Abnahme:** Kriterien der beiden Entwürfe. Die Beteiligungsseite ist mit der Rolle `technical` erreichbar und fehlt im internen Menü. Die Tests laufen auch mit Datum Februar 2028.

### 28. Öffentlicher Auftritt und Antragsstrecke

**Umgesetzt** am 26. Dezember 2026, siehe [Auftritt](oeffentlicher-auftritt.md) und [Elementkatalog](elementkatalog.md).

- Gestaltung und Einstieg nach dem [Entwurf](oeffentlicher-auftritt.md): „Neuer Antrag“ oder „Antrag bestätigen“ am Anfang der Strecke.
- Tarifdaten nur einmal eingeben: Berechnung, Angebot und Antrag teilen sich die Angaben.
- Feste Schlüssel für Elemente der Website und des Portals. Gemessen wird noch nichts.

**Abnahme:** Ein Antrag gelingt von der Startseite bis zum Ergebnis ohne doppelte Eingabe. Die Bestätigung mit Code gelingt über denselben Einstieg. Pflichttexte sind unverändert. Tastatur, Kontrast, Handy und Desktop sind geprüft. Jeder Schlüssel ist eindeutig und katalogisiert.

### 29. Leistungen und Bedingungen im Produkt

**Umgesetzt** am 26. Dezember 2026, siehe [Leistungen und Bedingungen](leistungen-bedingungen.md).

- Neue Produktversion mit fein gegliederten Leistungen: Text, Deckungsmerkmale, Ausschlüsse, Grenze und Selbstbeteiligung. Bestehende Versionen und Verträge bleiben unverändert.
- Gemeinsamer Merkmalskatalog mit festen Schlüsseln für eigene Leistungen, Schäden und Marktprodukte.
- Bedingungen gehören zu den Unterlagen vor der Zustimmung und sind auf der Produktseite lesbar.

**Abnahme:** Jede Leistung hat Text und Merkmale, ein Test findet Lücken und unbekannte Schlüssel. Ein Vertrag zeigt die Bedingungen seiner Version. Tarifwechsel in die neue Version funktioniert. Beiträge bestehender Versionen sind unverändert.

### 30. Schadendialog und Zuordnung

**Umgesetzt** am 26. Dezember 2026, siehe [Schadendialog](schadendialog.md).

- Dialog mit festen, versionierten Fragen aus den Deckungsmerkmalen, mit Freitext, Unterbrechung und unverändertem Transkript.
- Alle deckenden Leistungen zuordnen, eine führt für Entscheidung und Zahlung. Eindeutige Fälle ohne Mitarbeitende, der Rest mit Begründung an eine Person. Siehe [Entwurf](leistungszuordnung-schaden.md).
- Zahlungsverzug in der Deckungsprüfung (§§ 37, 38 VVG). Möglicher Verlust des Schutzes geht an eine Person.

**Abnahme:** Kriterien des Entwurfs ohne die Teile zu Extraktion und Simulation. Kein Betrag wird doppelt gezahlt oder gezählt. Transkripte sind in Auskunft und Löschung enthalten. Bestehende Schäden bleiben lesbar.

### 31. Marktkatalog und Leistungsvergleich

**Umgesetzt** am 26. Dezember 2026, siehe [Marktkatalog](marktkatalog.md). Fünf Tarife sind von Hand erfasst, keine Quelle ist für Abrufe freigegeben.

- Eigene Datenbank `market.db`, Quellenregister mit Prüfung, Katalog mit den Merkmalen aus Schritt 29.
- Zuerst werden wenige Produkte von Hand erfasst. Das prüft die Merkmale, bevor Abrufe gebaut werden. Danach folgen Abrufe je freigegebener Quelle.
- Vergleich in der Webapp: eigenes Produkt neben Marktprodukten, mit Quelle und Stand. „Nicht bekannt“ und „nicht versichert“ sind verschiedene Angaben.

**Abnahme:** Jeder Wert nennt Quelle, Datum und Fundstelle. Ohne freigegebene Quelle startet kein Abruf. Die Abrufregeln der [Marktplanung](produktkatalog-markt.md) gelten.

### 32. Kundenverhalten messen

**Technik umgesetzt** am 26. Dezember 2026, siehe [Experimente](experimente.md). Es läuft kein Experiment, die Rechtsprüfung aus E25 fehlt.

- Register, Zuweisung, Ereignisse und Abschaltung im Portal nach dem [Entwurf](experimente-kundenverhalten.md). Die Website folgt nach der Prüfung zu § 25 TDDDG.
- Erstes Experiment zur Prüfung der Technik an einem unkritischen Element, danach der Button „Einspruch erheben“ an der Entscheidung.

**Abnahme:** Kriterien des Entwurfs. Mit erzeugten Daten findet die Auswertung einen eingebauten Effekt und meldet ohne Effekt keinen.

### 36. Marktprodukte erkunden und abrufen

**Umgesetzt** am 26. Dezember 2026, siehe [Marktprodukte](marktprodukte.md) mit Akzeptanzkriterien. Keine Quelle ist freigegeben.

- Versicherer aus dem amtlichen Register, ohne Agenten. Ein Verzeichnis aller Tarife wurde nicht gefunden.
- Suche nach Versicherern, Tarifen und Leistungen, Abruf je Seite aus der Webapp, regelmäßiger Abruf und Vorschläge nach festen Regeln.

### 37. Anbieter mit Website und Fundstellen

**Umgesetzt** am 26. Dezember 2026, siehe [Anbieter und Fundstellen](marktprodukte.md#anbieter-und-fundstellen) mit Akzeptanzkriterien. Keine Quelle ist freigegeben.

- 456 Anbieter mit Website und Sparten aus den Listen von GDV und PKV-Verband, dazu Dokumentseiten und Produktseiten.
- Suche nach Anbieter, Sparte und Art der Fundstelle, Eintragen eines Tarifs aus der Liste.

### 38. Übersicht der Anbieter in der Privathaftpflicht

**Umgesetzt** am 26. Dezember 2026, siehe [Marktprodukte](marktprodukte.md#privathaftpflicht-im-überblick-internmarket-landscape).

### 39. Tarife automatisch vorschlagen

**Umgesetzt** am 26. Dezember 2026, siehe [Tarife automatisch vorschlagen](tarifvorschlaege.md) mit Akzeptanzkriterien.

- Quellen aus den Fundstellen anlegen, Freigabe je Website durch die Rolle `legal`.
- Tarifnamen und Leistungen nach festen Regeln erkennen, eine Person bestätigt.
- Offen: Probelauf mit fünf bis zehn Websites.

**Abnahme:** Kriterien des Entwurfs. Auf nachgebauten Seiten findet die Erkennung alle eingebauten Tarife und auf einer Seite ohne Tarif keinen.

### 40 bis 43. Gutachten zur Automatisierung

**Umgesetzt am 27. Dezember 2026**, siehe [Gutachten zur Automatisierung](automatisierungsgutachten.md) mit Zuschnitt, Akzeptanzkriterien, [Rangliste](automatisierungsgutachten.md#rangliste-der-möglichen-automatisierungen) und Reihenfolge für fehlende Prozesse. Kein Gutachten ist freigegeben.

- 40: Speicherung, Webapp und fehlende Gesetze. Umgesetzt, ohne Texte.
- 41: Drei Grundlagen (G1 bis G3) und drei Muster (B12, B10, B17) zur Durchsicht. Umgesetzt.
- 42: Übrige 29 Gutachten zu vorhandenen Prozessen. Umgesetzt, alle 212 Vorgänge sind eingestuft.
- 43: 25 Gutachten zu fehlenden versicherungstypischen Prozessen. Umgesetzt.

### 44 und 45. Aufbereitung und Begründungskatalog

**Schritt 44 umgesetzt** am 27. Dezember 2026, siehe [Fallaufbereitung und Begründungskatalog](fallaufbereitung-begruendungen.md) mit Akzeptanzkriterien. Schritt 45 ist vorgeschlagen.

- 44: Begründungskatalog in der Datenbank, Auswahl bei jeder Entscheidung, Aufbereitung nach festen Regeln. Braucht kein KI-Modell.
- 45: Ein KI-Modell ergänzt Zusammenfassung und Vorschläge aus dem Katalog.

### 26. Schadenauswertung mit KI

- Modellzugang aus dem Rechtsmodul lösen und gemeinsam nutzen. Das Rechtsmodul verhält sich danach unverändert.
- Merkmale aus Transkripten vorschlagen, jeweils mit Textstelle, siehe [Schadenauswertung](schadenauswertung.md).

**Abnahme:** Das Modell wird gegen feste Schadenfälle gemessen, bevor es eingesetzt wird. Ohne Modell läuft Schritt 30 unverändert weiter.

### 33. Chatbot

- **Teil 1, Website:** Antworten aus Bedingungen und Produktdaten mit Quelle, dazu ein Kontaktweg ohne Anmeldung.
- **Teil 2, Portal:** Fragen zum eigenen Vertrag, Formulare vorausfüllen, Absenden bleibt beim Kunden.
- Beratung mit Bedarfsermittlung und Sprache folgen als eigene Schritte.

**Abnahme:** Kriterien des [Entwurfs](ki-beratung-chatbot.md). Vor dem Start liegen Antworten auf die [Rechtsfragen](rechtsfragen-ki-chatbot.md) vor, von denen der Umfang abhängt.

### 34. Marktpreise und Preis je Leistung

**Verfahren umgesetzt** am 26. Dezember 2026, siehe [Produktentwicklung](produktentwicklung.md). Marktpreise fehlen, weil noch keine Quelle freigegeben ist.

- Preise je Profil sammeln, Tarife nachbauen und Preisanteile mit Bandbreite schätzen.

**Abnahme:** An künstlichen Tarifen findet die Methode die vorgegebenen Preise innerhalb ihrer Bandbreite. Der Nachbau nennt seine Abweichung bei ungesehenen Profilen. Nicht trennbare Leistungen erscheinen als Paket.

### 35. As-if-Auswertung

**Umgesetzt** am 26. Dezember 2026 mit erzeugten Schäden, siehe [Produktentwicklung](produktentwicklung.md). Gemeldete Schäden folgen erst nach der Rechtsprüfung (E27).

- Eine geplante Leistung auf gespeicherte Schäden anwenden: betroffene Fälle, Beträge und Fälle ohne ausreichende Angaben. Schadenkosten je führender Leistung auswerten.

**Abnahme:** Der Bestand bleibt unverändert. Fehlende Angaben zählen getrennt und nie als „nicht betroffen“. Ein nicht gemeldeter Schaden ist als Grenze der Aussage genannt.

## Entscheidungen mit Vorschlag

| Nr. | Frage | Vorschlag | Vor Schritt |
| --- | --- | --- | --- |
| E21 | Wer startet Rechtsabrufe, wer sieht die Mitarbeiterbeteiligung? | **Entschieden:** Abrufe: `legal`. Beteiligung: `technical`, nur lesend | 27 |
| E22 | Welche Leistungen erhält die neue Produktversion? | **Nach Vorschlag umgesetzt.** Fiktiv: Sach-, Personen- und Vermögensschäden, Mietsachschäden, geliehene Sachen, Gefälligkeiten, private und berufliche Schlüssel, Schäden durch kleine Kinder, Forderungsausfall | 29 |
| E23 | Welche Leistung führt, wenn mehrere decken? Ist der Dialog Pflicht? | **Nach Vorschlag umgesetzt.** Die speziellere Leistung führt. Der Dialog ist freiwillig, ohne ihn prüft eine Person | 30 |
| E24 | Welche Marktquellen und Produkte zuerst? | Nach Vorschlag umgesetzt: Privathaftpflicht in Deutschland, wenige Anbieter, zuerst deren Produktseiten. Bedingungen, IPID und Freigaben sind offen, Tarifrechner folgen in Schritt 34 | 31 |
| E25 | Rechtsgrundlage, Schutzstufen und Speicherdauer der Messung | Schutzstufen und Einzelereignisse 12 Monate nach Vorschlag umgesetzt. Die Rechtsprüfung ist vor dem ersten Start nötig | 32 |
| E26 | Umfang der ersten Chatbot-Fassung | Nur Auskunft mit Quelle, keine Empfehlung | 33 |
| E27 | Dürfen Schadendaten für die Produktentwicklung ausgewertet werden? | Rechtsprüfung nötig, bis dahin nur erzeugte Schäden | 35 |
| E28 | Wer übernimmt Tarifvorschläge? | Entschieden: Rolle `internal`, eine Person genügt | 39 |
| E29 | Welche Websites zuerst abrufen? | Entschieden: HUK-COBURG und ADAC zum Vergleich mit den vorhandenen Angaben, dazu drei bis acht weitere nach Wahl der Rolle `legal` | Probelauf nach 39 |
| E30 bis E33 | Zuschnitt, Umfang, eigene Kontrollen und Prüfung der Gutachten | Siehe [Gutachten zur Automatisierung](automatisierungsgutachten.md#entscheidungen), am 27. Dezember 2026 wie vorgeschlagen entschieden | 40 |
| E34 | Welche Entscheidungen nutzen den Katalog zuerst? | Schadenentscheidung, Abschlag, Kündigung und Rücktritt durch den Versicherer. Danach Einspruch. **Nach Vorschlag umgesetzt**, Einspruch offen | 44 |
| E35 | Wer nimmt neue Begründungen auf? | Rolle `internal` schlägt vor, Rolle `legal` gibt frei. Ein Freitext wird nie automatisch zur Vorlage. **Nach Vorschlag umgesetzt** | 44 |
| E36 | Darf die KI Schäden mit Gesundheitsdaten aufbereiten? | Nein, bis die Rechtsprüfung vorliegt. Diese Fälle erhalten nur die Aufbereitung nach Regeln | 45 |
| E37 bis E45 | Welche eigenen Kontrollen entfallen, wenn das Gesetz sie nicht verlangt? | Siehe [Umbauplan](automatisierungsumbau.md#eigene-kontrollen), am 28. Dezember 2026 wie empfohlen entschieden | 50, 52, 53, 54, 56 |
| E53 | Dürfen echte Kundendaten an externe Modelle? | Entschieden: Nein, bis die Datenschutzprüfung vorliegt (Option A), siehe [KI-Zielbild](ki-zielbild.md) | – |
| E54 | Welche Frontier-Modelle dienen als Referenz? | Entschieden: je Anbieter Spitzenmodell und ein kleineres, siehe [KI-Zielbild](ki-zielbild.md) | – |
| E55 | Wer bestätigt die Ground Truth? | Entschieden: Fachperson, bei Rechtsfragen `legal`, doppelte Prüfung, siehe [KI-Zielbild](ki-zielbild.md) | – |
| E56 | Freigabeschwellen, siehe [KI-Zielbild](ki-zielbild.md) | Entschieden: 95, 99, 100 Prozent und 0 Prozent erfundene Angaben. Im Code noch 80, 90, 100 bis zur neuen Regelversion | – |
| E46 bis E52 | Prüfung und Speicherung der Marktdokumente, Tiefe, Modell, Lücken und weitere Sparten | E46 und E47 mit Ja entschieden. E48 entschieden: Option C, vollständiges Datenmodell, unbekannte Felder sichtbar. E49 entschieden: Option A, du prüfst jede Angabe. E50 entschieden: drei Modellwege parallel, eigener Rechner nur bei Eignung. E51 entschieden: keine Anfragen und keine Lizenzdaten, Lücken bleiben sichtbar. E52 entschieden: weitere Sparten erst nach Abnahme der Privathaftpflicht, siehe [Plan](marktleistungen-plan.md#entscheidungen) | 57–63 |

Weiter offen sind E10d (Rechner für Modelle), E12 (Nutzerzahl und Betrieb) und E13 (Schadenauswertung mit KI).

## Nicht eingeplant

- **Vor einem echten Betrieb nötig:** AP-20 (Vollmacht), AP-21 und AP-22 (Rechtsprüfung), AP-13 (Betrieb).
- **Bei Bedarf:** AP-3 bis AP-9 und AP-33 (Rechtsbestand ausbauen), AP-24 (nur noch Vollstreckung) bis AP-26 (eigene Klagen), AP-18 und AP-16 (Reserven, brauchen Schadendaten), AP-12 (nächstes Produkt), AP-15 (Aufsichtsbericht).
- **Zurückgestellt:** AP-38 (weitere Sparten) und AP-32. Sterbetafeln und Stornoannahmen betreffen vor allem Leben und Kranken. Für die Haftpflicht zählen Schadenreserven und Rentenfälle.
