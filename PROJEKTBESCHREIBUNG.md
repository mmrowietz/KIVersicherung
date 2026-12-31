# Projektbeschreibung: KIVersicherung

> **Status:** Erste Sammlung – Inhalte und Entscheidungen sind noch zu ergänzen.

Wir bauen eine virtuelle Versicherungsfirma.
Das Interface soll eine webapp sein, die lokal gehostet wird.
Das backend soll modular und entsprechend best practices gecoded sein. 
Die verschiedenen Funktionen einer Versicherung

1. Struktur der Webapp
- Eine Übersichtsseite, die die verschiedenen module und deren funktionen und verknüpfungen untereinander darstellt


2. Module:

Als erste fachliche Struktur schlage ich die folgenden Module vor. Sie bilden typische Aufgaben einer Versicherung ab und sollten im Backend möglichst klar voneinander getrennt sein. Die genaue Auswahl und der Umfang können wir im Projektverlauf festlegen.

- **Kundenverwaltung:** Kundinnen und Kunden, Kontakte, Adressen und Kommunikationshistorie verwalten. Andere Module greifen auf dieselben Kundendaten zu.
- **Produkte und Tarife:** Versicherungsprodukte, Tarifvarianten, Bedingungen und Gültigkeitszeiträume beschreiben.
- **Angebote und Beratung:** Bedarf erfassen, passende Produkte und Tarife ermitteln sowie Angebote erstellen und nachverfolgen.
- **Verträge und Bestände:** Anträge und Policen verwalten, Vertragsstatus und Laufzeiten abbilden sowie Änderungen und Kündigungen dokumentieren.
- **Schadenmanagement:** Schadenmeldungen aufnehmen, Fälle bearbeiten, benötigte Unterlagen erfassen und Entscheidungen nachvollziehbar festhalten.
- **Rechnungen und Zahlungen:** Beiträge, Fälligkeiten, Rechnungen, Zahlungseingänge und Erstattungen abbilden.
- **Dokumente und Kommunikation:** Dokumente Verträgen und Schadenfällen zuordnen sowie Vorlagen und Korrespondenz verwalten.
- **Regeln und Berechtigungen:** Fachliche Regeln zentral pflegen und festlegen, welche Rollen Daten sehen oder Aktionen ausführen dürfen.
- **Übersicht und Auswertungen:** Kennzahlen und den Bearbeitungsstand der Module auf einer Übersichtsseite darstellen.
- **Law, Compliance & Reporting:** Eine fortlaufend aktualisierte Datenbank relevanter Gesetze, Gerichtsentscheidungen und Aufsichtsveröffentlichungen planen. Ein KI-Agent soll Prozesse anhand dieser Quellen beurteilen und belegbare Berichtsentwürfe zur fachlichen Prüfung erstellen. Rechtsraum, zuständige Behörde und Berichtsanforderungen sind noch festzulegen. Der [Entwicklungsplan](docs/plaene/compliance-entwicklungsplan.md) beschreibt die Umsetzung.
- **KI-Unterstützung:** Optional Funktionen wie Dokumentenzusammenfassungen oder Vorschläge für die Sachbearbeitung anbieten. Ergebnisse sollten als Vorschläge erkennbar und durch Mitarbeitende überprüfbar sein.

**Mögliche Modulverknüpfungen:** Ein Angebot wird für einen Kunden erstellt. Bei Annahme entsteht daraus ein Vertrag. Ein Schadenfall und zugehörige Dokumente werden diesem Vertrag und Kunden zugeordnet. Beiträge und Zahlungen beziehen sich auf den Vertrag. Die Übersichtsseite zeigt den Status dieser Vorgänge.

3. Dokumentation

Vorgeschlagene Dokumentationsstruktur im Repository:

```text
README.md
docs/
  README.md                 Einstieg und Inhaltsverzeichnis der Dokumentation
  getting-started.md        Voraussetzungen, Installation und lokaler Start
  architecture/
    overview.md             Systemübersicht, Komponenten und Datenfluss
    decisions/              Wichtige Architekturentscheidungen (ADRs)
  modules/
    README.md               Übersicht und Verknüpfungen der Fachmodule
    customers.md            Zuständigkeit, Daten und Schnittstellen je Modul
    products.md
    offers.md
    policies.md
    claims.md
    billing.md
    documents.md
    access.md
    analytics.md
    ai.md
  api.md                    API-Routen, Anfrage- und Antwortformate
  testing.md                Testarten und lokale Testausführung
  security-and-data.md      Datenschutz, Umgang mit sensiblen Daten und Sicherheit
  contributing.md           Branch-, Commit-, Review- und Merge-Ablauf
```

Die `README.md` im Projektstamm soll das Projekt knapp vorstellen und auf den lokalen Start sowie die ausführlichere Dokumentation verweisen. `docs/README.md` dient als Inhaltsverzeichnis. Modulbeschreibungen sollen jeweils Zweck, Verantwortlichkeiten, zentrale Daten, Schnittstellen, Abhängigkeiten und relevante Geschäftsregeln festhalten. Architekturentscheidungen werden bei Bedarf kurz und mit Datum dokumentiert. Dokumentation wird zusammen mit der jeweils betroffenen Funktion aktualisiert.

## Automatisierung (Vorgabe vom 27. Dezember 2026)

Alle Systeme sind so weit automatisiert, wie es gesetzlich erlaubt ist, und arbeiten ohne menschliches Eingreifen. Wo das Gesetz einen Menschen oder eine Kontrolle verlangt, ist die Beteiligung auf das nötige Maß begrenzt. Welcher Prozess was verlangt, sollen [Gutachten](docs/recht/automatisierungsgutachten.md) je Prozess klären.

## 4. Skalierbarkeit und technologische Zielarchitektur

Das Projekt soll schrittweise auf die Anforderungen einer realen Versicherung mit öffentlichem Webauftritt ausgerichtet werden. Dazu gehören gleichzeitige Vorgänge, wachsende Datenbestände und historisierte Fachprozesse.

Für neue Komponenten werden zeitgemäße Technologien anhand aktueller Dokumentation und konkreter Anforderungen bewertet. Lokale Lösungen dürfen zusätzliche Betriebskosten vermeiden. Ihre Schnittstellen und Datenmodelle sollen den Wechsel zum vorgesehenen Zielsystem erleichtern.

Bei einer Übergangslösung werden Zieltechnologie, Wechselabsicht, Auslöser, Migrationsweg und Abnahmekriterien dokumentiert. Die aktuelle Bewertung und priorisierte Entwicklungsschritte stehen in [docs/plaene/skalierbarkeit-bewertung.md](docs/plaene/skalierbarkeit-bewertung.md).
