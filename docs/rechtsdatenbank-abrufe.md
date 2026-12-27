# Abrufe der Rechtsdatenbank aus der Webapp

Stand 26. Dezember 2026. **Status: umgesetzt** mit Schritt 27, Einträge `AP-1`, `AP-2` und `AP-37` in der [Änderungsplanung](aenderungsplanung.md).

## Ausgangslage

- Der Server prüft stündlich, welche Abrufe am Kalendertag fehlen, und startet sie. Jede Quelle läuft so einmal am Tag. Von Hand geht `python3 -m backend.jobs.legal_daily`.
- Vorher zeigte die Webapp nur Stand, Ausfälle und Änderungen. Ein Abruf von Hand und der Lauf des Servers konnten sich überschneiden.

**Vollständigkeit am 26. Dezember 2026:** Acht von neun Abrufen sind für ihre Auswahl vollständig. Bei der **EIOPA** sind nur 19 Positionen gespeichert, 145 Dokumente sind offen, weil der Anbieter weitere Abrufe mit Status 429 ablehnt. Der letzte Lauf brachte drei neue. Ein Startknopf beschleunigt das kaum. Deshalb kommen wichtige Themen jetzt zuerst.

## Abnahmekriterien

1. Konten mit der Rolle `legal` wählen eine oder mehrere Quellen und starten den Abruf. Andere interne Konten sehen nur den Stand.
2. Die Antwort kommt sofort. Die Seite zeigt je Quelle „wartet“, „läuft“ oder das Ergebnis und lässt sich neu laden.
3. Je Anbieter läuft höchstens ein Abruf, egal ob Webapp, Server oder Befehlszeile. Andere Anbieter laufen weiter. Ein zweiter Start meldet „läuft bereits“.
4. Stürzt der Prozess ab, ist die Sperre sofort frei. Der Auftrag erscheint als abgebrochen und startet nicht von selbst neu.
5. Jeder Auftrag ist mit Person, Zeitpunkt und Quellen gespeichert und mit seinem Lauf verknüpft.
6. Wartezeiten der Quellen gelten unverändert, die Abfragerate folgt der Einstellung (siehe unten). Hat ein Anbieter heute schon weitere Abrufe abgelehnt, weist die Seite vor dem Start darauf hin.
7. Mit `KIV_LEGAL_UPDATES=0` bleibt der Start von Hand möglich, nur der automatische Lauf ist aus.

## Umsetzung

- `backend/jobs/locks.py`: Sperrdatei je Anbieter (`legal-provider-<Anbieter>.lock` neben `legal.db`). Sie gilt für Webapp, Server und alle Befehle. Das Betriebssystem gibt sie beim Absturz frei, eine Zeitgrenze ist nicht nötig. Der erste Abruf aus Nordrhein-Westfalen dauerte 20 Minuten, eine feste Grenze wäre deshalb riskant.
- `legal_run_orders`, `legal_run_order_feeds` und `legal_run_order_results` in `legal.db` (Migration 10), alle unveränderlich. `legal_runs` bleibt das Protokoll der Läufe.
- `legal_daily.start_order` prüft und reserviert die Anbieter im eigenen Prozess, speichert den Auftrag und startet einen Hintergrund-Thread. Läuft einer der gewählten Anbieter dort schon, startet keiner.
- Hält ein anderer Prozess die Sperre, endet der Abruf mit „Nicht gestartet, beim Anbieter lief schon ein Abruf“.
- „Wartet“, „läuft“ und „abgebrochen“ sind abgeleitet: ohne Ergebnis und ohne laufende Arbeit in diesem Prozess gilt ein Abruf als abgebrochen.
- `POST /api/internal/legal/updates` mit `feeds`. Der Stand kommt weiter aus `GET /api/internal/legal/updates`.
- EIOPA (`legal_positions._EIOPA_FIRST`): zuerst Dokumente zu Rückstellungen, Vertragsgrenzen, Beschwerden, Vertrieb, Governance, IT und KI, dann noch nie abgerufene, dann der Rest. Alle bisherigen Fehlschläge waren Ablehnungen wegen zu vieler Abrufe (Status 429), einzelne Dokumente sind nicht dauerhaft defekt.
- Tests in `tests/test_rechtsaktualisierung.py` und `tests/legal-updates.test.mjs` ohne Netzzugriff.

## Abfragerate einstellen

Umgesetzt am 27. Dezember 2026. Die Rolle `legal` stellt unter „Aktualisierung“ je Quelle die Höchstzahl der Abrufe je Minute ein.

| Quelle | Standard | Höchstens |
| --- | ---: | ---: |
| Bundesgesetze, EU-Rechtsakte | 240 | 240 |
| Bundesgerichte, Gerichtshof der EU | 400 | 400 |
| Gerichte in Nordrhein-Westfalen | 120 | 120 |
| BaFin | 240 | 240 |
| EIOPA | 1 | 6 |
| Datenschutzkonferenz, EDSA | 60 | 60 |

- Die Obergrenze entspricht dem bisher fest eingestellten Wert. Eine höhere Rate braucht eine Änderung im Programm (`legal/updates.py`, `FEEDS`), damit die Grenzen der Anbieter nicht über die Oberfläche überschritten werden.
- Gespeichert wird in `legal_fetch_rates` (Migration 12) nur ein geänderter Wert, mit Person und Zeitpunkt, unveränderlich. Der neueste gilt.
- Der nächste Lauf liest den Wert, auch ein Befehl von Hand. Ein laufender Abruf behält seinen Wert.
- `POST /api/internal/legal/fetch-rates` mit `rates`, etwa `{"eiopa": 2}`. Die aktuellen Werte liefert `GET /api/internal/legal/updates`.
- Gleichzeitige Abrufe, Wartezeit nach einer Ablehnung und Versuche bleiben fest.

## Grenzen

- Mehrere Serverprozesse sehen gegenseitig nur die Sperre, nicht den Stand „läuft“. Ein Auftrag erschiene im anderen Prozess als abgebrochen, bis sein Ergebnis gespeichert ist. Heute läuft genau ein Prozess. Mit dem Wechsel auf mehrere gehört der Stand in die Datenbank.
- Der Knopf aktualisiert angebundene Quellen. Neue Gerichte, Gesetze oder Suchbegriffe brauchen weiter einen Eintrag im Register und eine Quellenprüfung.
