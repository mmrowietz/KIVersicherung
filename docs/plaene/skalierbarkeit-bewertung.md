# Skalierbarkeit und technologische Zielarchitektur

Stand 21. Dezember 2026. Die Bewertung bezieht sich auf den lokalen Repository-Stand `eee49b6`. Sie beschreibt den Entwicklungsstand. Last- und Betriebsziele wurden noch nicht vorgegeben oder gemessen.

## Bewertungsmaßstab

- **Tragfähig als Grundlage** bedeutet, dass ein fachliches oder architektonisches Konzept bereits sinnvoll abgrenzbar ist.
- **Teilweise umgesetzt** bedeutet, dass lokale Funktionen bestehen und für den realen Betrieb wesentliche Schritte fehlen.
- **Offen** bedeutet, dass eine belastbare Umsetzung oder Prüfung im Repository fehlt.

Die Einstufung ist qualitativ. Sie ist kein Nachweis einer bestimmten Nutzerzahl oder Betriebsverfügbarkeit.

## Bestandsaufnahme

| Bereich | Bewertung | Beobachtung und Konsequenz |
| --- | --- | --- |
| Fachmodule und Prozesse | Tragfähig als Grundlage | Module, Prozessdefinitionen und Abhängigkeiten sind getrennt. Der Prozessrunner arbeitet im Speicher. Die konkreten Antragsabläufe verwenden bereits eigene Services. Für weitere Prozesse fehlen durchgängige persistente Ausführungszustände. |
| Daten und Historie | Teilweise umgesetzt | Flache Kernfelder und bitemporale Intervalle sind vorhanden. SQLite, direkte SQL-Abfragen und Startmigrationen prägen den Zugriff. Eine getestete PostgreSQL-Anbindung und versionierte Schema-Migrationen fehlen. |
| Gleichzeitige Anträge | Teilweise umgesetzt | Die lokale Schreibtransaktion prüft Vertragsgrenzen erneut. Die bisherige Serialisierung hängt von SQLite ab. Für mehrere Instanzen müssen die fachlichen Invarianten in PostgreSQL mit eigenen Parallelitätstests abgesichert werden. |
| Identität und Historienabfragen | Teilweise umgesetzt | Kandidatensuche und Intervallprojektionen lesen beziehungsweise berechnen lokale Bestände. Die Kandidatensuche durchläuft Versionen, und Vertragsabfragen laden teilweise ganze Projektionen. Abfragepläne, Indizes und Lastverhalten sind nicht vermessen. |
| Webauftritt und API | Teilweise umgesetzt | Die Webapp und JSON-Routen funktionieren lokal. Der Standardbibliotheks-HTTP-Server ist als lokale Entwicklungsumgebung ausgelegt. Ein Betriebsmodell für mehrere Webinstanzen, veröffentlichte API-Verträge und Lastmessungen fehlen. |
| Folgeprozesse | Teilweise umgesetzt | Outbox, Ereignisse und Regelentscheidungen sind persistiert. Der lokale Worker protokolliert Entscheidungen. Zustellung, Wiederholungsstrategie für externe Wirkungen und zeitgesteuerte Ausführung sind noch nicht vollständig umgesetzt. |
| Fachliche Breite | Teilweise umgesetzt | Privathaftpflicht und Neuanträge sind als Demo ausgearbeitet. Schäden lassen sich melden und zuordnen, Prüfung, Entscheidung und Zahlung fehlen. PDF und Versand fehlen ebenfalls. Ein vollständiger Versicherungsbetrieb ist damit noch nicht abgebildet. |
| Betrieb und Qualität | Offen | Unit- und Routentests existieren. Reproduzierbare Bereitstellung, automatisierte Lasttests, Betriebskennzahlen und verbindliche Kapazitätsziele sind im Repository noch nicht eingerichtet. |

## Zielbild und Wechselabsicht

Die Zieltechnologien sind Vorschläge für die nächste Architekturentscheidung. Die Auswahl wird bei konkreten Mengen, Betriebsvorgaben und Kosten überprüft. Open-Source-Software kann Lizenzkosten vermeiden. Betrieb und Betreuung verursachen dennoch Aufwand.

