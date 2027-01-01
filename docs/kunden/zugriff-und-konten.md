# Zugriff und Konten

## Regeln

- Jede API-Route hat die Form `/api/{bereich}/...`. Freigegeben ist nur, was in `backend/api/channels/__init__.py` steht. Alles andere antwortet mit 404.
- `public` ist ohne Anmeldung erreichbar. `customer`, `internal`, `technical` und `admin` verlangen eine Sitzung mit der gleichnamigen Rolle (401 ohne Sitzung, 403 ohne Rolle).
- Kundenkonten sehen und ändern nur eigene Verträge und den eigenen Kundendatensatz.
- Die öffentliche Antragsantwort enthält Referenz und Beitrag, aber keine Kundendaten und kein Prüfergebnis.
- Anfragen mit fremdem Hostnamen, fremder Herkunft oder anderem Inhaltstyp als JSON werden abgewiesen.

## Rollen

| Rolle | Zugriff |
| --- | --- |
| `admin` | Kontenverwaltung unter `/verwaltung`; keine Vertrags- oder Technikdaten außer Kundennamen zur Zuordnung |
| `internal` | Interne Steuerung |
| `legal` | Kein eigener Bereich. Erlaubt in der internen Steuerung die Freigabe von [Einordnungen der Aufsicht](../recht/rechtsdatenbank.md#eigene-einordnung), [Interpretationen](../recht/rechtsdatenbank.md#interpretationen), [Prüfbefunden](../recht/rechtsdatenbank.md#prüfaufträge) und [Gutachten](../recht/automatisierungsgutachten.md), setzt `internal` voraus |
| `management` | Kein eigener Bereich. Erlaubt der Geschäftsleitung in der internen Steuerung, [Beitragsanpassungen](../vertrag/beitragsanpassung.md) zu zweit zu beschließen und Zuständige für [automatische Abläufe](../betrieb/aufsicht-automatik.md) zu benennen und die Vertretung im [Arbeitskorb](../betrieb/arbeitskorb.md) festzulegen, setzt `internal` voraus |
| `technical` | Technischer Arbeitsplatz, darin die [Schalter für KI-Modelle](../ki/modellzugang.md#schalter) und die [Zuordnung je Anwendung](../ki/modellzugang.md#modelle-zuordnen). Sie misst Modelle. [Modelle](../ki/modellzugang.md#messen-und-freigeben) und [externe Wege](../ki/modellzugang.md#wege-freigeben) gibt die Rolle `legal` frei. Das Monatsbudget ändert nur, wer auch `management` hat. Startet Läufe [Modelle prüfen Modelle](../ki/ki-agent.md#modelle-prüfen-modelle), die Fälle beurteilt nur `legal` |
| `customer` | Kundenportal, nur eigene Daten |

Ein Konto kann mehrere Rollen haben. Ein Admin kann sich selbst weitere Rollen geben; das steht im Protokoll.

## Erstes Konto

Es gibt keine Standardkonten. Den ersten Admin legt man auf dem Server an, das Passwort wird abgefragt (mindestens 12 Zeichen):

```bash
python3 -m backend.auth create mein-name --role admin --role internal --role technical
```

Konten für Mitarbeitende legt ein Admin in der App unter `/verwaltung` an. Kunden richten ihres mit einem Code selbst ein, siehe [Portalzugang](portalzugang.md).

## Zweiter Faktor

Jedes Konto mit einer anderen Rolle als `customer` braucht eine Authenticator-App (E66, Art. 9 Abs. 4 DORA). Jede App nach RFC 6238 passt. Es entstehen keine Kosten.

- **Einrichten:** Nach dem nächsten richtigen Passwort zeigt die App einen QR-Code und den Schlüssel als Text. Erst ein richtiger Code aktiviert den Faktor. Dafür bleiben 15 Minuten. Bis dahin ist kein Bereich offen. Danach zeigt die Seite wieder die Anmeldung mit einem Hinweis.
- **Anmelden:** Passwort, dann Code. Jeder Code gilt einmal und höchstens einen Zeitschritt von 30 Sekunden früher oder später.
- **Fehlversuche:** Falsche Codes und falsche Passwörter zählen zusammen. Fünf sperren den Namen 15 Minuten.
- **Andere App:** Unter „Passwort ändern“, mit einem Code aus der bisherigen. Alle anderen Sitzungen enden.
- **Gerät verloren:** Ein anderer Admin setzt den Faktor zurück. Bei Konten mit den Rollen `admin`, `legal`, `management` oder `technical` muss ein zweiter Admin freigeben, sonst könnte eine Person ein fremdes Konto der Geschäftsleitung übernehmen. Gibt es keinen zweiten, genügt einer. Auf dem Server geht es immer:

```bash
python3 -m backend.auth second-factor NAME
```

Der Schlüssel muss lesbar gespeichert sein, weil die App daraus denselben Code berechnet. `auth.db` kann deshalb nur der Besitzer der Datei lesen. Sicherungen enthalten ihn ebenfalls. Der QR-Code entsteht im Browser, kein fremder Dienst sieht den Schlüssel.

## Regeln der Kontenverwaltung

- Der letzte aktive Admin kann weder gesperrt werden noch die Rolle verlieren.
- Von einem Admin vergebene Passwörter müssen bei der ersten Anmeldung geändert werden. Bis dahin sind die geschützten Bereiche gesperrt.
- Jeder Angemeldete kann sein Passwort ändern. Andere Sitzungen des Kontos enden dabei.
- Reine Kundenkonten lassen sich mit einem Code per Post neu öffnen. Gesperrte Konten und Konten mit weiteren Rollen setzt nur ein Admin zurück.
- Eine [Todesfallmeldung](todesfall.md) sperrt den Kundenbereich aller Konten dieses Kunden bis zu ihrer Rücknahme. Weitere Rollen bleiben nutzbar. Die Kontenverwaltung zeigt „Portalzugang gesperrt“ ohne Grund.
- Dasselbe gilt bei [eingeschränkter Verarbeitung](../recht/auskunft-loeschung.md). Nach der Löschung eines Kunden wird sein reines Kundenkonto entfernt und sein Benutzername in Protokollen ersetzt.
- Löschläufe erstellt und gibt nur die Rolle `admin` frei (`/verwaltung#/erasure`).
- Sperren und Zurücksetzen beenden alle Sitzungen. Zurücksetzen hebt auch eine Anmeldesperre auf.
- Jede Änderung wird mit Zeitpunkt, Rollen und handelnder Person in `account_events` festgehalten, ohne Passwörter. Die Oberfläche zeigt die letzten 200 Einträge.

## API

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET / POST | `/api/admin/accounts` | Konten bzw. `username`, `password`, `roles`, `customer_id` |
| POST | `/api/admin/accounts/roles` | `username`, `roles`, `customer_id` |
| POST | `/api/admin/accounts/disable` | `username` |
| POST | `/api/admin/accounts/enable` | `username` |
| POST | `/api/admin/accounts/password` | `username`, `password` |
| POST | `/api/admin/accounts/second-factor` | `username`, Antwort `requested` oder `reset` |
| GET | `/api/admin/accounts/history` | Änderungsprotokoll |
| GET | `/api/admin/customers` | Kunden-ID und Name |
| POST | `/api/auth/password` | `current`, `new` für das eigene Konto |
| POST | `/api/auth/second-factor-setup` | Schlüssel für die App, beim Wechsel mit `code` |
| POST | `/api/auth/second-factor` | `code`, aktiviert den Faktor oder bestätigt die Sitzung |

## Notzugang über die Kommandozeile

```bash
python3 -m backend.auth list
```

`roles NAME --role …` setzt die Rollen vollständig neu (bestehendem Konto `admin` geben: alle gewünschten Rollen nennen). `password NAME` setzt das Passwort neu, `enable NAME` und `disable NAME` geben frei oder sperren, `customers` zeigt Kunden-IDs.

## Technik

- Dateien der Oberfläche liefert der Server mit `Cache-Control: no-cache`, damit der Browser nach einem Update keine alte Fassung verwendet.
- Konten, Sitzungen und Anmeldeversuche liegen in `data/auth.db`, getrennt vom Vertragsbestand. Gespeichert werden nur Hashwerte (scrypt für Passwörter), außer beim Schlüssel des [zweiten Faktors](#zweiter-faktor).
- Sitzungen gelten 8 Stunden (Cookie `HttpOnly`, `SameSite=Strict`). Fünf Fehlversuche sperren den Namen 15 Minuten.
- Kunden bestätigen Änderungen an Kontaktweg, Bankverbindung und Geburtsdatum sowie Datenschutzersuchen mit einem [zweiten Faktor](kundenportal-daten.md). Mitarbeitende brauchen ihn bei [jeder Anmeldung](#zweiter-faktor).
- `KIV_DATA_DIR` verlegt die Datenbanken, `KIV_BACKUP_DIR` die täglichen [Sicherungen](../betrieb/it-betrieb.md#sicherungen), `KIV_ALLOWED_HOSTS` ergänzt Hostnamen, `KIV_SECURE_COOKIE=1` setzt das Cookie nur über HTTPS. `KIV_LEGAL_UPDATES=0` schaltet den täglichen [Abruf der Rechtsquellen](../recht/rechtsdatenbank.md#tägliche-aktualisierung) aus dem Internet ab, `KIV_MARKET_UPDATES=0` den regelmäßigen [Abruf freigegebener Marktquellen](../vertrag/marktprodukte.md). `KIV_MODEL_URL`, `KIV_MODEL_NAME`, `KIV_MODEL_VERSION`, `KIV_MODEL_KEY` und `KIV_MODEL_LOCATION` binden das Sprachmodell des [KI-Agenten](../ki/ki-agent.md#einrichten) an. `KIV_FILE_SCANNER` nennt den Virenscanner für [Dateianhänge](../betrieb/dateianhaenge.md).

## Grenzen der Übergangslösung

Der Server spricht HTTP und ist nur an `127.0.0.1` gebunden. Vor öffentlichem Betrieb sind TLS, ein Anmeldedienst (Zielbild: OpenID Connect) mit Passkeys für alle Rollen, eine Begrenzung der Anfragerate je Herkunft, Zugriffsprotokolle und feinere Rollen nötig. Wechselauslöser ist der erste Zugriff von außerhalb des Entwicklungsrechners. Die Abnahmetests in `tests/test_zugriffsschutz.py` müssen dann weiter gelten.

## Datenbankschema

Der Vertragsbestand wird versioniert migriert (`backend/database/migrations/`, Stand in `PRAGMA user_version`). Vor jeder Migration eines vorhandenen Bestands entsteht eine Sicherung unter `data/backups/`. Die tägliche Sicherung aller Daten beschreibt der [IT-Betrieb](../betrieb/it-betrieb.md).
