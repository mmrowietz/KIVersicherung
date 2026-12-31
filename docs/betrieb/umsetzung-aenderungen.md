# Bewertung und Umsetzung der Änderungsplanung

Inhalt und Abnahme der Schritte 26 bis 45. Was fertig oder offen ist, zeigt der [Projektstand](../projektstand.md). Arbeitsweise und Größen (S, M, L) stehen im [Umsetzungsplan](../plaene/umsetzungsplan.md).

## Bewertung

**Tragfähig:** Die Vorhaben passen zusammen. Leistungen, Schäden, Marktvergleich und Beratung brauchen dieselbe Grundlage: fein beschriebene Leistungen je Produktversion.

**Schwächen der Sammlung:**

1. **Die Grundlage fehlt.** Das Produkt kannte vor Schritt 29 zwei Leistungen ohne Bedingungen und vier Schadenarten. Eine Zuordnung zu mehreren Leistungen, ein Marktvergleich oder ein Chatbot hätten damit kaum Inhalt. AP-10 stand als kleiner Nachtrag in der Liste und ist der wichtigste Eintrag.
2. **KI ist nicht der erste Schritt.** Dialog, Zuordnung und Vergleich funktionieren zuerst mit festen Fragen und Regeln. Ein Modell verbessert sie später, und die Regeln dienen dann als Prüfmaßstab.
3. **Mehrere Ziele brauchen echte Daten.** A/B-Tests, As-if-Vorhersagen und Schadenkosten je Leistung lassen sich in der Demo nur technisch prüfen. Fachliche Aussagen entstehen erst mit echten Kunden und Schäden.
4. **Preise je Leistung bleiben Schätzungen.** Marktpreise enthalten unbekannte Kosten. Belastbar sind vor allem Unterschiede zwischen Tarifen desselben Anbieters.
5. **Einträge waren ungleich groß und ohne Rangfolge.** Vier große Vorhaben standen neben Einzelkorrekturen.

## Reihenfolge

Reihenfolge, Voraussetzungen und Umfang stehen im [Projektstand](../projektstand.md). Die Schritte 46 bis 56 beschreibt der [Umbauplan](../plaene/automatisierungsumbau.md), 57 bis 63 der [Plan zu den Marktleistungen](../plaene/marktleistungen-plan.md), 64 bis 66 und 71 bis 73 der [Plan für eigene und externe Modelle](../plaene/externe-modelle-plan.md).

## Schritte

### 27. Kleine Änderungen

**Umgesetzt** am 26. Dezember 2026.

- **Angebotsgültigkeit** je Produktversion, siehe [Entwurf](../vertrag/angebotsgueltigkeit.md).
- **Rechtsabrufe** aus der Webapp starten, siehe [Entwurf](../recht/rechtsdatenbank-abrufe.md).
- **EIOPA:** Offene Dokumente nach Bedeutung für das Projekt ordnen, damit die wenigen Abrufe am Tag die wichtigen Dokumente holen. Die Seite nennt die Zahl offener Dokumente.
- **Mitarbeiterbeteiligung** unter „Technischer Arbeitsplatz“. Der technische Bereich bleibt lesend. Das Anlegen fehlender Prüfaufträge wandert deshalb zur Rechtsdatenbank im internen Bereich. Alte Adressen leiten weiter.
- **DeckRV und RechVersV** ins Register aufnehmen.
- **Testfehler** zum 28. und 29. Februar 2028: Ursache klären und beheben, ohne den Test abzuschwächen.

**Abnahme:** Kriterien der beiden Entwürfe. Die Beteiligungsseite ist mit der Rolle `technical` erreichbar und fehlt im internen Menü. Die Tests laufen auch mit Datum Februar 2028.

### 28. Öffentlicher Auftritt und Antragsstrecke

**Umgesetzt** am 26. Dezember 2026, siehe [Auftritt](oeffentlicher-auftritt.md) und [Elementkatalog](../vertrag/elementkatalog.md).

- Gestaltung und Einstieg nach dem [Entwurf](oeffentlicher-auftritt.md): „Neuer Antrag“ oder „Antrag bestätigen“ am Anfang der Strecke.
- Tarifdaten nur einmal eingeben: Berechnung, Angebot und Antrag teilen sich die Angaben.
- Feste Schlüssel für Elemente der Website und des Portals. Gemessen wird noch nichts.

**Abnahme:** Ein Antrag gelingt von der Startseite bis zum Ergebnis ohne doppelte Eingabe. Die Bestätigung mit Code gelingt über denselben Einstieg. Pflichttexte sind unverändert. Tastatur, Kontrast, Handy und Desktop sind geprüft. Jeder Schlüssel ist eindeutig und katalogisiert.

### 29. Leistungen und Bedingungen im Produkt

**Umgesetzt** am 26. Dezember 2026, siehe [Leistungen und Bedingungen](../vertrag/leistungen-bedingungen.md).

