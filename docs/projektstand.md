# Projektstand

Automatisch erzeugt aus `backend/project_status/stand.toml`, nicht von Hand ändern. Pflege und Bedeutung der Zustände: [Änderungsplanung](aenderungsplanung.md). In der Webapp: **Technischer Arbeitsplatz → Projektstand**.

**64 von 82 Schritten sind fertig.**

## Wartet auf dich

- **Gutachten zur Automatisierung lesen und freigeben** (Rolle `legal`, Interne Steuerung, Rechtsdatenbank, Gutachten). Keines ist freigegeben. Neue automatische Abläufe entscheiden in deiner Installation erst danach.
- **Verantwortliche je automatischem Ablauf eintragen und neue Regeln freigeben** (Rolle `management`, Interne Steuerung, Automatische Abläufe). Es ist noch niemand eingetragen. Angehaltene Abläufe starten erst nach der Freigabe ihrer Regel.
- **Rolle „management“ an zwei Konten vergeben** (Rolle `admin`, Kontenverwaltung). Beschlüsse der Geschäftsleitung brauchen zwei Personen.
- **Eigenen Modellserver einschalten und Modell zuordnen, falls der KI-Agent arbeiten soll** (Rolle `technical`, Technischer Arbeitsplatz, KI-Modelle). Beide Schalter für KI-Modelle sind anfangs aus, und keiner Anwendung ist ein Modell zugeordnet. Bis dahin warten Aufträge an den KI-Agenten.

Offene Entscheidungen, die wichtigsten zuerst:

| Nr. | Frage | Vorschlag | Hält auf |
| --- | --- | --- | --- |

## Als Nächstes möglich

| Schritt | Inhalt | Umfang | Offen | Wartet auf | Modell | Plan |
| --- | --- | --- | --- | --- | --- | --- |
| 17 | Rechtsquellen und Prüfagent | L | Probelauf mit einem echten Modell | – | – | [plaene/compliance-entwicklungsplan](plaene/compliance-entwicklungsplan.md), [ki/ki-agent](ki/ki-agent.md), [plaene/externe-modelle-plan](plaene/externe-modelle-plan.md) |
| 55 | Pflichtprozesse für einen echten Betrieb | mehrere L | Plan liegt vor, Schritte 74 bis 81 sind fertig. Offen ist 82 | – | Sonnet 5.6, mittel | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md), [plaene/pflichtprozesse-plan](plaene/pflichtprozesse-plan.md) |

## Freigegeben, aber blockiert

| Schritt | Inhalt | Umfang | Offen | Wartet auf | Modell | Plan |
| --- | --- | --- | --- | --- | --- | --- |
| 18 | Weitere Produkte und Angebote | L | Weitere Produkte und Antragsformulare aus der Produktbeschreibung. Angebote sind fertig | E11 | – | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| 19 | Zielarchitektur und öffentlicher Betrieb | L | – | Beginnt erst, wenn ein dokumentierter Auslöser eintritt | – | [plaene/skalierbarkeit-bewertung](plaene/skalierbarkeit-bewertung.md) |
| 34 | Marktpreise, Tarifnachbau, Preis je Leistung | L | Echte Marktpreise. Das Verfahren ist an künstlichen Tarifen erprobt | Freigegebene Marktquellen | – | [vertrag/produktentwicklung](vertrag/produktentwicklung.md) |

## Vorschläge, noch nicht freigegeben

| Schritt | Inhalt | Umfang | Offen | Wartet auf | Modell | Plan |
| --- | --- | --- | --- | --- | --- | --- |
| 33 | Chatbot: Website, dann Portal | L | Echte Kundendaten erst mit eigenem oder gemietetem Rechner (E10d) oder nach Schritt 73 | – | – | [ki/ki-beratung-chatbot](ki/ki-beratung-chatbot.md) |
| 45 | Fallaufbereitung durch KI | L | Echte Kundendaten erst mit eigenem oder gemietetem Rechner (E10d) oder nach Schritt 73 | – | – | [schaden/fallaufbereitung-begruendungen](schaden/fallaufbereitung-begruendungen.md) |
| 57 | Rechtsgrundlage und Vorbereitung der Freigaben | M | – | – | Opus 5.6, hoch | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| 58 | Dokumente finden, speichern und Tarifen zuordnen | L | – | Schritt 57 | Opus 5.6, mittel | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| 59 | Leistungen vollständig beschreiben | L | – | – | Opus 5.6, hoch | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| 60 | Probelauf mit geprüften Musterantworten | M | – | Schritt 58, Schritt 59, Fünf bis zehn freigegebene Websites | Opus 5.6, hoch | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| 61 | Leistungen mit Sprachmodell auslesen | L | – | Schritt 60 | Opus 5.6, hoch | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| 62 | Abdeckung zeigen und Lücken sichtbar machen | M | – | Schritt 58 | Sonnet 5.6, mittel | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| 63 | Privathaftpflicht vollständig, danach weitere Sparten | je Sparte L | – | Schritt 61, Schritt 62 | Sonnet 5.6, mittel | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| 68 | Internes Menü in Gruppen ordnen | S | – | – | Sonnet 5.6, mittel | [aenderungsplanung](aenderungsplanung.md) |
| 73 | Externe Wege für Kundendaten öffnen | M | – | Datenschutzprüfung und Verträge mit den Anbietern | Opus 5.6, hoch | [plaene/externe-modelle-plan](plaene/externe-modelle-plan.md) |
| 82 | Reserven, Solvabilität und Aufsichtsberichte | L | – | – | Opus 5.6, hoch | [plaene/pflichtprozesse-plan](plaene/pflichtprozesse-plan.md) |

## Zurückgestellt

| Schritt | Inhalt | Umfang | Offen | Wartet auf | Modell | Plan |
| --- | --- | --- | --- | --- | --- | --- |
| 56 | Automatische Ablehnung mit Einwilligung | L | – | Anwaltliche Prüfung | – | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md) |

## Fertig

