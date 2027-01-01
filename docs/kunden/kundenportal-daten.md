# Eigene Daten im Kundenportal

Schritt 49 Teil 1 des [Umbaus](../plaene/automatisierungsumbau.md). Kunden erledigen Auskunft, Löschersuchen, Einschränkung, Berichtigung des Geburtsdatums und das Zusammenführen doppelter Datensätze selbst. Davor steht ein zweiter Faktor. Teil 2 sind die [Übertragung eines Vertrags](versicherungsnehmerwechsel.md#übertragung-im-portal) und die [Online-Meldung eines Todesfalls](todesfall.md#online-meldung).

## Abnahmekriterien

**Zweiter Faktor ([Gutachten B25](../recht/automatisierungsgutachten.md))**

1. Ohne bestätigten Code gibt das Portal keine Datenauskunft heraus und ändert weder Anschrift, Name, E-Mail-Adresse, Bankverbindung noch Geburtsdatum. Es speichert dann auch nichts.
2. Die Prüfung liegt an einer Stelle vor allen Aktionen. Ein neuer Weg zu geschützten Daten fällt im Test auf, wenn er nicht eingeordnet ist.
3. Eine Bestätigung gilt nur für ihre Sitzung und nur kurz. Codes gelten einmal, laufen ab und enden nach Fehlversuchen. Sie stehen in keiner Datenbank, keinem Protokoll und keiner Ansicht.
4. Der Code geht nie über den Weg, mit dem das Passwort zuletzt gesetzt wurde. Wer nur die Post eines Kunden liest, kommt nicht an die Daten.
5. Nach einer Änderung geht ein Hinweis an die bisherige E-Mail-Adresse.
6. Wer den Code nicht empfangen kann, sieht einen Weg ohne Portal.

**Auskunft, Löschung, Einschränkung (B23)**

7. Eine vollständige Auskunft mit allen Pflichtangaben entsteht sofort und ohne Mitarbeitende.
8. Freie Texte von Mitarbeitenden, die der Kunde noch nicht kennt, hält die Regel einzeln zurück. Sie nennt das in der Auskunft und legt sie einer Person vor. Der Rest kommt trotzdem sofort.
9. Ein Löschersuchen wird im Portal angenommen und sofort schriftlich bestätigt. Die Regel lehnt nie ab: Läuft ein Vertrag, entscheidet eine Person.
10. Dasselbe gilt für die Einschränkung der Verarbeitung.

**Geburtsdatum (B4)**

11. Ohne Folge für Beitrag und Annahme berichtigt die Regel sofort.
12. Ändert sich nur der Beitrag, sieht der Kunde ihn vorher, lädt einen Nachweis hoch und stimmt zu. Erst dann wird berichtigt.
13. Wäre der Vertrag mit dem richtigen Datum nicht zustande gekommen, wird das Datum am Kunden berichtigt. Den Vertrag ändert die Regel nicht, eine Person entscheidet.
14. Deutet das Datum auf eine andere Person hin oder wurde es schon einmal berichtigt, entscheidet eine Person.

**Dubletten (B2)**

15. Gibt es einen zweiten Datensatz mit gleichem Namen, Geburtsdatum und gleicher Anschrift, bietet das Portal einen Code per Post an. Es zeigt keine Daten des anderen Datensatzes.
16. Ohne eingegebenen Code wird nichts zusammengeführt.

**Für alle**

17. Jede Entscheidung speichert Regelversion, Eingaben, Ergebnis und Rechtsgrundlage. Ist die Automatik angehalten, geht jede Anfrage an eine Person.

## Zweiter Faktor `portal-confirmation-demo-v1`

Er schützt Kundendaten, Bankverbindung, Erstattungskonto, Geburtsdatum und Datenschutzersuchen. Die Einordnung aller schreibenden Wege steht in `CONFIRMED` und `UNCONFIRMED` in `backend/api/channels/__init__.py`. Wer die Bestätigung nicht hat, erhält 403 mit `confirmation_required`. Das Portal öffnet dann ein Fenster für den Code und wiederholt die Aktion.

| Regel | E-Mail | Brief |
| --- | --- | --- |
| Gültigkeit | 10 Minuten, nur in der anfordernden Sitzung | 14 Tage, in jeder Sitzung des Kunden |
| Höchstzahl | 5 am Tag | 3 in 30 Tagen |
| Ausgeschlossen | Adresse ist unzustellbar | 30 Tage nach einem Passwort aus einem Brief |

- Ein Code gilt einmal und endet nach fünf Fehlversuchen. Ein neuer ersetzt den alten desselben Wegs.
- Die Bestätigung gilt 15 Minuten in dieser Sitzung.
- Nach jeder geschützten Änderung und nach einem neuen Passwort geht ein Sicherheitshinweis an die Adresse, die vor der Änderung galt. Er nennt den Anlass, aber keine Werte.
- Vertragserklärungen wie Kündigung oder Schadenmeldung brauchen keinen Code. Sie ändern weder Kontaktweg noch Bankverbindung und geben keine Auskunft.

## Auskunft, Löschung, Einschränkung `eigene-daten-demo-v1`

| Lage | Auskunft | Löschersuchen und Einschränkung |
| --- | --- | --- |
| Nichts läuft mehr | Sofort | Sofort angenommen, Schreiben direkt auf der Seite, Portal gesperrt |
| Vertrag, Schaden, Saldo, Verfahren oder Löschsperre offen | Sofort | Anliegen an eine Person |
| Regel angehalten | Anliegen an eine Person | Anliegen an eine Person |

- **Pflichtangaben** nach Art. 13 bis 15 DSGVO stehen in `privacy/information.py` (`auskunft-angaben-v1`). Der Kunde speichert eine lesbare Seite oder eine JSON-Datei.
- **Texte von Mitarbeitenden**, die der Kunde noch nicht kennt, werden einzeln zurückgehalten und genannt. Dieselbe Menge geht nur einmal an eine Person, auch wenn der Kunde die Auskunft wiederholt. Die Antwort kommt im Postfach oder nach einer Sperre des Portals per Brief.
- Vor einem Ersuchen, das sofort wirkt, steht der Hinweis, dass der Zugang endet. Der Kunde bestätigt ihn.
- Eine Löschsperre nennt das Portal nicht. Es sagt nur, dass eine Person entscheidet.

## Geburtsdatum `geburtsdatum-demo-v1`

Die Vorschau rechnet die echten Folgen in einer Transaktion durch und verwirft sie.

| Ergebnis | Weg |
| --- | --- |
| Beitrag bleibt gleich | Sofort berichtigt |
| Beitrag ändert sich | Beträge ansehen, Nachweis hochladen, zustimmen, dann berichtigt. Haben sich die Beträge seit der Vorschau geändert, ist eine neue Zustimmung nötig |
| Zu diesem Vertrag gab es einen Fall zu [falschen Angaben](../vertrag/anzeigepflicht.md) | Datum am Kunden berichtigt, Vertrag folgt nur dem Fall |
| Tarif oder Annahme erlaubt das Alter nicht | Datum am Kunden berichtigt, Vertrag unverändert, eine Person entscheidet (§ 19 VVG) |
| Weniger als zwei von Tag, Monat und Jahr bleiben gleich, ohne dass Tag und Monat vertauscht sind | Eine Person entscheidet |
| Kein Datum gespeichert oder zweite Berichtigung | Eine Person entscheidet |
| Andere Person mit gleichem Namen, gleicher Anschrift und diesem Datum | Eine Person entscheidet |

## Dubletten `dubletten-demo-v1`

Stimmen Name, Geburtsdatum und Anschrift überein und hat der andere Datensatz einen Vertrag, bietet das Portal einen Code per Post an. Er läuft über den [Portalzugang](portalzugang.md). Erst Vertragsnummer und Code führen die Datensätze zusammen.

## Bedienung und API

**Kundenportal > Meine Daten:** Geburtsdatum, Auskunft und Löschung, weiterer Vertrag. Pfade unter `/api/customer`:

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/confirmation` | Verfügbare Wege, offene Codes, Hilfe ohne Portal |
| POST | `/confirmation/code` | `channel`: `mail` oder `letter` |
| POST | `/confirmation` | `code` |
| GET | `/privacy` | Ob ein Ersuchen sofort wirkt, Gründe, bisherige Ersuchen |
| POST | `/privacy/disclosure` | Auskunft. `outcome`: `provided`, `partly` oder `referred` |
| POST | `/privacy/erasure` | `reason` optional. `restricted` oder `referred` |
| POST | `/privacy/restriction` | `ground` (`accuracy`, `unlawful`, `claims`, `objection`), `reason` optional |
| POST | `/birth-date/preview` | `birth_date`. Antwort mit `way`, Beträgen und `agreement` |
| POST | `/birth-date/proof` | Datei, Name im Kopf `X-File-Name` |
| POST | `/birth-date` | `birth_date`, bei geändertem Beitrag `evidence` und `agreement` |
| GET, POST | `/duplicate`, `/duplicate/code` | Angebot und Code per Post |

## Daten und Module

Migration v051. Alle Tabellen sind unveränderlich und stehen im Personenbezugskatalog.

| Tabelle | Inhalt |
| --- | --- |
| `portal_confirmation_codes`, `portal_confirmation_entries` | Hashwert mit Salz, Weg, Ablauf, Eingaben und Bestätigungen je Sitzung. Die Sitzung steht nur als Prüfwert darin |
| `security_notices` | Anlass, Ergebnis und verwendete Kundenversion, ohne Adresse |
| `customer_letters` | Bestätigungen zu Löschung und Einschränkung |
| `rule_decisions.customer_id` | Entscheidungen ohne Vertrag gehören zum Kunden |
| `customer_change_reasons.recorded_by` | Wer eine Kundenänderung erfasst hat |

Regeln: `backend/modules/customers/confirmations.py`, `self_service.py`. Abläufe: `backend/database/confirmation_store.py`, `own_data_store.py`, `own_birth_date_store.py`, `duplicate_store.py`. Oberfläche: `webapp/shared/second-factor.mjs`, `webapp/customer-portal/own-data.mjs`. Tests: `tests/test_kundenportal_daten.py`, `tests/own-data.test.mjs`.

## Beteiligung von Menschen

Vorgeschrieben ist sie nur, wenn eine Entscheidung dem Kunden schadet (Art. 22 DSGVO). Deshalb sagt die Regel nur zu und gibt den Rest ab. Die Abläufe `own-data-requests`, `birth-date-corrections` und `duplicate-offers` stehen in der [Aufsicht](../betrieb/aufsicht-automatik.md). In bestehenden Installationen starten sie erst nach Freigabe der Regeln und Gutachten. Bis dahin geht jedes Ersuchen an eine Person. Der zweite Faktor gilt sofort.

## Architekturentscheidung und Übergangslösung

**Stand 29. Dezember 2026:** Code per E-Mail oder Brief, weil beides ohne neue Dienste lokal läuft und jeder Kunde es hat. TOTP wurde nicht gewählt: Auch solche Codes lassen sich auf gefälschten Seiten abfangen, und der Kunde braucht eine App.

- **Zielsystem:** Passkeys (WebAuthn) über den [Anmeldedienst](zugriff-und-konten.md#grenzen-der-übergangslösung), der Code bleibt als Ersatzweg.
- **Auslöser:** erster öffentlicher Betrieb.
- **Schnittstelle:** `confirmation_store.require` und die Antwort `confirmation_required`. Fachlogik und Oberfläche bleiben gleich.
- **Migration:** keine, offene Codes laufen ab.
- **Abnahme:** `tests/test_kundenportal_daten.py`, Klassen `ProtectionTests` und `ConfirmationTests`.

E-Mails und Briefe liegen lokal in `data/mailausgang/` und `data/postausgang/`, siehe [E-Mail-Hinweise](../betrieb/email-hinweise.md) und [Postablage](../vertrag/automatischer-abschluss.md#übergangslösung-postablage).

## Grenzen

- Wer Passwort und E-Mail-Postfach eines Kunden kennt, kommt an die Daten.
- Kommt eine E-Mail mit einem Code zurück, hält die App das nicht fest. Der Kunde wählt dann den Brief.
- Ungewöhnliche Anmeldungen meldet die App noch nicht.
- Den Inhalt des Nachweises prüft niemand vorab. Die Datei wird technisch geprüft, Personen sehen Stichproben.
- Bei laufendem Vertrag lassen sich einzelne Daten nicht einschränken.
- Vor dem Aufheben einer Einschränkung unterrichtet eine Person den Kunden (Art. 18 Abs. 3 DSGVO), die App erinnert nicht daran.
- Dubletten ohne Vertrag führen Mitarbeitende zusammen.
- Empfänger und Zwecke in der Auskunft beschreiben die Demo. Regelwerte sind Annahmen, die Texte sind nicht juristisch geprüft.