- Neue Produktversion mit fein gegliederten Leistungen: Text, Deckungsmerkmale, Ausschlüsse, Grenze und Selbstbeteiligung. Bestehende Versionen und Verträge bleiben unverändert.
- Gemeinsamer Merkmalskatalog mit festen Schlüsseln für eigene Leistungen, Schäden und Marktprodukte.
- Bedingungen gehören zu den Unterlagen vor der Zustimmung und sind auf der Produktseite lesbar.

**Abnahme:** Jede Leistung hat Text und Merkmale, ein Test findet Lücken und unbekannte Schlüssel. Ein Vertrag zeigt die Bedingungen seiner Version. Tarifwechsel in die neue Version funktioniert. Beiträge bestehender Versionen sind unverändert.

### 30. Schadendialog und Zuordnung

**Umgesetzt** am 26. Dezember 2026, siehe [Schadendialog](../schaden/schadendialog.md).

- Dialog mit festen, versionierten Fragen aus den Deckungsmerkmalen, mit Freitext, Unterbrechung und unverändertem Transkript.
- Alle deckenden Leistungen zuordnen, eine führt für Entscheidung und Zahlung. Eindeutige Fälle ohne Mitarbeitende, der Rest mit Begründung an eine Person. Siehe [Entwurf](../schaden/leistungszuordnung-schaden.md).
- Zahlungsverzug in der Deckungsprüfung (§§ 37, 38 VVG). Möglicher Verlust des Schutzes geht an eine Person.

**Abnahme:** Kriterien des Entwurfs ohne die Teile zu Extraktion und Simulation. Kein Betrag wird doppelt gezahlt oder gezählt. Transkripte sind in Auskunft und Löschung enthalten. Bestehende Schäden bleiben lesbar.

### 31. Marktkatalog und Leistungsvergleich

**Umgesetzt** am 26. Dezember 2026, siehe [Marktkatalog](../vertrag/marktkatalog.md). Fünf Tarife sind von Hand erfasst, keine Quelle ist für Abrufe freigegeben.

- Eigene Datenbank `market.db`, Quellenregister mit Prüfung, Katalog mit den Merkmalen aus Schritt 29.
- Zuerst werden wenige Produkte von Hand erfasst. Das prüft die Merkmale, bevor Abrufe gebaut werden. Danach folgen Abrufe je freigegebener Quelle.
- Vergleich in der Webapp: eigenes Produkt neben Marktprodukten, mit Quelle und Stand. „Nicht bekannt“ und „nicht versichert“ sind verschiedene Angaben.

**Abnahme:** Jeder Wert nennt Quelle, Datum und Fundstelle. Ohne freigegebene Quelle startet kein Abruf. Die Abrufregeln der [Marktplanung](../vertrag/produktkatalog-markt.md) gelten.

### 32. Kundenverhalten messen

**Technik umgesetzt** am 26. Dezember 2026, siehe [Experimente](experimente.md). Es läuft kein Experiment, die Rechtsprüfung aus E25 fehlt.

- Register, Zuweisung, Ereignisse und Abschaltung im Portal nach dem [Entwurf](experimente-kundenverhalten.md). Die Website folgt nach der Prüfung zu § 25 TDDDG.
- Erstes Experiment zur Prüfung der Technik an einem unkritischen Element, danach der Button „Einspruch erheben“ an der Entscheidung.

**Abnahme:** Kriterien des Entwurfs. Mit erzeugten Daten findet die Auswertung einen eingebauten Effekt und meldet ohne Effekt keinen.

### 36. Marktprodukte erkunden und abrufen

**Umgesetzt** am 26. Dezember 2026, siehe [Marktprodukte](../vertrag/marktprodukte.md) mit Akzeptanzkriterien. Keine Quelle ist freigegeben.

- Versicherer aus dem amtlichen Register, ohne Agenten. Ein Verzeichnis aller Tarife wurde nicht gefunden.
- Suche nach Versicherern, Tarifen und Leistungen, Abruf je Seite aus der Webapp, regelmäßiger Abruf und Vorschläge nach festen Regeln.

### 37. Anbieter mit Website und Fundstellen