| Schritt | Inhalt | Bereich | Anmerkung | Beschreibung |
| --- | --- | --- | --- | --- |
| 1 | Folgerechnung und Tageslauf | Beitrag und Zahlung | – | [betrieb/tageslauf](betrieb/tageslauf.md) |
| 2 | Zahlungen und offene Posten | Beitrag und Zahlung | – | [zahlung/zahlungen](zahlung/zahlungen.md) |
| 3 | Mahnung | Beitrag und Zahlung | – | [zahlung/mahnung](zahlung/mahnung.md) |
| 4 | Kündigung durch den Versicherer | Beitrag und Zahlung | – | [vertrag/versichererkuendigung](vertrag/versichererkuendigung.md) |
| 5 | Geburtsdatum am Kunden | Kunden | – | [kunden/kundenidentitaet](kunden/kundenidentitaet.md) |
| 6 | Zahlweise und Bankverbindung | Beitrag und Zahlung | – | [zahlung/zahlweise-mandat](zahlung/zahlweise-mandat.md) |
| 7 | Versicherungsnehmerwechsel | Kunden | – | [kunden/versicherungsnehmerwechsel](kunden/versicherungsnehmerwechsel.md) |
| 8 | Todesfall | Kunden | – | [kunden/todesfall](kunden/todesfall.md) |
| 9 | Auskunft, Sperrung und Löschung | Kunden | – | [recht/auskunft-loeschung](recht/auskunft-loeschung.md) |
| 10 | Vertragsverlängerung | Vertrag und Produkt | – | [vertrag/vertragsverlaengerung](vertrag/vertragsverlaengerung.md) |
| 11 | Tarifwechsel | Vertrag und Produkt | – | [vertrag/tarifwechsel](vertrag/tarifwechsel.md) |
| 12 | Beitragsanpassung im Bestand | Vertrag und Produkt | – | [vertrag/beitragsanpassung](vertrag/beitragsanpassung.md) |
| 13 | Schadenbearbeitung | Schaden | – | [schaden/schadenmeldung](schaden/schadenmeldung.md), [schaden/schadenentscheidung](schaden/schadenentscheidung.md), [schaden/schadenreserven](schaden/schadenreserven.md), [schaden/schadenzahlung](schaden/schadenzahlung.md) |
| 14 | Dokumente als PDF, Versand, Versicherungsteuer | Unterlagen | – | [betrieb/dokumente-pdf](betrieb/dokumente-pdf.md), [betrieb/dokumentenversand](betrieb/dokumentenversand.md) |
| 15 | Bearbeitung offener Automatisierungsentscheidungen | Unterlagen | – | [betrieb/automatisierung](betrieb/automatisierung.md) |
| 16 | Aufsichtsbericht | Recht und Aufsicht | – | [plaene/umsetzungsplan](plaene/umsetzungsplan.md), [recht/quartalsbericht](recht/quartalsbericht.md) |
| 20 | Kündigungs- und Widerrufsrechte prüfen und berichtigen, Widerruf automatisch | Vertrag und Produkt | – | [zahlung/widerruf-fristen](zahlung/widerruf-fristen.md), [recht/gesetzliche-mindestfristen](recht/gesetzliche-mindestfristen.md) |
| 21 | Automatischer Abschluss und Portalzugang, Postfach, Dateien | Portal | – | [vertrag/automatischer-abschluss](vertrag/automatischer-abschluss.md), [kunden/portalzugang](kunden/portalzugang.md), [betrieb/postfach](betrieb/postfach.md) |
| 22 | Einsprüche aufnehmen | Einsprüche | – | [schaden/einsprueche](schaden/einsprueche.md) |
| 23 | Einsprüche bewerten und entscheiden | Einsprüche | – | [schaden/einspruch-entscheidung](schaden/einspruch-entscheidung.md) |
| 24 | E-Mail-Hinweise mit Opt-out | Portal | – | [betrieb/email-hinweise](betrieb/email-hinweise.md) |
| 25 | Schlichtung, Aufsicht und Gericht | Einsprüche | – | [schaden/verfahren](schaden/verfahren.md), [schaden/abwehr-fuer-kunden](schaden/abwehr-fuer-kunden.md), [schaden/eigene-klagen](schaden/eigene-klagen.md) |
| 26 | Schadenauswertung mit KI | KI | Nur für erfundene Schäden. Offen: echtes Modell auf eigenem Rechner messen, Prüffälle fachlich prüfen. Echte Kundendaten erst mit eigenem oder gemietetem Rechner (E10d) oder nach Schritt 73 | [schaden/schadenauswertung](schaden/schadenauswertung.md), [ki/modellzugang](ki/modellzugang.md) |
| 27 | Kleine Änderungen | Vertrag und Produkt | – | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| 28 | Öffentlicher Auftritt und Antragsstrecke | Portal | – | [betrieb/oeffentlicher-auftritt](betrieb/oeffentlicher-auftritt.md) |
| 29 | Leistungen und Bedingungen im Produkt | Vertrag und Produkt | – | [vertrag/leistungen-bedingungen](vertrag/leistungen-bedingungen.md) |
| 30 | Schadendialog und Zuordnung zu Leistungen, ohne KI | Schaden | – | [schaden/schadendialog](schaden/schadendialog.md) |
| 31 | Marktkatalog und Leistungsvergleich | Produkte und Markt | – | [vertrag/marktkatalog](vertrag/marktkatalog.md) |
| 32 | Kundenverhalten messen, A/B-Tests im Portal | Portal | Es läuft kein Experiment. Vor dem ersten Start steht die Rechtsprüfung | [betrieb/experimente](betrieb/experimente.md) |
| 35 | As-if-Auswertung und Schadenkosten je Leistung | Produkte und Markt | Rechnet nur mit erzeugten Schäden | [vertrag/produktentwicklung](vertrag/produktentwicklung.md) |
| 36 | Marktprodukte erkunden und abrufen | Produkte und Markt | – | [vertrag/marktprodukte](vertrag/marktprodukte.md) |
| 37 | Anbieter mit Website und Fundstellen | Produkte und Markt | – | [vertrag/marktprodukte](vertrag/marktprodukte.md) |
| 38 | Übersicht der Anbieter in der Privathaftpflicht | Produkte und Markt | – | [vertrag/marktprodukte](vertrag/marktprodukte.md) |
| 39 | Tarife automatisch vorschlagen | Produkte und Markt | Der Probelauf mit echten Websites ist Teil von Schritt 60 | [vertrag/tarifvorschlaege](vertrag/tarifvorschlaege.md) |
| 40 | Gutachten: Grundlagen und Technik | Recht und Aufsicht | – | [recht/automatisierungsgutachten](recht/automatisierungsgutachten.md) |
| 41 | Gutachten: vorhandene Prozesse, erster Teil | Recht und Aufsicht | – | [recht/automatisierungsgutachten](recht/automatisierungsgutachten.md) |
| 42 | Gutachten: vorhandene Prozesse, zweiter Teil | Recht und Aufsicht | – | [recht/automatisierungsgutachten](recht/automatisierungsgutachten.md) |
| 43 | Gutachten: fehlende Prozesse | Recht und Aufsicht | – | [recht/automatisierungsgutachten](recht/automatisierungsgutachten.md) |
| 44 | Begründungskatalog und Fallaufbereitung nach Regeln | Schaden | Einsprüche nutzen den Katalog noch nicht | [schaden/fallaufbereitung-begruendungen](schaden/fallaufbereitung-begruendungen.md) |
| 46 | Abweichungen vom Gesetz beheben | Automatisierung | – | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md) |
| 47 | Aufsicht über automatische Abläufe | Automatisierung | – | [betrieb/aufsicht-automatik](betrieb/aufsicht-automatik.md) |
| 48 | Ein Arbeitskorb für alle Entscheidungen | Automatisierung | – | [betrieb/arbeitskorb](betrieb/arbeitskorb.md) |
| 49 | Kunden erledigen mehr im Portal | Automatisierung | – | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md), [kunden/kundenportal-daten](kunden/kundenportal-daten.md), [kunden/versicherungsnehmerwechsel](kunden/versicherungsnehmerwechsel.md), [kunden/todesfall](kunden/todesfall.md) |
| 50 | Folgearbeiten laufen von selbst | Automatisierung | – | [betrieb/folgearbeiten](betrieb/folgearbeiten.md) |
| 51 | Bankdaten und Sanktionsprüfung | Automatisierung | Auszüge und Sanktionsliste sind erfunden, es fließt kein Geld. Offen: Bankanbindung mit eigenem Beschluss, täglicher Abruf der EU-Liste, Konto von Empfängern einer Schadenzahlung, Speicherdauer von Umsätzen ohne Kunden | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md), [zahlung/zahlungsverkehr](zahlung/zahlungsverkehr.md) |
| 52 | Eindeutige kleine Schäden ohne Person | Automatisierung | Die Regel rechnet nur mit, bis die Geschäftsleitung sie freigibt. Vorher offen: Prüfung der Folgenabschätzung und des erfundenen Testbestands, Freigabe der Gutachten. Belege liest keine Maschine | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md), [schaden/kleine-schaeden](schaden/kleine-schaeden.md) |
| 53 | Post und Schäden mit KI vorbereiten | Automatisierung | Die feste Regel arbeitet immer, die KI nur für erfundene Texte. Offen: echtes Modell auf eigenem Rechner messen, Prüffälle fachlich prüfen, Text aus PDF lesen. Echte Kundendaten erst mit eigenem oder gemietetem Rechner (E10d) oder nach Schritt 73 | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md), [betrieb/post-mit-ki](betrieb/post-mit-ki.md) |
| 54 | Interne Abläufe: Markt, Experimente, Konten, Produktideen | Automatisierung | Testarten erst nach Rechtsprüfung E25 freigeben. Die Personaldatei wird von Hand eingelesen | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md), [betrieb/konten-personaldatei](betrieb/konten-personaldatei.md), [betrieb/besondere-rechte](betrieb/besondere-rechte.md) |
| 64 | Gemeinsamer Modellzugang mit Datenklassen und Protokoll | KI | – | [ki/modellzugang](ki/modellzugang.md), [plaene/externe-modelle-plan](plaene/externe-modelle-plan.md), [ki/ki-zielbild](ki/ki-zielbild.md) |
| 65 | Benchmarks je Anwendung, Modelle prüfen Modelle | KI | Gilt für die beiden Aufgaben des Rechtsagenten. Weitere Anwendungen erhalten Testfälle mit ihrer Umsetzung | [plaene/externe-modelle-plan](plaene/externe-modelle-plan.md), [ki/ki-zielbild](ki/ki-zielbild.md) |
| 66 | Messung und Freigabe je Anwendung, zuerst Rechtsagent | KI | Gilt für die beiden Aufgaben des Rechtsagenten. Weitere Anwendungen brauchen eigene Prüffälle. Echte Modelle sind noch nicht gemessen | [ki/modellzugang](ki/modellzugang.md), [plaene/externe-modelle-plan](plaene/externe-modelle-plan.md), [ki/ki-zielbild](ki/ki-zielbild.md) |
| 67 | Projektstand auf einer Seite aus einer Datei | Übersicht | – | [aenderungsplanung](aenderungsplanung.md) |
| 69 | Dokumente in Ordner sortieren, erledigte Pläne ins Archiv, kurze README | Übersicht | – | [aenderungsplanung](aenderungsplanung.md) |
| 70 | Wissensdatei für Agenten nach Fachbereichen aufteilen | Übersicht | – | [aenderungsplanung](aenderungsplanung.md) |
| 71 | Anthropic, OpenAI, Google und Mistral anbinden, mit Monatsbudget und API-Schalter | KI | – | [ki/modellzugang](ki/modellzugang.md), [plaene/externe-modelle-plan](plaene/externe-modelle-plan.md) |
| 72 | Seite „KI-Modelle“ ausbauen und Wege freigeben | KI | – | [ki/modellzugang](ki/modellzugang.md), [plaene/externe-modelle-plan](plaene/externe-modelle-plan.md) |
| 74 | Schlüsselfunktionen und Beschlüsse der Geschäftsleitung | Pflichtprozesse | Berichte der Funktionen folgen mit Schritt 82 | [plaene/pflichtprozesse-plan](plaene/pflichtprozesse-plan.md), [betrieb/schluesselfunktionen](betrieb/schluesselfunktionen.md) |
| 75 | IT-Vorfälle und Datenpannen mit Fristen und Meldungen | Pflichtprozesse | Die App sendet nichts an Behörden. Vor echtem Betrieb Meldewege anbinden | [plaene/pflichtprozesse-plan](plaene/pflichtprozesse-plan.md), [betrieb/vorfaelle](betrieb/vorfaelle.md) |
| 76 | IT-Betrieb: Sicherung, zweiter Faktor, Notfallplan, Dienstleister | Pflichtprozesse | Vor echtem Betrieb Sicherungen verschlüsselt an einen anderen Ort legen und den Notfallplan üben | [plaene/pflichtprozesse-plan](plaene/pflichtprozesse-plan.md), [betrieb/it-betrieb](betrieb/it-betrieb.md), [kunden/zugriff-und-konten](kunden/zugriff-und-konten.md) |
| 77 | Datenschutz-Nachweise: Verzeichnis, Folgenabschätzung, Löschplan | Pflichtprozesse | Anschrift und Verarbeitungen außerhalb der App ergänzen, Folgenabschätzung juristisch prüfen | [plaene/pflichtprozesse-plan](plaene/pflichtprozesse-plan.md), [recht/datenschutz-nachweise](recht/datenschutz-nachweise.md) |
| 78 | Produkt- und Tariffreigabe | Pflichtprozesse | Übernommene Tarife regulär freigeben, Zielmarkt im Antrag prüfen, Grenzen mit echten Daten festlegen | [plaene/pflichtprozesse-plan](plaene/pflichtprozesse-plan.md), [vertrag/produktfreigabe](vertrag/produktfreigabe.md) |
| 79 | Falsche Angaben, Gefahrerhöhung und Wegfall des Risikos | Pflichtprozesse | Hinweis vor dem Antrag und Schreiben juristisch prüfen lassen, Unterschrift mit Vollmacht verbinden, Umstände aus Nachrichten und Schäden vorschlagen | [plaene/pflichtprozesse-plan](plaene/pflichtprozesse-plan.md), [vertrag/anzeigepflicht](vertrag/anzeigepflicht.md) |
| 80 | Personenschäden, Renten, Großschäden und Sachverständige | Pflichtprozesse | Verantwortlichen Aktuar bestellen, Gesundheitsdaten verschlüsseln, verletzte Person informieren, § 760 BGB in die Rechtsdatenbank aufnehmen | [plaene/pflichtprozesse-plan](plaene/pflichtprozesse-plan.md), [schaden/personenschaeden-renten](schaden/personenschaeden-renten.md) |
| 81 | Rückgriff bei Dritten und Betrugshinweise | Pflichtprozesse | Schreiben und Anteil nach Köpfen juristisch prüfen lassen, Regel für kleine Schäden neu freigeben, Zahlungen Dritter mit Kontoauszügen abgleichen | [plaene/pflichtprozesse-plan](plaene/pflichtprozesse-plan.md), [schaden/rueckgriff](schaden/rueckgriff.md) |

