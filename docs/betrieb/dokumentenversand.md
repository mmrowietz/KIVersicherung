# Dokumentenversand

Schritt 14 im [Umsetzungsplan](../plaene/umsetzungsplan.md), Teil 3. Jedes neue Dokument erhält einen Versandauftrag, den der [Tageslauf](tageslauf.md) abarbeitet. Der Postversand ist simuliert, es geht nichts hinaus.

## Abnahmekriterien

1. Dokument und Versandauftrag entstehen gemeinsam oder gar nicht.
2. Kein Dokument wird doppelt zugestellt, auch bei wiederholtem oder parallelem Lauf. Das sichert auch die Datenbank ab.
3. Jeder Versuch ist mit Weg, Zeitpunkt und Ergebnis protokolliert.
4. Ein fehlgeschlagenes Dokument hält die übrigen nicht auf. Nach drei Fehlversuchen an verschiedenen Tagen wartet es auf Klärung.
5. An Verstorbene und an Kunden mit eingeschränkter Verarbeitung wird nichts versendet.
6. Mitarbeitende geben einen Auftrag mit Begründung erneut frei oder schließen ihn.
7. Dokumente aus der Zeit vor dieser Funktion erhalten keinen Auftrag.

## Regeln

| Regel | Festlegung |
| --- | --- |
| Versandweg (`delivery-demo-v3`) | Kundenportal, wenn der Kunde ein aktives Konto und eine bestätigte E-Mail-Adresse hat und ein [Hinweis per E-Mail](email-hinweise.md) übergeben ist, sonst Post. Kommt der Hinweis zurück, geht das Schreiben zusätzlich per Post und gilt erst dann als zugestellt. Schreiben zu Erstattung, Zahlweise und Mandat gehen auch ohne Hinweis ins Portal. Entschieden wird bei jedem Versuch neu. |
| Interne Schreiben | Immer Post, etwa an den Ansprechpartner im [Todesfall](../kunden/todesfall.md) |
| Zeitpunkt | Einmal täglich. Im Portal ist ein Dokument schon vorher sichtbar. |
| Prüfsumme | Passt der Text nicht zu ihr, gilt der Versuch als fehlgeschlagen. |
| Versuche | Höchstens einer am Tag und drei bis zur Klärung. Eine erneute Freigabe erlaubt drei weitere. |
| Gesperrte Empfänger | Der Auftrag ruht ohne Versuch und wird zur Klärung angezeigt. Endet die Sperre, geht er mit dem nächsten Lauf hinaus. |
| Gelöschte Dokumente | Sie werden nicht mehr versendet. |

## Nachweis des Zugangs

Nur für die letzte [Mahnung](../zahlung/mahnung.md), weil daraus eine Kündigung folgen kann (§§ 37 und 38 VVG). Regel `receipt-proof-demo-v1`, `backend/modules/documents/receipts.py`, Migration v047:

- **Portal:** Der Kunde ruft die Dokumente des Vertrags oder das PDF ab. Festgehalten wird nur der erste Tag, in `document_receipts`. Ein Abruf durch Mitarbeitende zählt nicht.
- **Post:** Solange der Nachweis fehlt, geht einmal ein Brief mit Zustellnachweis hinaus (`document_proof_letters`), nach einem Fehler täglich erneut. Der Lauf fragt danach täglich nach dem Tag der Zustellung.
- Ein Tag vor dem Versand oder in der Zukunft wird nicht übernommen. Ohne Rückmeldung bleibt der Zugang unbewiesen.
- Mitarbeitende sehen den Nachweis im Vertragskonto und in der Aufbereitung vor einer Kündigung. Kunden sehen ihn dort nicht, eine Datenauskunft enthält ihn.

## Umsetzung

- `backend/modules/documents/deliveries.py`: Aufträge, Versuche, Entscheidungen und abgeleiteter Stand.
- `backend/modules/documents/channels.py`: Versandwege als austauschbare Funktionen.
- `backend/database/delivery_store.py`: Wahl des Weges, Abarbeitung und Klärung.
- Lauf `document-delivery` nach allen Läufen, die Dokumente erstellen, damit auch die Dokumente desselben Tages enthalten sind.
- Migration v023: `document_deliveries`, `document_delivery_attempts`, `document_delivery_decisions`. `finished_at` setzt die Datenbank selbst. Offene Aufträge findet ein eigener Index, unabhängig von der Zahl erledigter.
- Oberfläche: **Interne Steuerung → Versand** mit Übersicht und Klärung. **Rechnungen und Dokumente** nennt je Dokument Weg und Tag der Zustellung.

## Schnittstellen

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/internal/deliveries` | Anzahlen und Aufträge zur Klärung, höchstens 100 |
| POST | `/api/internal/deliveries/{id}/retry` | `reason` |
| POST | `/api/internal/deliveries/{id}/close` | `reason` |

`GET .../policies/{id}/documents` enthält je Dokument `delivery`. Kunden sehen darin nur Weg und Tag einer erfolgten Zustellung.

## Übergangslösung

Zielbild ist ein Druckdienstleister. Für E-Mails gilt die [eigene Übergangslösung](email-hinweise.md#übergangslösung). Auslöser ist der Betrieb mit echten Kunden.

- **Schnittstelle:** Ein Versandweg erhält Auftragsnummer und Dokument. Die Auftragsnummer muss der Dienst als Schlüssel gegen doppelte Annahme verwenden, weil eine Antwort nach erfolgter Annahme verloren gehen kann.
- **Zustellnachweis:** `channels.send_with_proof` und `channels.proof_of` sind simuliert, die Zustellung gilt am Tag des Versands als erfolgt. Zielsystem ist die Rückmeldung des Druckdienstleisters. Vor dem Wechsel sind simulierte Nachweise zu verwerfen, aus ihnen darf keine echte Kündigung folgen. Abnahme: `tests/test_zugangsnachweis.py`.
- **Änderung am Ablauf:** Heute laufen alle Versuche eines Vertrags in einer Transaktion. Mit einem echten Dienst sind Versuch und Rückmeldung zu trennen, damit kein Netzaufruf die Datenbank sperrt.
- **Datenmigration:** Keine. Rückmeldungen wie „unzustellbar“ kommen als eigene Einträge hinzu.
- **Abnahme:** `tests/test_dokumentenversand.py` muss weiter gelten, besonders der Paralleltest.

## Grenzen

- „Zugestellt“ heißt: im Portal bereitgestellt oder simuliert der Post übergeben. Ob der Kunde ein Schreiben geöffnet hat, wird nur für die letzte Mahnung erfasst.
- Fristen richten sich nach dem Dokumentdatum und nicht nach der Zustellung. Ausnahme ist die Mindestfrist nach der letzten Mahnung.
- Die Post verwendet die Anschrift im Dokument. Nach einem Umzug wird sie nicht ersetzt.
- Rechtliche Anforderungen an den Zugang von Erklärungen sind nicht geprüft, auch nicht, ob ein protokollierter Abruf als Beweis genügt.
