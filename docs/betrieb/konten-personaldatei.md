# Konten aus der Personaldatei

Schritt 54, Gutachten B26. Beispiele mit erfundenen Personen. Eine Verbindung zu einer echten Personalverwaltung gibt es nicht.

## Datei

JSON-Liste, je Person `staff_number`, `username`, `starts_on` und optional `left_on` (erster Tag ohne Zugang). Höchstens 1000 Einträge. Die ganze Datei wird geprüft, bevor etwas gespeichert wird. Stände werden nur angefügt, der neueste je Personalnummer gilt.

```json
[{"staff_number": "P-1", "username": "nora.neu", "starts_on": "2027-01-01", "left_on": null}]
```

Einlesen unter **Kontenverwaltung** oder mit `python3 -m backend.auth personnel datei.json`.

## Regel `personal-konten-v1`

- Ab dem ersten Tag entsteht ein Konto nur mit der Rolle `internal`, mit einem zufälligen Passwort, das niemand kennt. Ein Admin übergibt den Zugang durch Zurücksetzen.
- Am Austrittstag wird das Konto gesperrt und die Sitzungen enden. Bei Wiedereintritt gibt ein Admin es frei.
- Besondere Rechte (`admin`, `technical`, `legal`, `management`) vergibt nur ein Admin.
- Konten von Kunden und der letzte aktive Admin werden nie geändert. Solche Fälle stehen auf der Seite und im Lauf als Fehler.
- Ein angehaltener Ablauf `staff-accounts` ändert nichts.

## Offen

- Besondere Rechte sind noch nicht befristet (Gutachten B26, Vorschlag 3).
- Klärfälle stehen auf der Seite **Kontenverwaltung**, nicht im Arbeitskorb.
- Mitbestimmung und DORA-Einzelregeln sind nicht geprüft.

## Übergangslösung

Heute SQLite-Tabelle `personnel_records` in `auth.db` und Einlesen von Hand. Ziel: Anmeldedienst mit Anbindung der Personalverwaltung, Auslöser: öffentlicher Betrieb. Schnittstelle `personnel_store.import_file`. Abnahme: `tests/test_interne_ablaeufe.py`.