## Entscheidungen

| Nr. | Frage | Stand | Antwort | Einzelheiten |
| --- | --- | --- | --- | --- |
| E1 | Vorlauf der Folgerechnung und Verhalten befristeter Verträge | Entschieden am 24.12.2026 | 30 Tage Vorlauf. Befristete Verträge laufen aus, sofern das Produkt keine Verlängerung vorsieht | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E2 | Mahnstufen | Entschieden am 24.12.2026 | Zwei Stufen zu je 14 Tagen ohne Gebühr. Kündigung immer mit menschlicher Freigabe | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E3 | Geburtsdatum im Altbestand | Entschieden am 24.12.2026 | Aus dem letzten Antrag übernehmen, wenn eindeutig. Sonst fehlend lassen | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E4 | Zahlweisen | Entschieden am 24.12.2026 | Jährlich, vierteljährlich, monatlich. Kein Zuschlag in der Demo | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E5 | Wechsel und Todesfall | Entschieden am 24.12.2026 | Offene Posten bleiben beim bisherigen Kunden. Beides nur intern, nicht im Portal | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E6 | Löschfristen, Freigabe, Sicherungen | Entschieden am 24.12.2026 | Fristen des Löschkonzepts, Freigabe durch admin, Sicherungen 90 Tage | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E7 | Alter bei Tarifwechsel und Anpassung | Entschieden am 24.12.2026 | Alter zum Wirksamkeitsdatum, wie bei anderen Neuberechnungen. Nur teurere Anpassungen lösen das Sonderkündigungsrecht aus | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E8 | Freigabe von Schadenzahlungen | Entschieden am 24.12.2026 | Zwei Personen, unabhängig vom Betrag | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E9 | Steuer und PDF-Werkzeug | Entschieden am 24.12.2026 | Beiträge gelten als Bruttobeträge, der Satz ist eine versionierte Regel. Für PDF wird eine Bibliothek vorgeschlagen, das wäre die erste Laufzeitabhängigkeit | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E10a | Umfang zum Start | Entschieden am 24.12.2026 | Deutsches und europäisches Recht sowie Aufsichtspositionen mit eigener Einordnung | [plaene/compliance-entwicklungsplan](plaene/compliance-entwicklungsplan.md) |
| E10b | Wer gibt Interpretationen, Einordnungen und Befunde frei? | Entschieden am 24.12.2026 | Eigene Rolle legal. Ohne juristisch qualifizierte Person bleibt alles als „nicht juristisch geprüft“ gekennzeichnet | [plaene/compliance-entwicklungsplan](plaene/compliance-entwicklungsplan.md) |
| E10c | Automatischer Internetabruf | Entschieden am 24.12.2026 | Einmal täglich im Tageslauf, abschaltbar, nur zu den eingetragenen Quellen. Es werden keine eigenen Daten gesendet, nur Suchbegriffe und Kennungen | [plaene/compliance-entwicklungsplan](plaene/compliance-entwicklungsplan.md) |
| E10d | Welcher Rechner und welches Budget für offene Modelle? | Entschieden am 31.12.2026 | Vorerst wird nichts gemietet, Obergrenze 0 €. Neu entscheiden, wenn echte Kundendaten verarbeitet werden sollen | [plaene/compliance-entwicklungsplan](plaene/compliance-entwicklungsplan.md) |
| E10e | Welche Kennzahlen, Behörden und Formate braucht der Aufsichtsbericht? | Entschieden am 31.12.2026 | Zuerst ein interner Quartalsbericht zu Verträgen, Beiträgen, Schäden, Zahlungen und Reserven als Tabelle und CSV. Keine Behördenformate, keine Übermittlung | [plaene/compliance-entwicklungsplan](plaene/compliance-entwicklungsplan.md) |
| E11 | Welches Produkt kommt als Nächstes? Offene Punkte der Privathaftpflicht: mitversicherte Kinder, Alter bei Paaren, maßgeblicher Wohnort | Zurückgestellt | Noch nicht. Bis dahin gelten die heutigen Demoregeln | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E12 | Wie viele Nutzer, welche Verfügbarkeit, welches Budget? | Entschieden am 31.12.2026 | Der Betrieb bleibt lokal, ohne Betriebsbudget. Ziele für Nutzerzahl und Verfügbarkeit werden erst vor einem öffentlichen Start festgelegt | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E13 | Soll KI Schadenangaben auswerten, mit welchen Zielen und wer verantwortet das? | Entschieden am 31.12.2026 | Ja, in drei Stufen: Angaben aus dem Text ziehen, Deckung einschätzen, für die Sachbearbeitung aufbereiten. Die KI schlägt nur vor und belegt jeden Vorschlag mit der Textstelle, eine Person entscheidet. Eigenes Modell, Messung vor dem Einsatz, zunächst nur erfundene Fälle. Verantwortlich ist die Rolle management | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E14 | Statistische Modelle für Schadenreserven: Datenmenge, Methode, Verantwortung? | Zurückgestellt | Braucht echte Schadendaten. Bis dahin gelten Pauschalen | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E15 | Kündigungsfristen: tägliche Kündigung des Kunden behalten? | Entschieden am 25.12.2026 | Für Kunden weiter täglich mit 14 Tagen als günstigere Regel, sofern die Rechtsprüfung das trägt. Fristen des Versicherers nach §§ 11, 38 und 111 VVG berichtigen | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E16 | E-Mail: Voreinstellung und Inhalt | Entschieden am 25.12.2026 | Hinweis ohne Vertragsdaten, voreingestellt an, abschaltbar. Werbung nie auf diesem Weg. Die Voreinstellung ist vor dem echten Versand rechtlich zu prüfen | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E17 | Einsprüche: Fristen und wer entscheidet | Entschieden am 25.12.2026 | Eingangsbestätigung am selben Tag, Antwort in 14 Tagen, Entscheidung durch eine unbeteiligte Person mit der Rolle internal, bei Kündigungen mit legal | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E18 | Umfang der Gerichtsverfahren | Entschieden am 25.12.2026 | Zuerst Schlichtung, Aufsicht und Klagen des Kunden, danach Abwehr für Kunden, zuletzt eigene Klagen und Mahnbescheide | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E19 | Unklare Identität beim Abschluss ohne Mitarbeitende | Entschieden am 25.12.2026 | Der Antragsteller weist sich über Portal oder Code an die gespeicherte Anschrift nach. Ohne Nachweis nach 14 Tagen eigener neuer Kunde, bei veralteten Angaben endet der Antrag. Doppelte Kunden sind dadurch möglich | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E20 | Erstattung nach Widerruf ohne zweite Person | Entschieden am 25.12.2026 | Automatisch, nur auf das Mandatskonto oder ein im Portal genanntes Konto. Schadenzahlungen brauchen weiter zwei Personen (E8) | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| E21 | Wer startet Rechtsabrufe, wer sieht die Mitarbeiterbeteiligung? | Entschieden | Abrufe: legal. Beteiligung: technical, nur lesend | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| E22 | Welche Leistungen erhält die neue Produktversion? | Entschieden | Fiktiv: Sach-, Personen- und Vermögensschäden, Mietsachschäden, geliehene Sachen, Gefälligkeiten, private und berufliche Schlüssel, Schäden durch kleine Kinder, Forderungsausfall | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| E23 | Welche Leistung führt, wenn mehrere decken? Ist der Dialog Pflicht? | Entschieden | Die speziellere Leistung führt. Der Dialog ist freiwillig, ohne ihn prüft eine Person | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| E24 | Welche Marktquellen und Produkte zuerst? | Entschieden | Privathaftpflicht in Deutschland, wenige Anbieter, zuerst deren Produktseiten | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| E25 | Rechtsgrundlage, Schutzstufen und Speicherdauer der Messung | Zwischenregel bis zur Rechtsprüfung | Einzelereignisse bleiben 12 Monate, drei Schutzstufen. Vor dem ersten Start ist eine Rechtsprüfung nötig | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| E26 | Was darf der Chatbot in der ersten Fassung? | Entschieden am 31.12.2026 | Nur Auskunft mit Quelle, keine Empfehlung. Erst Website, dann Portal, nur Deutsch | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| E27 | Dürfen Schadendaten für die Produktentwicklung ausgewertet werden? | Zwischenregel bis zur Rechtsprüfung | Bis zur Rechtsprüfung nur erzeugte Schäden | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| E28 | Wer übernimmt Tarifvorschläge? | Entschieden | Rolle internal, eine Person genügt | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| E29 | Welche Websites zuerst abrufen? | Entschieden | HUK-COBURG und ADAC zum Vergleich mit den vorhandenen Angaben, dazu drei bis acht weitere nach Wahl der Rolle legal | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| E30 | Zuschnitt der Gutachten | Entschieden am 27.12.2026 | Ein Gutachten umfasst Vorgänge mit derselben Rechtsfrage und stuft jeden einzeln ein | [recht/automatisierungsgutachten](recht/automatisierungsgutachten.md) |
| E31 | Umfang der fehlenden Prozesse | Entschieden am 27.12.2026 | Privathaftpflicht und Unternehmensprozesse, ohne Leben, Kranken und Kfz | [recht/automatisierungsgutachten](recht/automatisierungsgutachten.md) |
| E32 | Entfallen eigene Kontrollen ohne gesetzlichen Zwang? | Entschieden am 27.12.2026 | Gutachten nennen sie nur. Entschieden wird einzeln, siehe E37 bis E45 | [recht/automatisierungsgutachten](recht/automatisierungsgutachten.md) |
| E33 | Prüfung durch Menschen | Entschieden am 27.12.2026 | Freigabe durch die Rolle legal. Vor einem echten Betrieb zusätzlich eine juristische Prüfung | [recht/automatisierungsgutachten](recht/automatisierungsgutachten.md) |
| E34 | Welche Entscheidungen nutzen den Katalog zuerst? | Entschieden | Schadenentscheidung, Abschlag, Kündigung und Rücktritt durch den Versicherer. Einspruch folgt später | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| E35 | Wer nimmt neue Begründungen auf? | Entschieden | Rolle internal schlägt vor, Rolle legal gibt frei. Ein Freitext wird nie automatisch zur Vorlage | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| E36 | Darf die KI Schäden mit Gesundheitsdaten aufbereiten? | Zwischenregel bis zur Rechtsprüfung | Nein, bis die Rechtsprüfung vorliegt. Diese Fälle erhalten nur die Aufbereitung nach Regeln | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| E37 | Zweite Person bei jeder Schadenzahlung (E8) | Entschieden am 28.12.2026 | Entfällt für automatisch zugesagte Schäden bis zur Grenze aus E38. Sonst bleibt sie | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md) |
| E38 | Keine Betragsgrenze für Automatik | Entschieden am 28.12.2026 | 500 € je Schaden, 5.000 € je Tag als Startwerte der Demo. Fachlich nicht hergeleitet, im echten Betrieb beschließt die Geschäftsleitung | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md) |
| E39 | Admin gibt jeden Löschlauf frei | Entschieden am 28.12.2026 | Entfällt | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md) |
| E40 | Zweite Person bei eigenen Klagen | Entschieden am 28.12.2026 | Entfällt. Die Regel schlägt vor, eine sachkundige Person gibt frei | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md) |
| E41 | Zweite Person bestätigt jede Frist | Entschieden am 28.12.2026 | Bleibt, bis die Erkennung über längere Zeit fehlerfrei war. Eine versäumte Frist ist kaum zu heilen | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md) |
| E42 | Zweite Person bei jedem Experiment | Entschieden am 28.12.2026 | Entfällt innerhalb einer freigegebenen Art von Tests | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md) |
| E43 | Bestätigung jedes erkannten Tarifs (E28) | Entschieden am 28.12.2026 | Entfällt später: ab 200 geprüften Angaben mit höchstens 2 Prozent Fehlern | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md) |
| E44 | Mitarbeitende entscheiden über Stundungen | Entschieden am 28.12.2026 | Regel: bis 30 Tage, einmal in zwölf Monaten, ohne laufendes Kündigungsverfahren. Alles andere entscheidet eine Person | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md) |
| E45 | Ablehnung oder Kürzung auch mit Einwilligung nur durch Personen | Entschieden am 28.12.2026 | Bleibt. Erst nach anwaltlicher Prüfung neu entscheiden | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md) |
| E46 | Darf die App robots.txt, Vorbehalt und Nutzungsbedingungen vor der Freigabe selbst lesen? | Entschieden am 29.12.2026 | Ja, nur diese Seiten und höchstens einmal im Monat | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| E47 | Wie lange bleiben ganze Dokumente gespeichert? | Entschieden am 29.12.2026 | Bis die Angaben geprüft sind, höchstens 90 Tage danach. Dauerhaft bleiben Angaben, kurze Belege und Prüfsumme | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| E48 | Wie tief werden Leistungen erfasst? | Entschieden am 29.12.2026 | Alle Felder sind im Datenmodell. Leere Felder bleiben als „nicht bekannt“ sichtbar, zuerst zählt der Vergleich | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| E49 | Wer prüft die Musterantworten? | Entschieden am 29.12.2026 | Du prüfst jede Angabe selbst. Nach dem Probelauf vergleichen zwei Modellfamilien, bei Widerspruch prüft eine Person | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| E50 | Womit wird ausgelesen? | Entschieden am 29.12.2026 | Drei Wege zur Wahl: externes Modell, gemieteter Rechner, eigener Rechner bei Eignung. Die Auswahl zeigt offene Rechtsfragen | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| E51 | Dürfen Anbieter angefragt oder Daten lizenziert werden? | Entschieden am 29.12.2026 | Keine Anfragen an Anbieter und keine Lizenzdaten. Lücken bleiben sichtbar mit Grund. Geschlossen werden sie nur durch öffentlich zugängliche Dokumente, die über freigegebene Quellen oder manuellen Upload kommen | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| E52 | Wann folgen weitere Sparten? | Entschieden am 29.12.2026 | Erst nach Abnahme der Privathaftpflicht (Schritt 63). Bis dahin gilt „vorerst keine weitere Sparte“ (AP-38) | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| E53 | Dürfen echte Kundendaten an externe Modelle? | Entschieden am 30.12.2026 | Nein, bis die Datenschutzprüfung vorliegt | [ki/ki-zielbild](ki/ki-zielbild.md) |
| E54 | Welche Frontier-Modelle dienen als Referenz? | Entschieden am 30.12.2026 | Je Anbieter das aktuelle Spitzenmodell und ein kleineres zum Kostenvergleich, mit Kennung und Datum | [ki/ki-zielbild](ki/ki-zielbild.md) |
| E55 | Wer bestätigt die Ground Truth? | Entschieden am 30.12.2026 | Fachperson, bei Rechtsfragen die Rolle legal. Jeder Fall wird von zwei Personen geprüft, bei Abweichung entscheidet eine dritte | [ki/ki-zielbild](ki/ki-zielbild.md) |
| E56 | Welche Schwellen gelten für die Freigabe? | Entschieden am 30.12.2026 | 95 Prozent richtig, 99 Prozent verwertbar, 100 Prozent bei heiklen Fällen, keine erfundenen Angaben | [ki/ki-zielbild](ki/ki-zielbild.md) |
| E57 | Wer erzeugt Testfälle, wenn nur zwei Modelle verfügbar sind? | Entschieden am 31.12.2026 | Jedes prüft nur fremde Fälle. Mit nur einer Modellfamilie werden keine Fälle erzeugt | [ki/ki-zielbild](ki/ki-zielbild.md) |
| E58 | Dürfen Erzeuger und Prüfer aus derselben Modellfamilie stammen? | Entschieden am 31.12.2026 | Nein. Familie ist der Anbieter, bei eigenen Modellen die Herkunft der Gewichte | [ki/ki-zielbild](ki/ki-zielbild.md) |
| E59 | Wie viele Testfälle je Lauf? | Entschieden am 31.12.2026 | Zunächst 50 je Anwendungsgebiet | [ki/ki-zielbild](ki/ki-zielbild.md) |
| E65 | Welche erzeugten Testfälle werden geprüft, und was gilt ungeprüft? | Entschieden am 31.12.2026 | Abweichungen und eine Stichprobe bestandener Fälle (10 Prozent, mindestens 5). Ungeprüfte Fälle zählen mit | [ki/ki-zielbild](ki/ki-zielbild.md) |
| E60 | Welche Zugangswege je Anbieter externer Modelle? | Entschieden am 31.12.2026 | Zuerst die direkten Schnittstellen aller vier, ohne Kundendaten. Für Kundendaten später nur Wege mit Verarbeitung in der EU | [plaene/externe-modelle-plan](plaene/externe-modelle-plan.md) |
| E61 | Wie hoch ist die Monatsgrenze für externe Modelle? | Entschieden am 31.12.2026 | 25 Dollar für alle Anbieter zusammen, danach harte Sperre | [plaene/externe-modelle-plan](plaene/externe-modelle-plan.md) |
| E62 | Dürfen interne Prozessbeschreibungen an externe Anbieter? | Entschieden am 31.12.2026 | Ja, ohne Personenbezug und nur bei Zugängen ohne Training mit unseren Daten | [plaene/externe-modelle-plan](plaene/externe-modelle-plan.md) |
| E63 | Offizielle Pakete der Anbieter oder weiter die Standardbibliothek? | Entschieden am 31.12.2026 | Offizielle Pakete, freiwillig je eingerichtetem Anbieter. Nachteil: bis zu vier weitere Abhängigkeiten | [plaene/externe-modelle-plan](plaene/externe-modelle-plan.md) |
| E64 | Gilt der API-Schalter im Technischen Arbeitsplatz auch für den eigenen Modellserver? | Entschieden am 31.12.2026 | Nein. Der API-Schalter sperrt nur die externen Anbieter. Der eigene Modellserver bekommt einen eigenen Schalter. Standard für beide ist aus | [plaene/externe-modelle-plan](plaene/externe-modelle-plan.md) |
| E66 | Welcher zweite Faktor für Mitarbeitende? | Entschieden am 01.01.2027 | Code aus einer Authenticator-App, ohne Kosten und Zusatzgerät | [plaene/pflichtprozesse-plan](plaene/pflichtprozesse-plan.md) |
| E67 | Ab welcher Höhe ist ein Schaden ein Großschaden? | Entschieden am 01.01.2027 | 50.000 Euro. Darüber entscheiden zwei Personen der Geschäftsleitung. Vorschlag aus dem Plan, übernommen mit dem Auftrag zu Schritt 80 | [plaene/pflichtprozesse-plan](plaene/pflichtprozesse-plan.md), [schaden/personenschaeden-renten](schaden/personenschaeden-renten.md) |

