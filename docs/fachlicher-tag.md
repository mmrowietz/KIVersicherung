# Fachlicher Tag

## Regel

Ein fachlicher Tag ist der Kalendertag in Deutschland (`Europe/Berlin`). Er hängt weder von der Zeitzone des Servers noch von der des Browsers ab. Zeitstempel der technischen Gültigkeit bleiben UTC.

Von Mitternacht bis 1 Uhr (Winterzeit) oder 2 Uhr (Sommerzeit) nennt UTC noch den Vortag. Deshalb wird ein Tag nie aus dem Text eines Zeitstempels abgeschnitten.

## Abnahmekriterien

1. Fristen, Buchungsdaten, Schadentage, Angebote, Tageslauf und das Jahr in Rechnungs- und Schadennummern folgen auch um 0:30 Uhr dem deutschen Tag, im Winter und im Sommer.
2. Das Ergebnis ist mit `TZ=UTC` und `TZ=Europe/Berlin` gleich.
3. `recorded_at` und `technical_valid_from` bleiben UTC.
4. Vorhandene Datensätze werden nicht geändert.

## Umsetzung

| Zweck | Backend: `backend/database/clock.py` | Webapp: `webapp/shared/dates.mjs` |
| --- | --- | --- |
| Zeitstempel in UTC | `utc_now()` | – |
| Heutiger Tag | `today()` | `today()`, `today(14)` für in 14 Tagen |
| Tag eines Zeitstempels | `business_day(stamp)` | `dayOf(stamp)` |
| Vergleich eines Tages mit Zeitstempeln | `day_start(day)`, Beginn des Tages als UTC-Zeitstempel | – |

- `business_day` lehnt Zeitstempel ohne Zeitzone ab.
- `day_start` gilt für Löschfristen und für die Frage, wer bei der Erfassung eines Eintrags Versicherungsnehmer war.
- Fachlogik nutzt die Uhr aus `clock.py`. `date.today()`, `[:10]` auf Zeitstempeln und `date('now')` in SQL sind im Backend nicht zulässig, in der Webapp entsprechend `slice(0, 10)` und das lokale Datum. `tests/test_fachlicher_tag.py` prüft das.
- Datenbanktrigger kennen keine Zeitzone. Wo der fachliche Beginn der Tag der Erfassung ist, setzt das Backend `business_valid_from` deshalb selbst.

Die Zeitzonendaten stammen vom Betriebssystem. Unter Windows liefert sie das Paket `tzdata` aus `requirements.txt`.

## Grenzen

- Datensätze aus der Zeit vor dieser Änderung behalten ihren Tag. Wurden sie kurz nach Mitternacht erfasst, kann `effective_at` den Vortag nennen. Migrationen für Altbestände verwenden weiter den Tag aus dem Text des Zeitstempels.
- Der Datenbanktrigger `offer_expires` vergleicht weiter mit dem UTC-Tag. Er ist nur die zweite Sicherung und lehnt nie zu früh ab. Die genaue Prüfung führt das Backend aus.
- Alle Produkte gelten in Deutschland. Für andere Länder gehört die Zeitzone zum Produkt oder Vertrag.

## Tests

`tests/test_fachlicher_tag.py` und `tests/dates.test.mjs` stellen die Uhr auf 0:30 Uhr im Winter und im Sommer. Der gemeinsame Testaufbau in `tests/holder_case.py` beginnt jeden gestellten Tag um 0 Uhr deutscher Zeit. Tests holen den heutigen Tag aus `tests/business_time.py`.

Die ganze Testreihe lässt sich mit dem Programm `faketime` zu einer anderen Uhrzeit ausführen:

```bash
TZ=Europe/Berlin faketime '2027-01-15 00:30:00' python3 -m unittest discover -s tests
```
