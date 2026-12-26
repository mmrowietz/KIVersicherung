# Abrufe der Rechtsdatenbank aus der Webapp

Stand 26. Dezember 2026. **Status: Entwurf, noch nicht freigegeben.** Eintrag `AP-1` in der [Änderungsplanung](aenderungsplanung.md), Umsetzung in Schritt 27.

## Ausgangslage

- Der Server prüft stündlich, welche Abrufe am Kalendertag fehlen, und startet sie. Jede Quelle läuft so einmal am Tag. Von Hand geht `python3 -m backend.jobs.legal_daily`.
- Die Webapp zeigt Stand, Ausfälle und Änderungen, kann aber keinen Abruf starten.
- Ein Abruf von Hand und der Lauf des Servers können sich heute überschneiden. `legal_daily.py` hat keine Sperre. Der KI-Agent hat eine (`legal_agent.alone`, Sperrdatei je Prozess).

**Vollständigkeit am 26. Dezember 2026:** Acht von neun Abrufen sind für ihre Auswahl vollständig. Bei der **EIOPA** sind nur 19 Positionen gespeichert, 145 Dokumente sind offen, weil der Anbieter weitere Abrufe mit Status 429 ablehnt. Der letzte Lauf brachte drei neue. Ein Startknopf beschleunigt das kaum, siehe `AP-37`.

## Abnahmekriterien

1. Konten mit der Rolle `legal` wählen eine oder mehrere Quellen und starten den Abruf. Andere interne Konten sehen nur den Stand.
2. Die Antwort kommt sofort. Die Seite zeigt je Quelle „wartet“, „läuft“ oder das Ergebnis und lässt sich neu laden.
3. Je Anbieter läuft höchstens ein Abruf, egal ob Webapp, Server oder Befehlszeile. Andere Anbieter laufen weiter. Ein zweiter Start meldet „läuft bereits“.
4. Stürzt der Prozess ab, ist die Sperre sofort frei. Der Auftrag erscheint als abgebrochen und startet nicht von selbst neu.
5. Jeder Auftrag ist mit Person, Zeitpunkt und Quellen gespeichert und mit seinem Lauf verknüpft.
6. Abrufgrenzen und Wartezeiten der Quellen gelten unverändert. Hat ein Anbieter heute schon weitere Abrufe abgelehnt, weist die Seite vor dem Start darauf hin.
7. Mit `KIV_LEGAL_UPDATES=0` bleibt der Start von Hand möglich, nur der automatische Lauf ist aus.

## Umsetzung

- Sperrdatei je Anbieter nach dem Muster von `legal_agent.alone`. Das Betriebssystem gibt sie beim Absturz frei, eine Zeitgrenze ist nicht nötig. Der erste Abruf aus Nordrhein-Westfalen dauerte 20 Minuten, eine feste Grenze wäre deshalb riskant.
- Neue Tabelle `legal_run_orders` in `legal.db`. `legal_runs` bleibt das unveränderliche Protokoll der Läufe.
- `POST /api/internal/legal/updates` mit `feeds`. Der Stand kommt weiter aus `GET /api/internal/legal/updates`.
- Tests in `tests/test_rechtsaktualisierung.py` und `tests/legal-updates.test.mjs` ohne Netzzugriff.

## Grenzen

Der Knopf aktualisiert angebundene Quellen. Neue Gerichte, Gesetze oder Suchbegriffe brauchen weiter einen Eintrag im Register und eine Quellenprüfung.
