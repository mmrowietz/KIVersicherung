# Postfach

Schritt 21, dritter Teil (Anforderung A6). Kunden und Versicherer schreiben sich im Portal zu einem Vertrag, einem Schaden, einer Rechnung oder allgemein. Dateien beschreibt [Dateianhänge](dateianhaenge.md).

## Abnahmekriterien

1. Nachrichten, Notizen, Zuständigkeit und Abschluss sind unveränderliche Einträge mit Person und Zeitpunkt.
2. Jede Nachricht eines Kunden hat eine Antwortfrist und eine zuständige Person, sobald es ein aktives internes Konto gibt.
3. Keine Nachricht bleibt unbemerkt liegen: Wartende Anliegen stehen vollständig oben in der Arbeitsliste, überfällige sind markiert und werden weitergegeben.
4. Kunden sehen nur eigene Anliegen und keine Notizen, Gründe eines Abschlusses oder Namen von Mitarbeitenden.
5. Ein Bezug ist nur zu eigenen Verträgen, Schäden und Rechnungen möglich. Nach einem Wechsel sieht der neue Versicherungsnehmer frühere Anliegen nicht.
6. Der Versicherer kann nur schreiben, wenn der Kunde die Nachricht lesen kann.
7. Doppeltes Absenden erzeugt keinen zweiten Eintrag.
8. Anliegen gehören zu Auskunft, Aufbewahrung und Löschung.

## Regeln `mailbox-demo-v2`

| Regel | Wert |
| --- | --- |
| Antwort des Versicherers | Bis zum Ende des dritten Werktags nach dem ersten unbeantworteten Eintrag, ohne Wochenenden und bundesweite Feiertage |
| Eilige Nachricht | Bis zum Ende des nächsten Werktags, Antwort und Abschluss erst nach der [Einordnung](post-mit-ki.md) |
| Zuständige Person | Bleibt, solange ihr Konto aktiv ist. Sonst wer den Schaden prüft, danach wer die wenigsten offenen Anliegen hat, bei Gleichstand alphabetisch |
| Frist abgelaufen | Einmal je wartendem Anliegen: Meldung speichern und an eine andere Person geben, falls es eine gibt |
| Einträge je Kunde und Tag | 30, Dateien eingeschlossen |

| Stand | Bedeutung |
| --- | --- |
| Wartet auf Antwort | Der Kunde hat nach der letzten Antwort geschrieben oder eine Datei gesendet |
| Beantwortet | Die letzte Nachricht kam vom Versicherer |
| Abgeschlossen | Ohne Nachricht im Portal beendet, mit Begründung. Eine neue Nachricht des Kunden öffnet das Anliegen wieder |

Stand, Frist und Zuständigkeit werden aus den Einträgen abgeleitet und nicht gespeichert. Eine Datei oder Notiz des Versicherers gilt nicht als Antwort.

## Bedienung und API

- **Kundenportal:** **Postfach** mit Zahl der neuen Nachrichten. Beim Öffnen eines Anliegens wird der Lesestand gespeichert.
- **Interne Steuerung:** **Postfach** mit Arbeitsliste, Antwort, Notiz, Zuweisung, Abschluss und neuer Nachricht an einen Kunden.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/customer/conversations` | Eigene Anliegen, Zahl ungelesener Nachrichten, mögliche Bezüge |
| POST | `/api/customer/conversations` | `topic`, `subject`, `content` |
| POST | `/api/customer/conversations/{id}/read` | `{}`, speichert den Lesestand |
| GET | `/api/internal/conversations` | `waiting` vollständig, `others` höchstens 100, `total` |
| POST | `/api/internal/conversations` | zusätzlich `customer_id` |
| GET | `/api/internal/customers/{id}/conversation-topics` | Mögliche Bezüge eines Kunden |
| POST | `/api/internal/conversations/{id}/notes`, `/assignment`, `/close` | `content`, `assignee` oder `reason` |
| GET | `/api/{customer,internal}/conversations/{id}` | Verlauf |
| POST | `/api/{customer,internal}/conversations/{id}/messages` | `content` |

`topic` ist `general`, `contract:<Vertrag>`, `claim:<Schaden>` oder `invoice:<Rechnung>`.

## Daten

| Tabelle | Inhalt |
| --- | --- |
| `conversations` | Kunde, Bezug und Betreff |
| `conversation_entries` | Nachricht, Datei, Notiz, Zuweisung, Fristmeldung oder Abschluss mit Regelversion |
| `conversation_reads` | Bis zu welcher Nachricht der Kunde wann gelesen hat |

Migration v034. Trigger verhindern Änderungen, nur der Löschlauf ersetzt Texte. Allgemeine Anliegen folgen der Aufbewahrung des Kunden, alle anderen der des Vertrags. Ein unbeantwortetes Anliegen hält die Löschung auf, siehe [Auskunft und Löschung](../recht/auskunft-loeschung.md).

**Module:** Regeln `backend/modules/customers/conversations.py`, Ablauf `backend/database/conversation_store.py`, [Tageslauf](tageslauf.md) `mailbox`. Vorgänge stehen im [Vorgangskatalog](vorgangskatalog.md).

## Grenzen

- Auf ungelesene Nachrichten weist einmal täglich eine [E-Mail](email-hinweise.md) hin, nicht sofort.
- Die Frist ist ein interner Zielwert ohne rechtliche Prüfung. Feiertage einzelner Länder fehlen.
- Eine Erklärung im Postfach, etwa eine Kündigung oder ein Widerruf, löst keinen Vorgang aus. Eine Regel [markiert sie als eilig](post-mit-ki.md), ein Mensch ordnet sie ein und erfasst sie. Ob für Fristen schon der Eingang der Nachricht zählt, ist rechtlich zu klären.
- Die Liste der Bezüge und die Kundenauswahl sind nicht seitenweise geladen. Für große Bestände brauchen beide eine Suche, und Stand und Frist gespeicherte Werte mit Index.
- Alle internen Konten sehen alle Anliegen. Teams und Vertretungen fehlen.
