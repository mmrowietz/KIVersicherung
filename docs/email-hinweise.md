# E-Mail-Hinweise

Schritt 24 im [Umsetzungsplan](umsetzungsplan.md), Anforderungen A7 und A8 im [Abgleich](anforderungsabgleich.md), Entscheidung E16 vom 25. Dezember 2026. Eine E-Mail weist darauf hin, dass im Kundenportal neue Post liegt. Sie ersetzt kein Schreiben. Lokal geht nichts hinaus.

## Abnahmekriterien

1. Kunden mit Portalzugang erhalten einen Hinweis, wenn ein neues Schreiben oder eine ungelesene Nachricht des Versicherers im Portal liegt.
2. Die E-Mail nennt weder Namen, Vertrag, Schaden noch Art oder Zahl der Schreiben. Sie enthält keinen Link und keine Werbung.
3. Ein Hinweis deckt alles ab, was vor ihm im Portal lag. Mehrere Schreiben eines Tageslaufs führen zu einer E-Mail.
4. Hinweise sind voreingestellt an. Kunden schalten sie im Portal ab und wieder an, Mitarbeitende können das für sie erfassen. Jede Änderung bleibt gespeichert und wirkt ab dem nächsten Versuch.
5. Ohne wirksamen Hinweis gehen Schreiben, deren Zugang nötig ist, per Post. Das gilt nach einer Abschaltung und nach einem Fehlversuch. Im Portal stehen sie trotzdem.
6. Ein gescheiterter Hinweis hält weder das Schreiben noch andere Kunden auf. Er wird an höchstens drei Tagen versucht, einmal am Tag.
7. Verstorbene, gelöschte Kunden und Kunden mit eingeschränkter Verarbeitung erhalten keine E-Mail.
8. Jeder Versuch ist mit Zeitpunkt, Ergebnis, Textfassung und der verwendeten Fassung der Kundendaten gespeichert. Die Adresse wird nicht kopiert.
9. Die lokale Ablage wird nach 30 Tagen und mit der Löschung des Kunden geleert.

## Regeln `mail-hint-demo-v1`

| Regel | Festlegung |
| --- | --- |
| Voreinstellung | An (E16). Nach einer Zusammenführung zählt die letzte Wahl aller Datensätze der Person |
| Anlass | Neues Schreiben im Portal oder ungelesene Nachricht oder Datei des Versicherers. Eigene Nachrichten und Notizen zählen nicht |
| Zeitpunkt | Einmal täglich im [Tageslauf](tageslauf.md). Eine Nachricht vom Vormittag führt also erst zum nächsten Lauf zu einer E-Mail |
| Wiederholung | Je Neuigkeit an höchstens drei Tagen, einmal am Tag. Nach 30 Tagen gilt Ungelesenes nicht mehr als neu |
| Adresse | Die am Tag des Versuchs gültige Adresse aus den Kundendaten |
| Text | Vorlage `mail-hint-text-v1`, für alle Kunden gleich |

Den Versandweg eines Schreibens wählt `delivery-demo-v2`, siehe [Dokumentenversand](dokumentenversand.md):

| Lage | Weg |
| --- | --- |
| Kein Portalzugang | Post |
| Hinweis übergeben | Kundenportal |
| Hinweis abgeschaltet oder gescheitert | Post. Ins Portal gehen dann nur Schreiben zu Erstattung, Zahlweise und Mandat |

Die Ausnahmen stehen in `INFORMATIVE_KINDS`. Jede neue Dokumentart gilt ohne Eintrag als wichtig.

## Umsetzung

- `backend/modules/customers/mail_hints.py`: Regel, Einstellung, Protokoll und Suche nach Neuigkeiten.
- `backend/modules/documents/mail.py`: Text und Versandweg. Lokal entsteht je E-Mail eine Datei in `data/mailausgang/`, nur für den Serverbenutzer lesbar.
- `backend/database/mail_store.py`: Hinweis senden, nachholen, Ablage leeren und Einstellung ändern.
- Lauf `mail-hints` nach `document-delivery`. Der Versand sendet den Hinweis zu Schreiben selbst, weil der Weg davon abhängt.
- Migration v037: `mail_preferences`, `mail_notices` und `notice_id` an `document_delivery_attempts`. Trigger verhindern Änderungen und eine Zustellung mit einem gescheiterten Hinweis.
- Oberflächen: **Kundenportal → Meine Daten** und **Interne Steuerung → Kundenverwaltung → Hinweise per E-Mail**.
- Vorgänge `mail_preference_change` und `mail_notice` im [Vorgangskatalog](vorgangskatalog.md).

## Schnittstellen

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/customer/mail-hints` | Einstellung und eigene Adresse |
| POST | `/api/customer/mail-hints` | `enabled` |
| GET | `/api/internal/customers/{id}/mail-hints` | Einstellung, Änderungen und die letzten 20 Versuche |
| POST | `/api/internal/customers/{id}/mail-hints` | `enabled`, `reason` |

## Übergangslösung

| Punkt | Festlegung |
| --- | --- |
| Zielsystem | Mailserver oder Maildienst mit Absenderdomäne, Signatur (SPF, DKIM, DMARC) und Rückmeldung unzustellbarer E-Mails |
| Auslöser | Öffentlicher Betrieb mit echten Kunden |
| Schnittstelle | `mail.SENDERS["mail"]` erhält Kennung und fertige E-Mail. Die Kennung ist der Schlüssel gegen doppelte Annahme |
| Änderung am Ablauf | Übergabe und Rückmeldung trennen, damit kein Netzaufruf die Datenbank sperrt. Kommt eine E-Mail zurück, muss ein damit zugestelltes wichtiges Schreiben zusätzlich per Post gehen |
| Datenmigration | Keine. Rückmeldungen kommen als eigene Einträge hinzu, die lokale Ablage wird gelöscht |
| Abnahme | `tests/test_email_hinweise.py` gegen das neue System, dazu ein Test für unzustellbare E-Mails |

## Grenzen

- „Übergeben“ heißt nur, dass der Versandweg die E-Mail angenommen hat. Ob sie ankam oder gelesen wurde, weiß das System nicht.
- Adressen sind nicht bestätigt. Eine falsche Adresse erfährt, dass jemand Kunde ist, sonst nichts. Bis zu einer Bestätigung der Adresse eignet sich E-Mail nicht für Codes oder Unterlagen.
- Bricht eine Transaktion nach der Übergabe ab, kann der Kunde den Hinweis doppelt erhalten.
- Die Voreinstellung, der Zugang von Schreiben im Portal und die Auswahl der wichtigen Schreiben sind nicht rechtlich geprüft.
- Schreiben vor dem Vertrag und zum Portalzugang gehen weiter nur per Post.
