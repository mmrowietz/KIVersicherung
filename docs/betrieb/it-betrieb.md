# IT-Betrieb und Notfall

Schritt 76 im [Plan der Pflichtprozesse](../plaene/pflichtprozesse-plan.md#76-it-betrieb-und-notfall), dort stehen die Abnahmekriterien. Rechtlicher Hintergrund: Gutachten B37, N19 und N20. Regel `it-betrieb-demo-v1`. Den zweiten Faktor für Mitarbeitende beschreibt [Zugriff und Konten](../kunden/zugriff-und-konten.md#zweiter-faktor).

Die Seite „IT-Betrieb“ (`/intern#/it-operations`) zeigt Sicherungen, Notfallplan, Dienstleister und Systemverzeichnis.

## Wo eine Person nötig ist

| Aufgabe | Wer | Vorschrift |
| --- | --- | --- |
| Sichern, proben, löschen, Verzeichnis führen | Regel | keine verlangt eine Person |
| Dienstleister einstufen und überwachen | Beauftragte Person | § 32 VAG, Art. 28 DORA |
| Wichtige Ausgliederung genehmigen | Zwei Personen der Geschäftsleitung | §§ 23, 32 VAG |
| Notfallplan genehmigen | Zwei Personen der Geschäftsleitung | Art. 5 Abs. 2, Art. 11 DORA |

## Sicherungen

Der Ablauf `it-operations` läuft als erster im [Tageslauf](tageslauf.md). So bleibt der Stand vor den Buchungen des Tages erhalten.

| Regel | Wert |
| --- | --- |
| Häufigkeit | Jeden Tag |
| Inhalt | Alle Datenbanken aus `paths.DATABASES` und der Ordner `anhaenge` |
| Probe | Alle 7 Tage: wiederherstellen, dann Prüfsummen, Aufbau und Zahl der Einträge je Tabelle vergleichen |
| Aufbewahrung | 14 Tage, die neueste bleibt immer. Das liegt innerhalb der 90 Tage aus E6 |
| Rechte | Nur der Besitzer der Dateien kann lesen |

Die Zahl der Einträge stammt aus derselben Lesetransaktion wie die Kopie. Buchungen während der Sicherung verfälschen den Vergleich nicht. Eine Sicherung erscheint erst, wenn sie vollständig ist. Gemessen mit 230 MB: rund 3 Sekunden für die Sicherung, 2 Sekunden für die Probe.

**In einem vorhandenen Bestand** beginnt der Lauf erst nach zwei Freigaben: Die Rolle `legal` gibt Gutachten B37 frei, dann gibt die Geschäftsleitung den Ablauf unter „Automatische Abläufe“ frei. Bis dahin steht er im Arbeitskorb, und `create` sichert von Hand. In einem neuen Bestand läuft er sofort.

**Ort:** `KIV_BACKUP_DIR`. Ohne Angabe ist es der Ordner `sicherungen/` neben `data/`, bei gesetztem `KIV_DATA_DIR` der Ordner `backups/taeglich` darin. Die Seite zeigt, ob der Ort auf einem anderen Datenträger liegt. Nur das schützt vor einem Defekt.

Bei zu wenig Speicher oder einem Fehler laufen die übrigen Läufe weiter. Der Fall steht im [Arbeitskorb](arbeitskorb.md).

## Wiederherstellen

1. Server anhalten, beschädigten Ordner unverändert aufheben.
2. Vorhandene Sicherungen anzeigen:

```bash
python3 -m backend.jobs.backups list
```

3. In einen neuen Ordner wiederherstellen. Vorhandene Dateien überschreibt der Befehl nie:

```bash
python3 -m backend.jobs.backups restore NAME ORDNER
```

4. Server mit `KIV_DATA_DIR=ORDNER` starten, Anmeldung und einen Vertrag prüfen.
5. Löschungen seit der Sicherung wiederholen. Die Kennungen stehen nur im beschädigten Bestand. Ist er nicht lesbar, sind die Löschersuchen aus Briefen und E-Mails nachzutragen.
6. Fehlende Eingänge aus Briefen, E-Mails und Kontoauszügen nachtragen.

`list` und `restore` brauchen die Datenbanken der Anwendung nicht. `create` sichert sofort, `test` startet die Probe.

## Systemverzeichnis

Es entsteht bei jedem Aufruf aus Code und Konfiguration, niemand pflegt es. Der Tageslauf speichert geänderte Stände in `system_registers`.

| Teil | Quelle |
| --- | --- |
| Datenbanken | `paths.DATABASES` |
| Eigene Schnittstellen | `api/channels` |
| Verbindungen nach außen | Rechtsquellen, KI-Wege, Marktquellen. Ein Test vergleicht die Adressen mit dem Code |
| Dienstleister | KI-Wege und GitHub |
| Programme und Pakete | `requirements*.txt` mit der installierten Version |
| Einstellungen | Umgebungsvariablen im Code, nur Name und ob gesetzt. Werte können Schlüssel sein und stehen nie darin |

## Dienstleister

Eine Person stuft jeden Dienstleister ein. Jede Änderung ist ein neuer Eintrag.

| Art | Pflichtangaben |
| --- | --- |
| Ausgliederung (§ 32 VAG) | Beauftragte Person. Bei wichtigen Aufgaben zusätzlich angenommener [Beschluss](schluesselfunktionen.md) und Plan für den Ausstieg |
| IKT-Dienstleistung (Art. 28 DORA) | Beauftragte Person. Bei wichtigen Aufgaben zusätzlich Plan für den Ausstieg |
| Weder noch | Begründung |

Die beauftragte Person braucht ein aktives Konto mit der Rolle `internal`. Im Arbeitskorb stehen Dienstleister im Einsatz ohne Einstufung, fehlende Anzeigen an die Aufsicht (§ 47 Nr. 8 VAG) und beauftragte Personen ohne Zugang. Die App sendet keine Anzeige.

## Notfallplan

Die App schreibt einen Entwurf aus Verzeichnis und Regeln. Was nur das Unternehmen weiß, ist mit „[bitte ergänzen]“ markiert. Solange eine Markierung im Text steht, lässt er sich nicht vorlegen. Der Plan gilt, wenn zwei Personen der Geschäftsleitung zustimmen. 60 Tage vor Ablauf eines Jahres steht die neue Vorlage im Arbeitskorb.

## Umsetzung

| Ort | Inhalt |
| --- | --- |
| `backend/modules/it_operations/` | Fristen, Systemverzeichnis und Entwurf des Plans |
| `backend/database/backups.py` | Dateien der Sicherungen |
| `backend/database/it_store.py` | Abläufe und Einträge |
| `backend/jobs/backups.py` | Kommandozeile |
| `backups`, `backup_tests`, `backup_removals`, `system_registers`, `service_providers` (v060) | Unveränderliche Einträge |

Schnittstellen unter `/api/internal/it-operations`: `GET` für die Übersicht, `POST /providers` für eine Einstufung. Den Notfallplan nimmt `/api/internal/governance/resolutions` an.

## Übergangslösungen

| Heute | Zielsystem | Auslöser | Schnittstelle und Migration | Abnahme |
| --- | --- | --- | --- | --- |
| Unverschlüsselte Dateien auf einem lokalen Datenträger | Verschlüsselter Speicher an einem anderen Ort, Löschschutz für die Aufbewahrungszeit | Erste echte Kundendaten | `create`, `names`, `restore`, `remove` in `backups.py`. Alte Sicherungen laufen nach 14 Tagen aus | Probe aus dem entfernten Speicher besteht, auch ohne Zugriff auf den Server |
| Tägliche Kopie ganzer Dateien | Fortlaufende Sicherung des Datenbankdienstes | Umstieg auf einen Datenbankserver oder mehr als ein Tag Verlust ist nicht tragbar | `_save_database` entfällt, Prüfung über Zahl der Einträge bleibt | Wiederherstellung auf einen beliebigen Zeitpunkt |
| Codes aus einer Authenticator-App | Anmeldedienst mit Passkeys | Erster Zugriff von außerhalb des Entwicklungsrechners | `begin_second_factor` und `confirm_second_factor` in `auth/service.py`. Alle richten den neuen Faktor einmal ein | `tests/test_zweiter_faktor.py` und `tests/test_zugriffsschutz.py` gelten weiter |

## Grenzen

- Der Server überwacht sich nicht selbst. Steht er still, entsteht weder Sicherung noch Meldung. Ein externer Wächter gehört zum Zielsystem.
- Gespeichert ist nicht, ob der Notfallplan geübt wurde. Art. 11 Abs. 6 DORA verlangt Tests mindestens jährlich.
- Das Informationsregister nach Art. 28 Abs. 3 DORA gibt es nicht im amtlichen Format.
- Die Gutachten sind von einer KI geschrieben und nicht juristisch geprüft.