## Ideen und Vorgaben

| Nr. | Bereich | Inhalt | Quelle | Stand | Schritte | Anmerkung | Beschreibung |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AP-1 | Rechtsdatenbank | Abrufe aus der Webapp starten, mit Sperre je Anbieter und Protokoll | Vorgabe vom 26. Dezember 2026 | Fertig | 27 | – | [recht/rechtsdatenbank-abrufe](recht/rechtsdatenbank-abrufe.md) |
| AP-2 | Rechtsdatenbank | Wer darf Abrufe starten? Entschieden: Rolle legal | AP-1 | Fertig | 27 | – | [recht/rechtsdatenbank-abrufe](recht/rechtsdatenbank-abrufe.md) |
| AP-3 | Rechtsdatenbank | Gesetzbücher vollständig statt Auszüge: BGB und ZPO | rechtsdatenbank.md, Abschnitt Bestand | Bei Bedarf | – | – | [recht/rechtsdatenbank](recht/rechtsdatenbank.md) |
| AP-4 | Rechtsdatenbank | Oberlandes- und Landgerichte in Bayern und Baden-Württemberg anbinden, Betreiber und robots.txt klären | rechtsdatenbank.md, Geprüfte Quellen | Bei Bedarf | – | Betreiber und robots.txt sind zu klären | [recht/rechtsdatenbank](recht/rechtsdatenbank.md) |
| AP-5 | Rechtsdatenbank | Oberlandes- und Landgerichte der übrigen Länder prüfen | rechtsdatenbank.md, Geprüfte Quellen | Bei Bedarf | – | – | [recht/rechtsdatenbank](recht/rechtsdatenbank.md) |
| AP-6 | Rechtsdatenbank | Altersversorgung bei der EIOPA, verbindliche EDSA-Beschlüsse | rechtsdatenbank.md, Aufsicht | Bei Bedarf | – | – | [recht/rechtsdatenbank](recht/rechtsdatenbank.md) |
| AP-7 | Rechtsdatenbank | Rechtskraft und spätere Überholung von Entscheidungen prüfen | rechtsdatenbank.md, Grenzen | Bei Bedarf | – | – | [recht/rechtsdatenbank](recht/rechtsdatenbank.md) |
| AP-8 | Rechtsdatenbank | Entscheidungen vor 2010 beim Bund | rechtsdatenbank.md, Auswahl | Bei Bedarf | – | – | [recht/rechtsdatenbank](recht/rechtsdatenbank.md) |
| AP-9 | Rechtsdatenbank | Rückruf für EU-Entscheidungen, sobald das Verzeichnis Löschungen meldet | rechtsdatenbank.md, Grenzen | Bei Bedarf | – | – | [recht/rechtsdatenbank](recht/rechtsdatenbank.md) |
| AP-10 | Tarif | Leistungen, Leistungstexte und Deckungsmerkmale im Produkt. Grundlage für AP-28, AP-29, AP-30 und Schritt 26 | umsetzungsplan.md, Schritt 26 | Fertig | 29 | – | [vertrag/leistungen-bedingungen](vertrag/leistungen-bedingungen.md) |
| AP-11 | Schaden | Schadenauswertung mit KI, Ziele, Dienst, Datenweitergabe und Budget klären (E13) | umsetzungsplan.md, Entscheidungen | Fertig | 26 | – | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| AP-12 | Produkte | Nächstes Produkt und offene Punkte der Privathaftpflicht (E11): mitversicherte Kinder, Alter bei Paaren, maßgeblicher Wohnort | umsetzungsplan.md, Entscheidungen | Teilweise fertig | 18 | – | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| AP-13 | Betrieb | Nutzerzahl, Verfügbarkeit, Budget (E12) | umsetzungsplan.md, Entscheidungen | Freigegeben | 19 | – | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| AP-14 | KI | Rechner und Budget für offene Modelle, Testlauf mit einem kleinen Modell (E10d) | compliance-entwicklungsplan.md | Fertig | 26 | – | [plaene/compliance-entwicklungsplan](plaene/compliance-entwicklungsplan.md) |
| AP-15 | Aufsicht | Umfang des Aufsichtsberichts (E10e) | compliance-entwicklungsplan.md | Fertig | 16 | – | [plaene/compliance-entwicklungsplan](plaene/compliance-entwicklungsplan.md) |
| AP-16 | Schaden | Statistische Modelle für Schadenreserven (E14) | umsetzungsplan.md, Entscheidungen | Bei Bedarf | – | – | [plaene/umsetzungsplan](plaene/umsetzungsplan.md) |
| AP-17 | Schaden | Erste Prämie nach § 37 VVG und Leistungsverlust nach § 38 Abs. 2 VVG in der Schadenprüfung | Stand Schadenprüfung | Fertig | 30 | § 37 nur als Hinweis | [schaden/schadendialog](schaden/schadendialog.md) |
| AP-18 | Schaden | Demo-Reserven nach Rückmeldung prüfen | schadenreserven.md | Bei Bedarf | – | – | [schaden/schadenreserven](schaden/schadenreserven.md) |
| AP-19 | Post | E-Mail-Adresse bestätigen lassen und Zustellfehler behandeln | email-hinweise.md | Fertig | – | Rückmeldungen der Post noch von Hand | [betrieb/email-hinweise](betrieb/email-hinweise.md) |
| AP-20 | Post | Schreiben an vertretene Kunden, Vollmacht | einsprueche-rechtsstreitigkeiten.md | Vor einem echten Betrieb nötig | – | – | [schaden/einsprueche-rechtsstreitigkeiten](schaden/einsprueche-rechtsstreitigkeiten.md) |
| AP-21 | Recht | Fristen, Texte und Reserven juristisch prüfen lassen (Verfahren, Abwehr, eigene Klagen) | verfahren.md, abwehr-fuer-kunden.md, eigene-klagen.md | Vor einem echten Betrieb nötig | – | – | [schaden/verfahren](schaden/verfahren.md), [schaden/abwehr-fuer-kunden](schaden/abwehr-fuer-kunden.md), [schaden/eigene-klagen](schaden/eigene-klagen.md) |
| AP-22 | Datenschutz | Interne Bewertungen, Notizen und Fristen in der Datenauskunft: zulässig? | auskunft-loeschung.md | Vor einem echten Betrieb nötig | – | – | [recht/auskunft-loeschung](recht/auskunft-loeschung.md) |
| AP-23 | Tests | Fehlschläge in test_beitragsanpassung für den 28. und 29. Februar 2028 | Testlauf | Fertig | 27 | – | – |
| AP-24 | Eigene Klagen | Verjährung, Zinsen, Kosten und Vollstreckung berechnen, bisher nur von Hand | eigene-klagen.md, Grenzen | Bei Bedarf | – | Offen ist nur die Vollstreckung | [schaden/eigene-klagen](schaden/eigene-klagen.md) |
| AP-25 | Eigene Klagen | Zu viel ausgezahlte Guthaben im Beitragskonto einklagen, dafür braucht es einen Verzicht | eigene-klagen.md, Grenzen | Bei Bedarf | – | – | [schaden/eigene-klagen](schaden/eigene-klagen.md) |
| AP-26 | Eigene Klagen | Auslandswohnsitz und Gerichtsstandsvereinbarungen | eigene-klagen.md, Grenzen | Bei Bedarf | – | – | [schaden/eigene-klagen](schaden/eigene-klagen.md) |
| AP-27 | Portal | Kundengerichtete Elemente messbar machen, Varianten für A/B-Tests (Register, Zuweisung, Schutzliste, Ereignisse, eigene Datenbank) | Vorgabe vom 26. Dezember 2026 | Fertig | 28, 32 | Website offen | [betrieb/experimente](betrieb/experimente.md), [betrieb/experimente-kundenverhalten](betrieb/experimente-kundenverhalten.md) |
| AP-28 | Portal, Website | KI-Beratung per Chatbot auf Website und im Portal, Selbstbedienung mit lokalen Modellen, Sprache als Perspektive | Vorgabe vom 26. Dezember 2026 | Vorschlag | 33 | – | [ki/ki-beratung-chatbot](ki/ki-beratung-chatbot.md) |
| AP-29 | Schaden | Zuordnung von Schäden zu mehreren Leistungen, Schadendialog mit Transkript, As-if-Auswertung, Vorbereitung für Preise je Leistung | Vorgabe vom 26. Dezember 2026 | Fertig | 30, 35 | – | [schaden/leistungszuordnung-schaden](schaden/leistungszuordnung-schaden.md), [vertrag/produktentwicklung](vertrag/produktentwicklung.md) |
| AP-30 | Produkte, Markt | Produktkatalog des Versicherungsmarktes, Leistungsvergleich in der Webapp, Marktpreise, Nachbau von Tarifen, Zuordnung von Preisen zu Leistungen (Webscraping) | Vorgabe vom 26. Dezember 2026 | Teilweise fertig | 31, 34 | – | [vertrag/marktkatalog](vertrag/marktkatalog.md), [vertrag/produktkatalog-markt](vertrag/produktkatalog-markt.md), [vertrag/produktentwicklung](vertrag/produktentwicklung.md) |
| AP-31 | Rechtsdatenbank, Aktuariat | Deckungsrückstellungsverordnung (DeckRV) und Rechnungslegungsverordnung (RechVersV) als eigene Rechtsakte aufnehmen | Prüfung vom 26. Dezember 2026, rechtsdatenbank.md, Bestand | Fertig | 27 | – | [recht/rechtsdatenbank](recht/rechtsdatenbank.md) |
| AP-32 | Rechtsdatenbank, Aktuariat | Fachpraxis erfassen: DAV-Standards und EIOPA-Leitlinien zu Schadenreserven und Rentenfällen. Sterbetafeln und Storno betreffen vor allem Leben und Kranken | Prüfung vom 26. Dezember 2026, rechtsdatenbank.md, Aufsicht | Zurückgestellt | – | – | [recht/rechtsdatenbank](recht/rechtsdatenbank.md) |
| AP-33 | Rechtsdatenbank, Aktuariat | Entscheidungen zu Beitragserhöhungen in der Schadenversicherung gezielt suchen (§ 40 VVG). §§ 163 und 203 VVG betreffen Leben und Kranken | Prüfung vom 26. Dezember 2026, rechtsdatenbank.md, Entscheidungen | Bei Bedarf | – | – | [recht/rechtsdatenbank](recht/rechtsdatenbank.md) |
| AP-34 | Webapp, Navigation | Mitarbeiterbeteiligung vom internen Bereich in den technischen Arbeitsplatz verschieben. Der technische Bereich bleibt lesend, das Anlegen von Prüfaufträgen wandert zur Rechtsdatenbank | Vorgabe vom 26. Dezember 2026 | Fertig | 27 | – | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| AP-35 | Öffentlicher Auftritt | Öffentlichen Auftritt gestalterisch überarbeiten; „Antrag bestätigen“ als gleichwertiger Einstieg in die Antragsstrecke neben der Tarifeingabe | Vorgabe vom 26. Dezember 2026 | Fertig | 28 | – | [betrieb/oeffentlicher-auftritt](betrieb/oeffentlicher-auftritt.md) |
| AP-36 | Produkte, Angebote | Gültigkeit von Angeboten je Produkt in der Produktversion festlegen statt fest 30 Tage (offer-demo-v1) | Vorgabe vom 26. Dezember 2026 | Fertig | 27 | – | [vertrag/angebotsgueltigkeit](vertrag/angebotsgueltigkeit.md) |
| AP-37 | Rechtsdatenbank | EIOPA-Bestand vervollständigen: 19 Positionen gespeichert, 145 Dokumente offen, weil der Anbieter Abrufe begrenzt | Abruflauf vom 26. Dezember 2026 | Fertig | 27 | – | [betrieb/umsetzung-aenderungen](betrieb/umsetzung-aenderungen.md) |
| AP-38 | Produkte, Markt | Marktkatalog auf alle in Deutschland aktiven Versicherungsprodukte erweitern, nicht nur Privathaftpflicht. Je Sparte eigene Quellen, Vergleichsfelder und Prüfpfade. Ziel: Produktentwicklung aus dem gesamten Markt | Vorgabe vom 26. Dezember 2026 | Zurückgestellt | – | Folgt nach der Privathaftpflicht (E52) | [vertrag/marktprodukte](vertrag/marktprodukte.md) |
| AP-39 | Produkte, Markt | Liste aller am deutschen Markt aktiven Produkte mit ihren Leistungen, ohne Agenten pflegbar. Erkundbar in der Webapp (interne Steuerung). Falls eine laufende Pflege nicht möglich ist: einzelne Produkte aus der Webapp heraus abrufbar machen | Vorgabe vom 26. Dezember 2026 | Fertig | 36 | Quellen noch nicht freigegeben | [vertrag/marktprodukte](vertrag/marktprodukte.md) |
| AP-40 | Produkte, Markt | Websites aller Versicherer hinterlegen, möglichst mit der Adresse der Leistungsinhalte oder einem anderen Weg dorthin | Vorgabe vom 26. Dezember 2026 | Fertig | 37 | Quellen noch nicht freigegeben | [vertrag/marktprodukte](vertrag/marktprodukte.md) |
| AP-41 | Webapp, Recht | In der Mitarbeiterbeteiligung kennzeichnen, ob ein rechtlicher Zwang zur Beteiligung besteht | Vorgabe vom 26. Dezember 2026 | Fertig | – | Nicht juristisch geprüft | [kunden/mitarbeit-automatisierung](kunden/mitarbeit-automatisierung.md) |
| AP-42 | Produkte, Markt, Webapp | Grafische Übersicht der Anbieter in der Privathaftpflicht mit Tarifen und bekannten Leistungen | Vorgabe vom 26. Dezember 2026 | Fertig | 38 | – | [vertrag/marktprodukte](vertrag/marktprodukte.md) |
| AP-43 | Produkte, Markt | Tarife und Leistungen aus freigegebenen Produktseiten nach festen Regeln vorschlagen, eine Person bestätigt | Vorgabe vom 26. Dezember 2026 | Fertig | 39 | – | [vertrag/tarifvorschlaege](vertrag/tarifvorschlaege.md) |
| AP-44 | Recht, alle Prozesse, Webapp | Vorgabe: alle Systeme so weit automatisieren, wie das Gesetz es erlaubt, vorgeschriebene Beteiligung nur so weit wie nötig. Dazu Gutachten je vorhandenem und fehlendem versicherungstypischen Prozess, gespeichert und in der Webapp auffindbar | Vorgabe vom 27. Dezember 2026 | Fertig | 40, 41, 42, 43 | Keines der Gutachten ist freigegeben | [recht/automatisierungsgutachten](recht/automatisierungsgutachten.md) |
| AP-45 | Schaden, Kündigung | Jeden Fall vor der Bearbeitung durch KI aufbereiten. Begründungen aus einem Katalog in der Datenbank wählen, Freitext nur ohne passende Begründung | Vorgabe vom 27. Dezember 2026 | Teilweise fertig | 44, 45 | – | [schaden/fallaufbereitung-begruendungen](schaden/fallaufbereitung-begruendungen.md) |
| AP-46 | Webapp, Schaden | Einwilligung in die Sofortbearbeitung durch KI im Portal und je Schaden, zunächst aus. Hinweistexte hinter dem „i“ | Vorgabe vom 27. Dezember 2026 | Fertig | – | Die KI-Entscheidung selbst ist offen, siehe Schritt 56 | [recht/sofortentscheidung-einwilligung](recht/sofortentscheidung-einwilligung.md), [betrieb/hinweistexte](betrieb/hinweistexte.md) |
| AP-47 | Alle Prozesse | Umbau auf so wenig menschlichen Aufwand wie erlaubt, unter der Annahme richtiger Gutachten | Vorgabe vom 28. Dezember 2026 | Teilweise fertig | 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 74, 75, 76, 77, 78, 79, 80, 81, 82 | – | [plaene/automatisierungsumbau](plaene/automatisierungsumbau.md), [plaene/pflichtprozesse-plan](plaene/pflichtprozesse-plan.md) |
| AP-48 | Produkte, Markt | Vertraglich zugesicherte Leistungen aller Produkte am Markt kennen und lokal speichern, aus Bedingungen statt Werbeseiten | Vorgabe vom 29. Dezember 2026 | Vorschlag | 57, 58, 59, 60, 61, 62, 63 | – | [plaene/marktleistungen-plan](plaene/marktleistungen-plan.md) |
| AP-49 | KI, Benchmarks | Wo lokale Modelle vorgesehen sind, auch externe Modelle wie Claude oder ChatGPT nutzbar machen. Benchmarks je Anwendungsgebiet, mit Ground Truth oder, wo sie fehlt, mit den Frontier-Modellen von OpenAI und Anthropic als Ziel | Vorgabe vom 29. Dezember 2026 | Fertig | 64, 65, 66 | – | [ki/ki-zielbild](ki/ki-zielbild.md) |
| AP-50 | Übersicht | Übersicht über das Projekt zurückgewinnen: Stand, Menü, Dokumente, Wissensdatei | Vorgabe vom 30. Dezember 2026 | Teilweise fertig | 67, 68, 69, 70 | – | [aenderungsplanung](aenderungsplanung.md) |
| AP-51 | KI, Webapp | Neben eigenen Modellen auch externe Modelle von Anthropic, OpenAI, Google und Mistral betreiben, mit Umbau von Backend und Webapp | Vorgabe vom 31. Dezember 2026 | Teilweise fertig | 64, 71, 72, 73 | – | [plaene/externe-modelle-plan](plaene/externe-modelle-plan.md) |
