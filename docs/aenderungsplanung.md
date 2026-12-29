# Änderungsplanung

Zentrale Sammlung aller geplanten Änderungen und offenen Entscheidungen, die noch nicht im Umsetzungsplan stehen oder dort nur verstreut erwähnt sind. Stand 28. Dezember 2026. Die Liste wird gesammelt, es ist noch nichts freigegeben.

Der [Umsetzungsplan](umsetzungsplan.md) bleibt die Quelle für freigegebene Schritte. Der [Compliance-Entwicklungsplan](compliance-entwicklungsplan.md) bleibt die Quelle für die Rechtsdatenbank. Hier stehen Ideen, Abrufe, Nachträge und Entscheidungen, bis sie dort aufgenommen werden.

## Regeln

- Jeder Eintrag bekommt eine laufende Nummer `AP-n` und nennt den Bereich, die Quelle (Datum, Dokument oder Person) und den Stand.
- Status: **gesammelt** (aufgeschrieben, nicht bewertet), **Entscheidung offen** (braucht eine Auskunft von dir), **Entwurf** (ausgearbeitet, siehe verlinkte Datei), **freigegeben**, **umgesetzt**, **verworfen** (mit Grund).
- Ein Eintrag wird erst umgesetzt, wenn er freigegeben ist und einen Umsetzungsplan mit Akzeptanzkriterien hat.
- Gelöschte Einträge bleiben als „verworfen“ stehen, damit die Historie nachvollziehbar ist.

Bewertung, Reihenfolge und Abnahme stehen in [Bewertung und Umsetzung](umsetzung-aenderungen.md). Die Spalte „Schritt“ verweist darauf.

## Einträge

