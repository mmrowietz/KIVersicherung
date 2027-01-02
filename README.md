# KIVersicherung

Erste lokale Webapp für die Übersicht der Versicherungs-Module.

## Starten

Voraussetzung ist Python 3.10 oder neuer. Die App läuft unter Linux und macOS ohne zusätzliche Python-Pakete, unter Windows wird `tzdata` benötigt. Nur für [Dokumente als PDF](docs/betrieb/dokumente-pdf.md) wird `fpdf2` benötigt, unter Ubuntu mit `sudo apt install python3-fpdf`. Externe KI-Modelle sind freiwillig und anfangs ausgeschaltet, siehe [Modellzugang](docs/ki/modellzugang.md#externe-anbieter-einrichten).

```bash
python3 -m backend
```

Danach die angezeigte lokale Adresse im Browser öffnen (standardmäßig <http://127.0.0.1:8000>). Mit `PORT=8080 python3 -m backend` lässt sich ein anderer Port verwenden. Der Server entscheidet einmal täglich über [Verlängerungen](docs/vertrag/vertragsverlaengerung.md), erstellt fällige Folgerechnungen und [Mahnungen](docs/zahlung/mahnung.md) und schlägt [Kündigungen](docs/vertrag/versichererkuendigung.md) vor, siehe [docs/betrieb/tageslauf.md](docs/betrieb/tageslauf.md). Zahlungen und offene Posten beschreibt [docs/zahlung/zahlungen.md](docs/zahlung/zahlungen.md), Raten und Lastschriftmandate [docs/zahlung/zahlweise-mandat.md](docs/zahlung/zahlweise-mandat.md), den Wechsel des Versicherungsnehmers [docs/kunden/versicherungsnehmerwechsel.md](docs/kunden/versicherungsnehmerwechsel.md), den Todesfall [docs/kunden/todesfall.md](docs/kunden/todesfall.md), Auskunft und Löschung [docs/recht/auskunft-loeschung.md](docs/recht/auskunft-loeschung.md).

Für Kundenportal, interne Steuerung, technischen Arbeitsplatz und Kontenverwaltung ist ein Konto nötig. Das erste Konto entsteht auf dem Server, die für Mitarbeitende unter `/verwaltung`. Mitarbeitende brauchen zusätzlich eine Authenticator-App, die Einrichtung startet bei der ersten Anmeldung. Kunden richten ihres mit einem Code selbst ein:

```bash
python3 -m backend.auth create mein-name --role admin --role internal --role technical
```

In einem neu angelegten Bestand sind Neuanträge und automatische Entscheidungen zunächst gesperrt. Nötig sind die [Produktfreigabe](docs/vertrag/produktfreigabe.md#neue-und-vorhandene-bestände) und die [Folgenabschätzung](docs/recht/datenschutz-nachweise.md).

Details stehen in [docs/kunden/zugriff-und-konten.md](docs/kunden/zugriff-und-konten.md). Tägliche Sicherungen und die Wiederherstellung beschreibt [docs/betrieb/it-betrieb.md](docs/betrieb/it-betrieb.md). `KIV_BACKUP_DIR` legt sie auf einen anderen Datenträger. Den Umgang mit dem Geburtsdatum beschreibt [docs/recht/datenschutz-loeschkonzept.md](docs/recht/datenschutz-loeschkonzept.md).

## Projektstand

Was fertig ist, was als Nächstes möglich ist und was auf eine Entscheidung wartet, zeigt der [Projektstand](docs/projektstand.md). In der Webapp steht er im technischen Arbeitsplatz.

## Projektstruktur

```text
webapp/                 Statische Weboberfläche
  index.html
  styles.css
  app.js
  navigation.mjs        Navigation und Filterlogik
backend/                Lokaler Webserver und API
  api/                  HTTP-Routen
  modules/              Modulkatalog und fachliche Modulbereiche
```

Die Weboberfläche bezieht den Modulkatalog aus `GET /api/internal/modules`. Die Modulordner enthalten zunächst ihre fachlichen Zuständigkeiten; dort kann die jeweilige Backend-Logik schrittweise ergänzt werden.

Die Fensterstruktur und ihre Akzeptanzkriterien sind in [docs/betrieb/webapp-navigation.md](docs/betrieb/webapp-navigation.md) beschrieben. Die Tests der Navigation lassen sich mit `node --test tests/navigation.test.mjs` ausführen.

Die Webapp zeigt unter **Datenarchitektur** die geplanten Schichten und Datenbeziehungen. Das Datenbankgerüst und die vorgesehenen Schnittstellen sind in [docs/betrieb/datenarchitektur.md](docs/betrieb/datenarchitektur.md) beschrieben. Die allgemeine Datenarchitektur ist teilweise umgesetzt. Lokale Berechnungs-, Antrags- und Vertragshistorien sind angebunden.

Unter **Prozesswege** zeigt die Webapp die modularen Prozessdefinitionen und ihre beteiligten Fachmodule. Aufbau und Grenzen der Ausführung stehen in [docs/betrieb/prozesse.md](docs/betrieb/prozesse.md). Für Agenten enthält [knowledge/project.json](knowledge/project.json) die Einstiegspunkte, Dokumentenliste und Prüfkommandos. Die Architektur liegt je Fachbereich in `knowledge/bereiche/`.

Geschäftsvorfälle und ihre Folgen sind je Sparte und Produkt im [Vorgangskatalog](docs/betrieb/vorgangskatalog.md) definiert.

Der erste fachliche Entwurf steht in [docs/recht/fachliche-grundlagen.md](docs/recht/fachliche-grundlagen.md).

Die lokale Ereignishistorie und der Worker sind in [docs/betrieb/automatisierung.md](docs/betrieb/automatisierung.md) beschrieben.

Das Modul Law, Compliance & Reporting bietet eine vorläufige Prüfung der Prozessdokumentation und einen JSON-Berichtsentwurf. Gesetze, EU-Rechtsakte und Entscheidungen führt die [Rechtsdatenbank](docs/recht/rechtsdatenbank.md), gefüllt mit `python3 -m backend.jobs.legal_import` und `python3 -m backend.jobs.legal_decisions`. Ein optionaler [KI-Agent](docs/ki/ki-agent.md) mit selbst betriebenem Sprachmodell schlägt Interpretationen und Befunde vor. Die Grenzen des Beispielkatalogs und die benötigten fachlichen Entscheidungen stehen in [docs/recht/law-compliance-reporting.md](docs/recht/law-compliance-reporting.md). Die Backend-Tests laufen mit `python3 -m unittest discover -s tests`.

Wie Schäden im Dialog den Leistungen zugeordnet werden, steht in [docs/schaden/schadendialog.md](docs/schaden/schadendialog.md).

Den internen Vergleich eigener Leistungen mit Tarifen anderer Versicherer beschreibt [docs/vertrag/marktkatalog.md](docs/vertrag/marktkatalog.md), die Suche nach Versicherern, ihren Websites und Tarifen [docs/vertrag/marktprodukte.md](docs/vertrag/marktprodukte.md). Vergleiche von Darstellungen im Kundenportal beschreibt [docs/betrieb/experimente.md](docs/betrieb/experimente.md).

Unter **Neuanträge** lässt sich der lokale Demo-Vertragsabschluss mit bitemporaler Historie ausprobieren. Bedienung und API stehen in [docs/vertrag/neuantragsstrecke.md](docs/vertrag/neuantragsstrecke.md). Regeln und Identitätsnachweis beschreibt [docs/vertrag/automatischer-abschluss.md](docs/vertrag/automatischer-abschluss.md), Bedingungen und Zustimmungen [docs/vertrag/vorvertragliche-unterlagen.md](docs/vertrag/vorvertragliche-unterlagen.md), den Zugang zum Kundenportal [docs/kunden/portalzugang.md](docs/kunden/portalzugang.md). Auskunft, Löschung und Berichtigung durch Kunden mit zweitem Faktor beschreibt [docs/kunden/kundenportal-daten.md](docs/kunden/kundenportal-daten.md). Den Code dafür legt die Demo unter `data/mailausgang/` oder `data/postausgang/` ab.

Kontoauszüge, die Auszahlung von Guthaben und die Sanktionsprüfung beschreibt [docs/zahlung/zahlungsverkehr.md](docs/zahlung/zahlungsverkehr.md). Auszüge und Liste sind erfunden, eine Bank ist nicht angebunden.

Kleine Sachschäden mit bestätigter und belegter Forderung prüft eine feste Regel, siehe [docs/schaden/kleine-schaeden.md](docs/schaden/kleine-schaeden.md). Sie rechnet nur mit, bis die Geschäftsleitung sie unter **Automatische Abläufe** freigibt.

Nachrichten zwischen Kunde und Versicherer beschreibt [docs/betrieb/postfach.md](docs/betrieb/postfach.md), hochgeladene Dateien und ihre Prüfung [docs/betrieb/dateianhaenge.md](docs/betrieb/dateianhaenge.md). Wie eine Regel eilige Nachrichten und Fristen markiert und eine KI dabei hilft, beschreibt [docs/betrieb/post-mit-ki.md](docs/betrieb/post-mit-ki.md). Hinweise per E-Mail auf neue Post beschreibt [docs/betrieb/email-hinweise.md](docs/betrieb/email-hinweise.md). Die Einwilligung in eine spätere Sofortbearbeitung durch KI beschreibt [docs/recht/sofortentscheidung-einwilligung.md](docs/recht/sofortentscheidung-einwilligung.md), die Hinweise hinter dem „i“ [docs/betrieb/hinweistexte.md](docs/betrieb/hinweistexte.md). Wie die App Fälle vor einer Entscheidung aufbereitet und Begründungen aus einem Katalog anbietet, beschreibt [docs/schaden/fallaufbereitung-begruendungen.md](docs/schaden/fallaufbereitung-begruendungen.md). Einsprüche gegen Entscheidungen beschreibt [docs/schaden/einsprueche.md](docs/schaden/einsprueche.md), ihre Bewertung und Entscheidung [docs/schaden/einspruch-entscheidung.md](docs/schaden/einspruch-entscheidung.md). Schlichtung, Aufsichtsbeschwerden und Klagen des Kunden beschreibt [docs/schaden/verfahren.md](docs/schaden/verfahren.md), die Verteidigung des Kunden gegen Klagen Geschädigter [docs/schaden/abwehr-fuer-kunden.md](docs/schaden/abwehr-fuer-kunden.md), eigene Klagen und Mahnbescheide [docs/schaden/eigene-klagen.md](docs/schaden/eigene-klagen.md). Den Rückgriff bei Dritten nach einer Schadenzahlung und den Umgang mit Betrugshinweisen beschreibt [docs/schaden/rueckgriff.md](docs/schaden/rueckgriff.md).

Konten für Mitarbeitende können aus einer [Personaldatei](docs/betrieb/konten-personaldatei.md) entstehen. [Besondere Rechte](docs/betrieb/besondere-rechte.md) sind befristet.

Leistungsideen und Preise je Leistung erprobt die Seite **Produktentwicklung** an erzeugten Daten, siehe [docs/vertrag/produktentwicklung.md](docs/vertrag/produktentwicklung.md).

An welchen Abläufen Mitarbeitende noch beteiligt sind, ob ein Gesetz das verlangt und was sich automatisieren lässt, zeigt [docs/kunden/mitarbeit-automatisierung.md](docs/kunden/mitarbeit-automatisierung.md).

Den internen Bericht zu Verträgen, Beiträgen, Schäden, Zahlungen und Reserven je Quartal beschreibt [docs/recht/quartalsbericht.md](docs/recht/quartalsbericht.md).

Wer einen automatischen Ablauf verantwortet, ihn anhält oder neue Regeln freigibt, beschreibt [docs/betrieb/aufsicht-automatik.md](docs/betrieb/aufsicht-automatik.md). Alle Fälle, die eine Person brauchen, sammelt der [Arbeitskorb](docs/betrieb/arbeitskorb.md). Welche [Folgearbeiten](docs/betrieb/folgearbeiten.md) Regeln selbst erledigen, etwa kurze Zahlungsaufschübe oder den monatlichen Löschlauf, ist getrennt beschrieben. Zuständige benennt die Rolle `management`, die ein Admin vergibt.

Die technischen und fachlichen Gültigkeitsintervalle sind in [docs/vertrag/gueltigkeitsintervalle.md](docs/vertrag/gueltigkeitsintervalle.md) beschrieben. Fachliche Tage folgen der deutschen Zeit, siehe [docs/betrieb/fachlicher-tag.md](docs/betrieb/fachlicher-tag.md).

Unter **Datenbank-Explorer** lassen sich die lokalen Datenbanken als Karte, ihre Tabellen und Datensätze lesend ansehen. Siehe [docs/betrieb/datenbank-explorer.md](docs/betrieb/datenbank-explorer.md).

Alle lokalen Anwendungstabellen besitzen Zeitspalten. Zeitquellen und Migration stehen in [docs/vertrag/temporalitaet-tabellen.md](docs/vertrag/temporalitaet-tabellen.md).

Kundenzuordnung und Vertragsgrenzen sind in [docs/kunden/kunden-vertragsgrenzen.md](docs/kunden/kunden-vertragsgrenzen.md) beschrieben.

Produktbasierte Antragsprüfung und Statushistorie sind in [docs/vertrag/antragspruefung.md](docs/vertrag/antragspruefung.md) beschrieben.

Sparten, Produkte und Produktversionen sind öffentlich unter `/#/produkte` und technisch unter `/technik` zugänglich. Routen, API und Tests stehen in [docs/betrieb/produktnavigation.md](docs/betrieb/produktnavigation.md). Die Oberflächentests laufen mit `node --test tests/*.test.mjs` (Node.js 18 oder neuer).

Die flache Speicherung von Tarifparametern und Kundenmerkmalen ist in [docs/vertrag/flache-tarifparameter.md](docs/vertrag/flache-tarifparameter.md) beschrieben.

Kundenhistorie, Identitätsprüfung und Zusammenführungen sind in [docs/kunden/kundenidentitaet.md](docs/kunden/kundenidentitaet.md) beschrieben.

Die neuen Skalierbarkeitsleitlinien und die aktuelle Neubewertung stehen in [docs/plaene/skalierbarkeit-bewertung.md](docs/plaene/skalierbarkeit-bewertung.md).
