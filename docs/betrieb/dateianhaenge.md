# Dateianhänge

Schritt 21, dritter Teil (Anforderung A9). Dateien zu Schäden und zu Anliegen im [Postfach](postfach.md). Dateien zu [Einsprüchen](../schaden/einsprueche.md) gehen vorerst über das Postfach ein, später direkt am Fall über dieselben Bausteine.

## Abnahmekriterien

1. Angenommen werden nur PDF, JPEG und PNG bis 5 MB. Der Typ folgt aus dem Inhalt, nicht aus Name oder Angabe des Absenders.
2. Vor einer bestandenen Prüfung lässt sich keine Datei öffnen, auch nicht intern.
3. Der Abruf liefert genau den angenommenen Inhalt, sonst eine Fehlermeldung.
4. Kunden erreichen nur Dateien, die sie sehen dürfen. Dateien des Versicherers zu einem Schaden bleiben intern, im Postfach sieht der Kunde sie.
5. Eintrag und Inhalt entstehen gemeinsam oder gar nicht.
6. Dateien gehören zu Auskunft und Löschung.

## Regeln `attachment-check-demo-v1`

| Prüfung | Ergebnis |
| --- | --- |
| Leer, zu groß, anderer Typ, gleiche Datei derselben Seite, mehr als 20 je Seite und Ziel | Ablehnung, nichts wird gespeichert |
| Dateiende fehlt | Nicht angenommen |
| PDF mit Skript, Programmstart, eingebetteter Datei, Formularlogik | Nicht angenommen, auch in komprimierten Objekten |
| PDF verschlüsselt oder Objekte nicht prüfbar | Nicht angenommen |
| Virenscanner meldet einen Fund | Nicht angenommen |
| Virenscanner eingerichtet, aber gestört | Bleibt gesperrt, der [Tageslauf](tageslauf.md) wiederholt die Prüfung |
| Sonst | Geprüft |

Der Inhalt einer nicht angenommenen Datei wird sofort entfernt. Name, Prüfsumme und Grund bleiben.

**Virenscanner:** `KIV_FILE_SCANNER` nennt ein Programm, das die Datei über die Standardeingabe liest und wie ClamAV mit 0 (sauber) oder 1 (Fund) endet. Ohne diese Einstellung entfällt nur diese Prüfung. `clamscan` lädt seine Signaturen je Datei neu und brauchte im Versuch am 25. Dezember 2026 rund 9 Sekunden. `clamdscan` mit laufendem Dienst vermeidet das.

## Ablage und Übertragung

- Inhalte liegen unter `data/anhaenge/<Kennung>`, nur für den Serverbenutzer lesbar. Tabelle `attachments` enthält Name, Typ, Größe und SHA-256, `attachment_checks` das Ergebnis mit Regelversion.
- Das Hochladen sendet den rohen Inhalt als `application/octet-stream` und den Namen kodiert in `X-File-Name`. Ein fremdes Formular kann diesen Inhaltstyp nicht senden, der Schutz der übrigen Routen bleibt damit erhalten. Nur diese beiden Routen nehmen mehr als 16 KB an.
- Der Abruf erfolgt immer als Download mit festem Typ und erzeugtem Namen.

| Methode | Pfad |
| --- | --- |
| POST | `/api/{customer,internal}/claims/{id}/attachments` |
| POST | `/api/{customer,internal}/conversations/{id}/attachments` |
| GET | `/api/{customer,internal}/attachments/{id}` |

Eine Datei des Kunden zum Schaden gilt als neue Angabe und verlangt eine erneute Prüfung. Im Postfach wartet sie auf Antwort.

**Module:** `backend/modules/documents/files.py` (Ablage), `file_checks.py` (Prüfung), `attachments.py` (Einträge), Ablauf `backend/database/attachment_store.py`.

## Übergangslösung

| Punkt | Festlegung |
| --- | --- |
| Zielsystem | Objektspeicher mit Verschlüsselung und eigenem Dienst zur Schadsoftwareprüfung |
| Grund für die lokale Lösung | Kostenfrei, ohne weiteren Dienst, für einen Server ausreichend (Stand 25. Dezember 2026) |
| Auslöser | Mehrere Serverinstanzen oder öffentlicher Betrieb |
| Schnittstellen | `save`, `load`, `discard`, `older_than` in `files.py`, `check` in `file_checks.py` |
| Migration | Dateien unter ihrer Kennung kopieren und mit SHA-256 vergleichen. Die Tabellen bleiben |
| Abnahme | `tests/test_dateianhaenge.py` gegen das neue System |

## Grenzen

- Ohne Virenscanner erkennt die Prüfung nur die genannten Merkmale. Vor einem öffentlichen Betrieb ist ein Scanner Pflicht.
- Bilder können Aufnahmeort und Gerät enthalten. Diese Angaben bleiben erhalten.
- PDF-Rechnungen mit eingebetteten Daten (ZUGFeRD) werden nicht angenommen.
- Inhalte sind nicht verschlüsselt. Die automatische Sicherung vor einer Migration umfasst nur die Datenbank, den Ordner `data/anhaenge` muss der Betreiber selbst sichern.
- Die Auskunft nennt die Dateien, enthält aber nicht ihren Inhalt. Er ist einzeln abrufbar.
- Hochgeladen wird im Arbeitsspeicher. Eine Begrenzung gleichzeitiger Anfragen folgt mit Schritt 19.