| Nr | Bereich | Änderung oder Frage | Quelle | Status | Schritt | Verweis |
| --- | --- | --- | --- | --- | --- | --- |
| AP-1 | Rechtsdatenbank | Abrufe aus der Webapp starten, mit Sperre je Anbieter und Protokoll | Vorgabe vom 26. Dezember 2026 | umgesetzt | 27 | [rechtsdatenbank-abrufe.md](rechtsdatenbank-abrufe.md) |
| AP-2 | Rechtsdatenbank | Wer darf Abrufe starten? Entschieden: Rolle `legal` | AP-1 | umgesetzt | 27 | [rechtsdatenbank-abrufe.md](rechtsdatenbank-abrufe.md) |
| AP-3 | Rechtsdatenbank | Gesetzbücher vollständig statt Auszüge: BGB und ZPO | [rechtsdatenbank.md](rechtsdatenbank.md), Abschnitt Bestand | gesammelt | – | – |
| AP-4 | Rechtsdatenbank | Oberlandes- und Landgerichte in Bayern und Baden-Württemberg anbinden, Betreiber und `robots.txt` klären | [rechtsdatenbank.md](rechtsdatenbank.md), Geprüfte Quellen | Entscheidung offen | – | – |
| AP-5 | Rechtsdatenbank | Oberlandes- und Landgerichte der übrigen Länder prüfen | [rechtsdatenbank.md](rechtsdatenbank.md), Geprüfte Quellen | gesammelt | – | – |
| AP-6 | Rechtsdatenbank | Altersversorgung bei der EIOPA, verbindliche EDSA-Beschlüsse | [rechtsdatenbank.md](rechtsdatenbank.md), Aufsicht | gesammelt | – | – |
| AP-7 | Rechtsdatenbank | Rechtskraft und spätere Überholung von Entscheidungen prüfen | [rechtsdatenbank.md](rechtsdatenbank.md), Grenzen | gesammelt | – | – |
| AP-8 | Rechtsdatenbank | Entscheidungen vor 2010 beim Bund | [rechtsdatenbank.md](rechtsdatenbank.md), Auswahl | gesammelt | – | – |
| AP-9 | Rechtsdatenbank | Rückruf für EU-Entscheidungen, sobald das Verzeichnis Löschungen meldet | [rechtsdatenbank.md](rechtsdatenbank.md), Grenzen | gesammelt | – | – |
| AP-10 | Tarif | Leistungen, Leistungstexte und Deckungsmerkmale im Produkt. Grundlage für AP-28, AP-29, AP-30 und Schritt 26 | [umsetzungsplan.md](umsetzungsplan.md), Schritt 26 | umgesetzt | 29 | [leistungen-bedingungen.md](leistungen-bedingungen.md) |
| AP-11 | Schaden | Schadenauswertung mit KI, Ziele, Dienst, Datenweitergabe und Budget klären (E13) | [umsetzungsplan.md](umsetzungsplan.md), Entscheidungen | Entscheidung offen | 26 | – |
| AP-12 | Produkte | Nächstes Produkt und offene Punkte der Privathaftpflicht (E11): mitversicherte Kinder, Alter bei Paaren, maßgeblicher Wohnort | [umsetzungsplan.md](umsetzungsplan.md), Entscheidungen | Entscheidung offen | – | – |
| AP-13 | Betrieb | Nutzerzahl, Verfügbarkeit, Budget (E12) | [umsetzungsplan.md](umsetzungsplan.md), Entscheidungen | Entscheidung offen | – | – |
| AP-14 | KI | Rechner und Budget für offene Modelle, Testlauf mit einem kleinen Modell (E10d) | [compliance-entwicklungsplan.md](compliance-entwicklungsplan.md) | Entscheidung offen | 26 | – |
| AP-15 | Aufsicht | Umfang des Aufsichtsberichts (E10e) | [compliance-entwicklungsplan.md](compliance-entwicklungsplan.md) | Entscheidung offen | – | – |
| AP-16 | Schaden | Statistische Modelle für Schadenreserven (E14) | [umsetzungsplan.md](umsetzungsplan.md), Entscheidungen | Entscheidung offen | – | – |
| AP-17 | Schaden | Erste Prämie nach § 37 VVG und Leistungsverlust nach § 38 Abs. 2 VVG in der Schadenprüfung | Stand Schadenprüfung | umgesetzt, § 37 nur als Hinweis | 30 | [schadendialog.md](schadendialog.md) |
| AP-18 | Schaden | Demo-Reserven nach Rückmeldung prüfen | [schadenreserven.md](schadenreserven.md) | gesammelt | – | – |
| AP-19 | Post | E-Mail-Adresse bestätigen lassen und Zustellfehler behandeln | [email-hinweise.md](email-hinweise.md) | umgesetzt, Rückmeldungen noch von Hand | – | [email-hinweise.md](email-hinweise.md) |
| AP-20 | Post | Schreiben an vertretene Kunden, Vollmacht | [einsprueche-rechtsstreitigkeiten.md](einsprueche-rechtsstreitigkeiten.md) | gesammelt | – | – |
| AP-21 | Recht | Fristen, Texte und Reserven juristisch prüfen lassen (Verfahren, Abwehr, eigene Klagen) | [verfahren.md](verfahren.md), [abwehr-fuer-kunden.md](abwehr-fuer-kunden.md), [eigene-klagen.md](eigene-klagen.md) | gesammelt | – | – |
| AP-22 | Datenschutz | Interne Bewertungen, Notizen und Fristen in der Datenauskunft: zulässig? | [auskunft-loeschung.md](auskunft-loeschung.md) | gesammelt | – | – |
| AP-23 | Tests | Fehlschläge in `test_beitragsanpassung` für den 28. und 29. Februar 2028 | Testlauf | umgesetzt | 27 | – |
| AP-24 | Eigene Klagen | Verjährung, Zinsen, Kosten und Vollstreckung berechnen, bisher nur von Hand | [eigene-klagen.md](eigene-klagen.md), Grenzen | Verjährung, Zinsen und Gerichtsgebühr umgesetzt, Vollstreckung offen | – | [eigene-klagen.md](eigene-klagen.md) |
| AP-25 | Eigene Klagen | Zu viel ausgezahlte Guthaben im Beitragskonto einklagen, dafür braucht es einen Verzicht | [eigene-klagen.md](eigene-klagen.md), Grenzen | gesammelt | – | – |
| AP-26 | Eigene Klagen | Auslandswohnsitz und Gerichtsstandsvereinbarungen | [eigene-klagen.md](eigene-klagen.md), Grenzen | gesammelt | – | – |
| AP-27 | Portal | Kundengerichtete Elemente messbar machen, Varianten für A/B-Tests (Register, Zuweisung, Schutzliste, Ereignisse, eigene Datenbank) | Vorgabe vom 26. Dezember 2026 | Technik im Portal umgesetzt, kein Experiment gestartet, Website offen | 28, 32 | [experimente.md](experimente.md), [experimente-kundenverhalten.md](experimente-kundenverhalten.md) |
| AP-28 | Portal, Website | KI-Beratung per Chatbot auf Website und im Portal, Selbstbedienung mit lokalen Modellen, Sprache als Perspektive | Vorgabe vom 26. Dezember 2026 | Entwurf | 33 | [ki-beratung-chatbot.md](ki-beratung-chatbot.md) |
| AP-29 | Schaden | Zuordnung von Schäden zu mehreren Leistungen, Schadendialog mit Transkript, As-if-Auswertung, Vorbereitung für Preise je Leistung | Vorgabe vom 26. Dezember 2026 | umgesetzt, As-if nur mit erzeugten Schäden (E27) | 30, 35 | [leistungszuordnung-schaden.md](leistungszuordnung-schaden.md), [produktentwicklung.md](produktentwicklung.md) |
| AP-30 | Produkte, Markt | Produktkatalog des Versicherungsmarktes, Leistungsvergleich in der Webapp, Marktpreise, Nachbau von Tarifen, Zuordnung von Preisen zu Leistungen (Webscraping) | Vorgabe vom 26. Dezember 2026 | Katalog umgesetzt, Preisverfahren an künstlichen Tarifen umgesetzt, Marktpreise fehlen | 31, 34 | [marktkatalog.md](marktkatalog.md), [produktkatalog-markt.md](produktkatalog-markt.md), [produktentwicklung.md](produktentwicklung.md) |
| AP-31 | Rechtsdatenbank, Aktuariat | Deckungsrückstellungsverordnung (DeckRV) und Rechnungslegungsverordnung (RechVersV) als eigene Rechtsakte aufnehmen | Prüfung vom 26. Dezember 2026, [rechtsdatenbank.md](rechtsdatenbank.md), Bestand | umgesetzt | 27 | – |
| AP-32 | Rechtsdatenbank, Aktuariat | Fachpraxis erfassen: DAV-Standards und EIOPA-Leitlinien zu Schadenreserven und Rentenfällen. Sterbetafeln und Storno betreffen vor allem Leben und Kranken | Prüfung vom 26. Dezember 2026, [rechtsdatenbank.md](rechtsdatenbank.md), Aufsicht | gesammelt | – | – |
| AP-33 | Rechtsdatenbank, Aktuariat | Entscheidungen zu Beitragserhöhungen in der Schadenversicherung gezielt suchen (§ 40 VVG). §§ 163 und 203 VVG betreffen Leben und Kranken | Prüfung vom 26. Dezember 2026, [rechtsdatenbank.md](rechtsdatenbank.md), Entscheidungen | gesammelt | – | – |
| AP-34 | Webapp, Navigation | Mitarbeiterbeteiligung vom internen Bereich in den technischen Arbeitsplatz verschieben. Der technische Bereich bleibt lesend, das Anlegen von Prüfaufträgen wandert zur Rechtsdatenbank | Vorgabe vom 26. Dezember 2026 | umgesetzt | 27 | [umsetzung-aenderungen.md](umsetzung-aenderungen.md#27-kleine-änderungen) |
| AP-35 | Öffentlicher Auftritt | Öffentlichen Auftritt gestalterisch überarbeiten; „Antrag bestätigen“ als gleichwertiger Einstieg in die Antragsstrecke neben der Tarifeingabe | Vorgabe vom 26. Dezember 2026 | umgesetzt | 28 | [oeffentlicher-auftritt.md](oeffentlicher-auftritt.md) |
| AP-36 | Produkte, Angebote | Gültigkeit von Angeboten je Produkt in der Produktversion festlegen statt fest 30 Tage (`offer-demo-v1`) | Vorgabe vom 26. Dezember 2026 | umgesetzt | 27 | [angebotsgueltigkeit.md](angebotsgueltigkeit.md) |
| AP-37 | Rechtsdatenbank | EIOPA-Bestand vervollständigen: 19 Positionen gespeichert, 145 Dokumente offen, weil der Anbieter Abrufe begrenzt | Abruflauf vom 26. Dezember 2026 | umgesetzt | 27 | [umsetzung-aenderungen.md](umsetzung-aenderungen.md#27-kleine-änderungen) |
| AP-38 | Produkte, Markt | Marktkatalog auf alle in Deutschland aktiven Versicherungsprodukte erweitern, nicht nur Privathaftpflicht. Je Sparte eigene Quellen, Vergleichsfelder und Prüfpfade. Ziel: Produktentwicklung aus dem gesamten Markt | Vorgabe vom 26. Dezember 2026 | zurückgestellt, vorerst keine weitere Sparte (Entscheidung vom 26. Dezember 2026). Tarife aller Sparten lassen sich schon mit freien Leistungen erfassen | – | [marktprodukte.md](marktprodukte.md) |
| AP-39 | Produkte, Markt | Liste aller am deutschen Markt aktiven Produkte mit ihren Leistungen, ohne Agenten pflegbar. Erkundbar in der Webapp (interne Steuerung). Falls eine laufende Pflege nicht möglich ist: einzelne Produkte aus der Webapp heraus abrufbar machen | Vorgabe vom 26. Dezember 2026 | umgesetzt, Quellen noch nicht freigegeben | 36 | [marktprodukte.md](marktprodukte.md) |
| AP-40 | Produkte, Markt | Websites aller Versicherer hinterlegen, möglichst mit der Adresse der Leistungsinhalte oder einem anderen Weg dorthin | Vorgabe vom 26. Dezember 2026 | umgesetzt, Quellen noch nicht freigegeben | 37 | [marktprodukte.md](marktprodukte.md#anbieter-und-fundstellen) |
| AP-41 | Webapp, Recht | In der Mitarbeiterbeteiligung kennzeichnen, ob ein rechtlicher Zwang zur Beteiligung besteht | Vorgabe vom 26. Dezember 2026 | umgesetzt, nicht juristisch geprüft | – | [mitarbeit-automatisierung.md](mitarbeit-automatisierung.md#rechtlicher-zwang) |
| AP-42 | Produkte, Markt, Webapp | Grafische Übersicht der Anbieter in der Privathaftpflicht mit Tarifen und bekannten Leistungen | Vorgabe vom 26. Dezember 2026 | umgesetzt | 38 | [marktprodukte.md](marktprodukte.md) |
| AP-43 | Produkte, Markt | Tarife und Leistungen aus freigegebenen Produktseiten nach festen Regeln vorschlagen, eine Person bestätigt | Vorgabe vom 26. Dezember 2026 | umgesetzt | 39 | [tarifvorschlaege.md](tarifvorschlaege.md) |
| AP-44 | Recht, alle Prozesse, Webapp | Vorgabe: alle Systeme so weit automatisieren, wie das Gesetz es erlaubt, vorgeschriebene Beteiligung nur so weit wie nötig. Dazu Gutachten je vorhandenem und fehlendem versicherungstypischen Prozess, gespeichert und in der Webapp auffindbar | Vorgabe vom 27. Dezember 2026 | umgesetzt: alle 60 Gutachten geschrieben, nicht freigegeben. Die Automatisierungen der Rangliste sind nicht beschlossen | 40–43 | [automatisierungsgutachten.md](automatisierungsgutachten.md) |
| AP-45 | Schaden, Kündigung | Jeden Fall vor der Bearbeitung durch KI aufbereiten. Begründungen aus einem Katalog in der Datenbank wählen, Freitext nur ohne passende Begründung | Vorgabe vom 27. Dezember 2026 | Regeln und Katalog umgesetzt, KI geplant | 44, 45 | [fallaufbereitung-begruendungen.md](fallaufbereitung-begruendungen.md) |
| AP-46 | Webapp, Schaden | Einwilligung in die Sofortbearbeitung durch KI im Portal und je Schaden, zunächst aus. Hinweistexte hinter dem „i“ | Vorgabe vom 27. Dezember 2026 | umgesetzt, die KI-Entscheidung selbst ist offen | – | [sofortentscheidung-einwilligung.md](sofortentscheidung-einwilligung.md), [hinweistexte.md](hinweistexte.md) |
| AP-47 | Alle Prozesse | Umbau auf so wenig menschlichen Aufwand wie erlaubt, unter der Annahme richtiger Gutachten | Vorgabe vom 28. Dezember 2026 | freigegeben, E37 bis E45 wie empfohlen entschieden. Schritte 46 bis 48, 49 Teil 1 und 50 umgesetzt. Schritt 56 erst nach anwaltlicher Prüfung | 46–56 | [automatisierungsumbau.md](automatisierungsumbau.md) |
| AP-48 | Produkte, Markt | Vertraglich zugesicherte Leistungen aller Produkte am Markt kennen und lokal speichern, aus Bedingungen statt Werbeseiten | Vorgabe vom 29. Dezember 2026 | Entwurf, Entscheidungen E46 bis E52 offen. Weitere Sparten (AP-38) erst nach der Privathaftpflicht | 57–63 | [marktleistungen-plan.md](marktleistungen-plan.md) |
