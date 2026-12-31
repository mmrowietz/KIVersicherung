# KIVersicherung

Erste lokale Webapp für die Übersicht der Versicherungs-Module.

## Starten

Voraussetzung ist Python 3.10 oder neuer. Die App läuft unter Linux und macOS ohne zusätzliche Python-Pakete, unter Windows wird `tzdata` benötigt. Nur für [Dokumente als PDF](docs/dokumente-pdf.md) wird `fpdf2` benötigt, unter Ubuntu mit `sudo apt install python3-fpdf`. Externe KI-Modelle sind freiwillig und anfangs ausgeschaltet, siehe [Modellzugang](docs/modellzugang.md#externe-anbieter-einrichten).

```bash
python3 -m backend
```

Danach die angezeigte lokale Adresse im Browser öffnen (standardmäßig <http://127.0.0.1:8000>). Mit `PORT=8080 python3 -m backend` lässt sich ein anderer Port verwenden. Der Server entscheidet einmal täglich über [Verlängerungen](docs/vertragsverlaengerung.md), erstellt fällige Folgerechnungen und [Mahnungen](docs/mahnung.md) und schlägt [Kündigungen](docs/versichererkuendigung.md) vor, siehe [docs/tageslauf.md](docs/tageslauf.md). Zahlungen und offene Posten beschreibt [docs/zahlungen.md](docs/zahlungen.md), Raten und Lastschriftmandate [docs/zahlweise-mandat.md](docs/zahlweise-mandat.md), den Wechsel des Versicherungsnehmers [docs/versicherungsnehmerwechsel.md](docs/versicherungsnehmerwechsel.md), den Todesfall [docs/todesfall.md](docs/todesfall.md), Auskunft und Löschung [docs/auskunft-loeschung.md](docs/auskunft-loeschung.md).

Für Kundenportal, interne Steuerung, technischen Arbeitsplatz und Kontenverwaltung ist ein Konto nötig. Das erste Konto entsteht auf dem Server, die für Mitarbeitende unter `/verwaltung`. Kunden richten ihres mit einem Code selbst ein:

```bash
python3 -m backend.auth create mein-name --role admin --role internal --role technical
```

Details stehen in [docs/zugriff-und-konten.md](docs/zugriff-und-konten.md). Den Umgang mit dem Geburtsdatum beschreibt [docs/datenschutz-loeschkonzept.md](docs/datenschutz-loeschkonzept.md).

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

Die Fensterstruktur und ihre Akzeptanzkriterien sind in [docs/webapp-navigation.md](docs/webapp-navigation.md) beschrieben. Die Tests der Navigation lassen sich mit `node --test tests/navigation.test.mjs` ausführen.

Die Webapp zeigt unter **Datenarchitektur** die geplanten Schichten und Datenbeziehungen. Das Datenbankgerüst und die vorgesehenen Schnittstellen sind in [docs/datenarchitektur.md](docs/datenarchitektur.md) beschrieben. Die allgemeine Datenarchitektur ist teilweise umgesetzt. Lokale Berechnungs-, Antrags- und Vertragshistorien sind angebunden.

Unter **Prozesswege** zeigt die Webapp die modularen Prozessdefinitionen und ihre beteiligten Fachmodule. Aufbau und Grenzen der Ausführung stehen in [docs/prozesse.md](docs/prozesse.md). Für Agenten enthält [knowledge/project.json](knowledge/project.json) die Einstiegspunkte und Prüfkommandos.

Geschäftsvorfälle und ihre Folgen sind je Sparte und Produkt im [Vorgangskatalog](docs/vorgangskatalog.md) definiert.

Der erste fachliche Entwurf steht in [docs/fachliche-grundlagen.md](docs/fachliche-grundlagen.md).

Die lokale Ereignishistorie und der Worker sind in [docs/automatisierung.md](docs/automatisierung.md) beschrieben.

Das Modul Law, Compliance & Reporting bietet eine vorläufige Prüfung der Prozessdokumentation und einen JSON-Berichtsentwurf. Gesetze, EU-Rechtsakte und Entscheidungen führt die [Rechtsdatenbank](docs/rechtsdatenbank.md), gefüllt mit `python3 -m backend.jobs.legal_import` und `python3 -m backend.jobs.legal_decisions`. Ein optionaler [KI-Agent](docs/ki-agent.md) mit selbst betriebenem Sprachmodell schlägt Interpretationen und Befunde vor. Die Grenzen des Beispielkatalogs und die benötigten fachlichen Entscheidungen stehen in [docs/law-compliance-reporting.md](docs/law-compliance-reporting.md). Die Backend-Tests laufen mit `python3 -m unittest discover -s tests`.

Wie Schäden im Dialog den Leistungen zugeordnet werden, steht in [docs/schadendialog.md](docs/schadendialog.md).

Den internen Vergleich eigener Leistungen mit Tarifen anderer Versicherer beschreibt [docs/marktkatalog.md](docs/marktkatalog.md), die Suche nach Versicherern, ihren Websites und Tarifen [docs/marktprodukte.md](docs/marktprodukte.md). Vergleiche von Darstellungen im Kundenportal beschreibt [docs/experimente.md](docs/experimente.md).

Unter **Neuanträge** lässt sich der lokale Demo-Vertragsabschluss mit bitemporaler Historie ausprobieren. Bedienung und API stehen in [docs/neuantragsstrecke.md](docs/neuantragsstrecke.md). Regeln und Identitätsnachweis beschreibt [docs/automatischer-abschluss.md](docs/automatischer-abschluss.md), Bedingungen und Zustimmungen [docs/vorvertragliche-unterlagen.md](docs/vorvertragliche-unterlagen.md), den Zugang zum Kundenportal [docs/portalzugang.md](docs/portalzugang.md). Auskunft, Löschung und Berichtigung durch Kunden mit zweitem Faktor beschreibt [docs/kundenportal-daten.md](docs/kundenportal-daten.md). Den Code dafür legt die Demo unter `data/mailausgang/` oder `data/postausgang/` ab.

Nachrichten zwischen Kunde und Versicherer beschreibt [docs/postfach.md](docs/postfach.md), hochgeladene Dateien und ihre Prüfung [docs/dateianhaenge.md](docs/dateianhaenge.md). Hinweise per E-Mail auf neue Post beschreibt [docs/email-hinweise.md](docs/email-hinweise.md). Die Einwilligung in eine spätere Sofortbearbeitung durch KI beschreibt [docs/sofortentscheidung-einwilligung.md](docs/sofortentscheidung-einwilligung.md), die Hinweise hinter dem „i“ [docs/hinweistexte.md](docs/hinweistexte.md). Wie die App Fälle vor einer Entscheidung aufbereitet und Begründungen aus einem Katalog anbietet, beschreibt [docs/fallaufbereitung-begruendungen.md](docs/fallaufbereitung-begruendungen.md). Einsprüche gegen Entscheidungen beschreibt [docs/einsprueche.md](docs/einsprueche.md), ihre Bewertung und Entscheidung [docs/einspruch-entscheidung.md](docs/einspruch-entscheidung.md). Schlichtung, Aufsichtsbeschwerden und Klagen des Kunden beschreibt [docs/verfahren.md](docs/verfahren.md), die Verteidigung des Kunden gegen Klagen Geschädigter [docs/abwehr-fuer-kunden.md](docs/abwehr-fuer-kunden.md), eigene Klagen und Mahnbescheide [docs/eigene-klagen.md](docs/eigene-klagen.md).

Leistungsideen und Preise je Leistung erprobt die Seite **Produktentwicklung** an erzeugten Daten, siehe [docs/produktentwicklung.md](docs/produktentwicklung.md).

An welchen Abläufen Mitarbeitende noch beteiligt sind, ob ein Gesetz das verlangt und was sich automatisieren lässt, zeigt [docs/mitarbeit-automatisierung.md](docs/mitarbeit-automatisierung.md).

Wer einen automatischen Ablauf verantwortet, ihn anhält oder neue Regeln freigibt, beschreibt [docs/aufsicht-automatik.md](docs/aufsicht-automatik.md). Alle Fälle, die eine Person brauchen, sammelt der [Arbeitskorb](docs/arbeitskorb.md). Welche [Folgearbeiten](docs/folgearbeiten.md) Regeln selbst erledigen, etwa kurze Zahlungsaufschübe oder den monatlichen Löschlauf, ist getrennt beschrieben. Zuständige benennt die Rolle `management`, die ein Admin vergibt.

Die technischen und fachlichen Gültigkeitsintervalle sind in [docs/gueltigkeitsintervalle.md](docs/gueltigkeitsintervalle.md) beschrieben. Fachliche Tage folgen der deutschen Zeit, siehe [docs/fachlicher-tag.md](docs/fachlicher-tag.md).

Unter **Datenbank-Explorer** lassen sich die lokalen Datenbanken als Karte, ihre Tabellen und Datensätze lesend ansehen. Siehe [docs/datenbank-explorer.md](docs/datenbank-explorer.md).

Alle lokalen Anwendungstabellen besitzen Zeitspalten. Zeitquellen und Migration stehen in [docs/temporalitaet-tabellen.md](docs/temporalitaet-tabellen.md).

Kundenzuordnung und Vertragsgrenzen sind in [docs/kunden-vertragsgrenzen.md](docs/kunden-vertragsgrenzen.md) beschrieben.

Produktbasierte Antragsprüfung und Statushistorie sind in [docs/antragspruefung.md](docs/antragspruefung.md) beschrieben.

Sparten, Produkte und Produktversionen sind öffentlich unter `/#/produkte` und technisch unter `/technik` zugänglich. Routen, API und Tests stehen in [docs/produktnavigation.md](docs/produktnavigation.md). Die Oberflächentests laufen mit `node --test tests/*.test.mjs` (Node.js 18 oder neuer).

Die flache Speicherung von Tarifparametern und Kundenmerkmalen ist in [docs/flache-tarifparameter.md](docs/flache-tarifparameter.md) beschrieben.

Kundenhistorie, Identitätsprüfung und Zusammenführungen sind in [docs/kundenidentitaet.md](docs/kundenidentitaet.md) beschrieben.

Die neuen Skalierbarkeitsleitlinien und die aktuelle Neubewertung stehen in [docs/skalierbarkeit-bewertung.md](docs/skalierbarkeit-bewertung.md).
