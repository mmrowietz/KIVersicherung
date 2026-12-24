# Zugriff und Konten

## Regeln

- Jede API-Route hat die Form `/api/{bereich}/...`. Freigegeben ist nur, was in `backend/api/channels/__init__.py` steht. Alles andere antwortet mit 404.
- `public` ist ohne Anmeldung erreichbar. `customer`, `internal` und `technical` verlangen eine Sitzung mit der gleichnamigen Rolle (401 ohne Sitzung, 403 ohne Rolle).
- Kundenkonten sehen und ändern nur eigene Verträge und den eigenen Kundendatensatz.
- Die öffentliche Antragsantwort enthält Referenz und Beitrag, aber keine Kundendaten und kein Prüfergebnis.
- Anfragen mit fremdem Hostnamen, fremder Herkunft oder anderem Inhaltstyp als JSON werden abgewiesen.

## Konten anlegen

Es gibt keine Standardkonten. Das Passwort wird abgefragt und benötigt mindestens 12 Zeichen.

```bash
python3 -m backend.auth create mein-name --role internal --role technical
```

Für ein Kundenkonto zuerst die Kunden-ID ermitteln:

```bash
python3 -m backend.auth customers
```

```bash
python3 -m backend.auth create kunde-name --role customer --customer-id KUNDEN-ID
```

`python3 -m backend.auth list` zeigt Konten, `disable NAME` sperrt ein Konto und beendet seine Sitzungen.

## Technik

- Konten, Sitzungen und Anmeldeversuche liegen in `data/auth.db`, getrennt vom Vertragsbestand. Gespeichert werden nur Hashwerte (scrypt für Passwörter).
- Sitzungen gelten 8 Stunden (Cookie `HttpOnly`, `SameSite=Strict`). Fünf Fehlversuche sperren den Namen 15 Minuten.
- `KIV_DATA_DIR` verlegt die Datenbanken, `KIV_ALLOWED_HOSTS` ergänzt Hostnamen, `KIV_SECURE_COOKIE=1` setzt das Cookie nur über HTTPS.

## Grenzen der Übergangslösung

Der Server spricht HTTP und ist nur an `127.0.0.1` gebunden. Vor öffentlichem Betrieb sind TLS, ein Anmeldedienst (Zielbild: OpenID Connect) mit zweitem Faktor, eine Begrenzung der Anfragerate je Herkunft, Zugriffsprotokolle und feinere Rollen nötig. Wechselauslöser ist der erste Zugriff von außerhalb des Entwicklungsrechners. Die Abnahmetests in `tests/test_zugriffsschutz.py` müssen dann weiter gelten.

## Datenbankschema

Der Vertragsbestand wird versioniert migriert (`backend/database/migrations/`, Stand in `PRAGMA user_version`). Vor jeder Migration eines vorhandenen Bestands entsteht eine Sicherung unter `data/backups/`.