| Heute | Vorgesehenes Ziel | Wechselabsicht und Auslöser |
| --- | --- | --- |
| SQLite und direktes SQL | PostgreSQL, bei Bedarf verwaltet, mit SQLAlchemy und Alembic | Repository-Schnittstellen und Transaktionsgrenzen zuerst festlegen. Bestehende Daten und Zeitintervalle übernehmen und Ergebnisse vergleichen. Vor parallelem Mehrinstanzbetrieb umstellen. |
| Lokaler HTTP-Server | ASGI-Anwendung, etwa FastAPI, mit geeigneten Serverprozessen | Fachservices von HTTP entkoppeln. API-Verträge und Routentests erhalten. Vor öffentlichem Betrieb ein belastbares Bereitstellungsmodell erproben. |
| Statische Webapp | Weiterhin statisch ausgelieferte Webapp mit versionierten API-Verträgen | Die bestehende Oberfläche kann unabhängig vom Backend ausgeliefert werden. Ausbau nach tatsächlichem Bedarf. |
| SQLite-Outbox und lokaler Worker | Transaktionale Outbox in PostgreSQL und bei Bedarf ein dauerhafter Nachrichtenbroker | Ereignisvertrag und idempotente Verarbeitung beibehalten. Broker einführen, wenn Zustellvolumen oder unabhängige Verbraucher dies erfordern. |
| Lokaler Start | Containerisierte Bereitstellung auf einer geeigneten Plattform | Zunächst eine einfache Plattform prüfen. Kubernetes erst bei begründetem Bedarf an Orchestrierung und entsprechendem Betriebsaufwand einsetzen. |
| Keine einheitliche Laufzeitmessung | OpenTelemetry für Metriken, Traces und Logs mit gewähltem Backend | Zuerst Antragslaufzeit, Fehlerrate und Outbox-Rückstand definieren. Erfassung vor produktivem Betrieb erproben. |

PostgreSQL bietet Transaktionsisolationsstufen und optionale Partitionierung. Eine Partitionierung wird erst bei belegtem Bedarf geplant. SQLAlchemy unterstützt PostgreSQL, Alembic verwaltet Schemaänderungen. Die Werkzeugwahl ersetzt keine Tests der fachlichen Zeitlogik. [PostgreSQL Transaktionen](https://www.postgresql.org/docs/current/transaction-iso.html), [PostgreSQL Partitionierung](https://www.postgresql.org/docs/current/ddl-partitioning.html), [SQLAlchemy PostgreSQL](https://docs.sqlalchemy.org/en/21/dialects/postgresql.html), [Alembic](https://alembic.sqlalchemy.org/en/latest/).

FastAPI dokumentiert den Betrieb mit mehreren Serverprozessen. Kubernetes kann Container orchestrieren und skalieren. OpenTelemetry liefert herstellerunabhängige Instrumentierung und benötigt ein separates Backend für Speicherung und Darstellung. [FastAPI Serverprozesse](https://fastapi.tiangolo.com/deployment/server-workers/), [Kubernetes Überblick](https://kubernetes.io/docs/concepts/overview/), [OpenTelemetry](https://opentelemetry.io/docs/what-is-opentelemetry/).

## Vorgehen bei einer Übergangslösung

Für jede relevante Entscheidung wird im betroffenen Dokument festgehalten

- welche lokale Lösung eingesetzt wird und welche Grenzen bekannt sind
- welches Zielsystem vorgesehen ist und warum
- welche fachlichen Schnittstellen und Datenformate stabil bleiben
- welche Migration einschließlich Historien, Zeitgrenzen und Rückvergleich nötig ist
- welches Ereignis oder Messergebnis den Wechsel auslöst
- welche Tests den erfolgreichen Wechsel belegen und wer die Entscheidung trifft

## Priorisierte Schritte

1. **Datenzugriff trennen.** Repository- und Transaktionsgrenzen für Kunden, Anträge und Policen definieren. Die bestehenden SQLite-Tests als Verhaltensreferenz erhalten.
2. **PostgreSQL erproben.** Schemaänderungen versionieren und beide Datenzugriffe testen. Paralleltests für Vertragsgrenzen, Kundenidentität, bitemporale Abfragen und Outbox ergänzen. Datenübernahme anhand von Zeilenzahlen und fachlichen Zeitabfragen vergleichen.
3. **API und Betrieb ausarbeiten.** API-Verträge, unabhängige Webauslieferung, reproduzierbare Bereitstellung und Laufzeitmessung ergänzen. Den Antragsprozess mit parallelen Vorgängen und realistischen Datenmengen messen.
4. **Fachliche Lücken schließen.** Beitragsplan, Dokumente, Schadenprozesse und Folgeaktionen schrittweise anbinden. Vor realer Nutzung sind fachliche und rechtliche Freigaben sowie Regeln für den Umgang mit Kundendaten erforderlich.

## Noch festzulegende Ziele

Erwartete gleichzeitige Nutzer, Anträge pro Zeit, Datenvolumen und Historienwachstum fehlen. Ebenso fehlen Zielwerte für Antwortzeiten, Verfügbarkeit, Betriebsbudget und Betriebsmodell. Diese Werte werden vor einer belastbaren Kapazitätsentscheidung gemeinsam festgelegt.

## Abgrenzung

Die Bewertung betrachtet Architektur und Skalierbarkeit. Sie stellt keine Freigabe für einen öffentlichen oder produktiven Versicherungsbetrieb dar.