**Umgesetzt** am 26. Dezember 2026, siehe [Anbieter und Fundstellen](../vertrag/marktprodukte.md#anbieter-und-fundstellen) mit Akzeptanzkriterien. Keine Quelle ist freigegeben.

- 456 Anbieter mit Website und Sparten aus den Listen von GDV und PKV-Verband, dazu Dokumentseiten und Produktseiten.
- Suche nach Anbieter, Sparte und Art der Fundstelle, Eintragen eines Tarifs aus der Liste.

### 38. Übersicht der Anbieter in der Privathaftpflicht

**Umgesetzt** am 26. Dezember 2026, siehe [Marktprodukte](../vertrag/marktprodukte.md#privathaftpflicht-im-überblick-internmarket-landscape).

### 39. Tarife automatisch vorschlagen

**Umgesetzt** am 26. Dezember 2026, siehe [Tarife automatisch vorschlagen](../vertrag/tarifvorschlaege.md) mit Akzeptanzkriterien.

- Quellen aus den Fundstellen anlegen, Freigabe je Website durch die Rolle `legal`.
- Tarifnamen und Leistungen nach festen Regeln erkennen, eine Person bestätigt.
- Offen: Probelauf mit fünf bis zehn Websites.

**Abnahme:** Kriterien des Entwurfs. Auf nachgebauten Seiten findet die Erkennung alle eingebauten Tarife und auf einer Seite ohne Tarif keinen.

### 40 bis 43. Gutachten zur Automatisierung

**Umgesetzt am 27. Dezember 2026**, siehe [Gutachten zur Automatisierung](../recht/automatisierungsgutachten.md) mit Zuschnitt, Akzeptanzkriterien, [Rangliste](../recht/automatisierungsgutachten.md#rangliste-der-möglichen-automatisierungen) und Reihenfolge für fehlende Prozesse. Kein Gutachten ist freigegeben.

- 40: Speicherung, Webapp und fehlende Gesetze. Umgesetzt, ohne Texte.
- 41: Drei Grundlagen (G1 bis G3) und drei Muster (B12, B10, B17) zur Durchsicht. Umgesetzt.
- 42: Übrige 29 Gutachten zu vorhandenen Prozessen. Umgesetzt, alle 212 Vorgänge sind eingestuft.
- 43: 25 Gutachten zu fehlenden versicherungstypischen Prozessen. Umgesetzt.

### 44 und 45. Aufbereitung und Begründungskatalog

**Schritt 44 umgesetzt** am 27. Dezember 2026, siehe [Fallaufbereitung und Begründungskatalog](../schaden/fallaufbereitung-begruendungen.md) mit Akzeptanzkriterien. Schritt 45 ist vorgeschlagen.

- 44: Begründungskatalog in der Datenbank, Auswahl bei jeder Entscheidung, Aufbereitung nach festen Regeln. Braucht kein KI-Modell.
- 45: Ein KI-Modell ergänzt Zusammenfassung und Vorschläge aus dem Katalog.

### 26. Schadenauswertung mit KI

- Nutzt den gemeinsamen Modellzugang aus Schritt 64, siehe [Plan für eigene und externe Modelle](../plaene/externe-modelle-plan.md).
- Merkmale aus Transkripten vorschlagen, jeweils mit Textstelle, siehe [Schadenauswertung](../schaden/schadenauswertung.md).

**Abnahme:** Das Modell wird gegen feste Schadenfälle gemessen, bevor es eingesetzt wird. Ohne Modell läuft Schritt 30 unverändert weiter.

**Umgesetzt** am 31. Dezember 2026 für erfundene Schäden. Ein echtes Modell ist noch nicht gemessen.

### 33. Chatbot

- **Teil 1, Website:** Antworten aus Bedingungen und Produktdaten mit Quelle, dazu ein Kontaktweg ohne Anmeldung.
- **Teil 2, Portal:** Fragen zum eigenen Vertrag, Formulare vorausfüllen, Absenden bleibt beim Kunden.
- Beratung mit Bedarfsermittlung und Sprache folgen als eigene Schritte.

**Abnahme:** Kriterien des [Entwurfs](../ki/ki-beratung-chatbot.md). Vor dem Start liegen Antworten auf die [Rechtsfragen](../ki/rechtsfragen-ki-chatbot.md) vor, von denen der Umfang abhängt.

### 34. Marktpreise und Preis je Leistung

**Verfahren umgesetzt** am 26. Dezember 2026, siehe [Produktentwicklung](../vertrag/produktentwicklung.md). Marktpreise fehlen, weil noch keine Quelle freigegeben ist.

- Preise je Profil sammeln, Tarife nachbauen und Preisanteile mit Bandbreite schätzen.

**Abnahme:** An künstlichen Tarifen findet die Methode die vorgegebenen Preise innerhalb ihrer Bandbreite. Der Nachbau nennt seine Abweichung bei ungesehenen Profilen. Nicht trennbare Leistungen erscheinen als Paket.

### 35. As-if-Auswertung

**Umgesetzt** am 26. Dezember 2026 mit erzeugten Schäden, siehe [Produktentwicklung](../vertrag/produktentwicklung.md). Gemeldete Schäden folgen erst nach der Rechtsprüfung (E27).

- Eine geplante Leistung auf gespeicherte Schäden anwenden: betroffene Fälle, Beträge und Fälle ohne ausreichende Angaben. Schadenkosten je führender Leistung auswerten.

**Abnahme:** Der Bestand bleibt unverändert. Fehlende Angaben zählen getrennt und nie als „nicht betroffen“. Ein nicht gemeldeter Schaden ist als Grenze der Aussage genannt.

## Entscheidungen

Alle Fragen und Antworten stehen im [Projektstand](../projektstand.md#entscheidungen).
