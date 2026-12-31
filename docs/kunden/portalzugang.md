# Portalzugang

Schritt 21, zweiter Teil (Anforderung A2, E19). Kunden richten ihr Konto mit einem Code aus einem Schreiben selbst ein und ersetzen so auch ein vergessenes Passwort. Kein Admin ist nötig.

## Abnahmekriterien

1. Mit dem Vertrag entsteht genau ein Auftrag zur Einladung. Ein Fehler beim Versand gefährdet weder Vertrag noch Einladung.
2. Der Code geht nur an die gespeicherte Anschrift. Er steht in keiner Datenbank, keinem Protokoll und keiner internen Ansicht.
3. Er gilt einmal, bis zum letzten Tag und nur für seinen Vertrag. Fünf Fehlversuche sperren ihn, ein neuer ersetzt ihn.
4. Bekannte und unbekannte Angaben ergeben dieselbe Antwort.
5. Ein neues Passwort beendet alle Sitzungen des Kontos.
6. Todesfall, eingeschränkte Verarbeitung und Löschung verhindern den Zugang, auch mit einem bereits versendeten Code.
7. Konten mit weiteren Rollen und gesperrte Konten lassen sich nie per Brief öffnen.
8. Zwei Datensätze derselben Person werden nur mit Anmeldung, Code und passenden Merkmalen zusammengeführt.

## Regeln `portal-access-demo-v1`

| Regel | Wert |
| --- | --- |
| Gültigkeit des Codes | 30 Tage |
| Fehlversuche | 5 |
| Schreiben auf Wunsch | 3 in 30 Tagen, je Vertrag höchstens eines am Tag, solange dessen Code gilt |
| Offene Codes | Einer je Kunde, der neue ersetzt den alten |
| Hinweis an die bisherige Anschrift | Bei einer Anschriftenänderung in den letzten 30 Tagen |

| Lage beim Versand | Ergebnis |
| --- | --- |
| Kein Konto | Schreiben mit Code |
| Neuer Vertrag, Konto vorhanden | Kein Schreiben |
| Auf Wunsch, eigenes Kundenkonto vorhanden | Schreiben mit Code für ein neues Passwort |
| Zugang gesperrt oder Konto nicht per Brief zu öffnen | Kein Schreiben |

**Weiteren Vertrag zuordnen:** Ein Kunde hat durch abweichende Angaben manchmal zwei Datensätze. Angemeldet gibt er Nummer und Code des anderen Vertrags ein. Stimmen Vorname und Geburtsdatum überein und überschneiden sich keine Verträge, führt die Regel beide zusammen. Sonst bleiben sie getrennt, und der Code bleibt gültig. Vermutet die App einen zweiten Datensatz, [bietet das Portal den Code an](kundenportal-daten.md#dubletten-dubletten-demo-v1).

## Bedienung und API

- **Öffentlich:** **Zugang einrichten**, auch über die Anmeldeseite erreichbar. Dort lässt sich ein neuer Code anfordern.
- **Kundenportal:** **Meine Daten** > **Weiteren Vertrag zuordnen**.
- **Ohne Portal:** Die Seite und die Anmeldung nennen den Weg per Brief.
- **Interne Steuerung:** **Kundenverwaltung** > **Portalzugang** zeigt Konto, Einladungen, Stand der Codes und Schreiben ohne Code.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| POST | `/api/public/access/code` | `contract_number`, `last_name`. Immer dieselbe Antwort |
| POST | `/api/public/access/activation` | `contract_number`, `code`. Antwort `choose` mit `account` (`new` oder `existing`) und `usernames` |
| POST | `/api/public/access/activation` | zusätzlich `username`, `password`. Antwort `active` |
| POST | `/api/customer/access/contracts` | `contract_number`, `code` |
| GET | `/api/internal/customers/{id}/portal-access` | Übersicht |

## Daten

| Tabelle | Inhalt |
| --- | --- |
| `portal_invitation_orders`, `portal_invitation_results` | Auftrag mit Anlass, Ergebnis und Regelversion |
| `portal_letters` | Schreiben ohne Code und Hinweise an die bisherige Anschrift |
| `portal_codes`, `portal_code_attempts` (in `auth.db`) | Hashwert mit Salz, Gültigkeit, Ende und Fehlversuche |

Migration v033 legt die Tabellen im Vertragsbestand an, `auth.db` ergänzt ihre beim Öffnen.

**Zwei Datenbanken:** Der Auftrag entsteht in der Transaktion des Vertrags. Der Versand sperrt zuerst den Vertragsbestand, dann die Konten, immer in dieser Reihenfolge. Bricht er ab, bleibt der Auftrag offen. Der Lauf `portal-invitations` im [Tageslauf](../betrieb/tageslauf.md) sendet dann einen neuen Code und beendet abgelaufene.

**Module:** Regeln `backend/modules/customers/portal_access.py`, Codes `backend/auth/access_codes.py`, Schreiben `backend/modules/documents/access_letters.py`, Ablauf `backend/database/access_store.py` und `backend/processes/portal_access/`.

## Übergangslösungen

Schreiben mit Code liegen in der [simulierten Postablage](../vertrag/automatischer-abschluss.md#übergangslösung-postablage), mit demselben Zielsystem und derselben Schnittstelle. Offene Codes laufen nach 30 Tagen ab, eine Migration ist nicht nötig. Konten bleiben in `auth.db`, bis ein [Anmeldedienst](zugriff-und-konten.md#grenzen-der-übergangslösung) sie übernimmt. Offene Codes sind dann neu auszustellen, abzunehmen mit `tests/test_portalzugang.py`.

## Grenzen

- Der Code belegt nur den Zugriff auf die Post. Wer Briefe eines anderen öffnet, kann dessen Zugang einrichten. Daten und Kontaktwege schützt danach ein [zweiter Faktor](kundenportal-daten.md), der 30 Tage lang nicht per Brief kommt. Nach dem Setzen des Passworts geht ein Sicherheitshinweis per E-Mail hinaus.
- Wer eine Vertragsnummer kennt, kann den offenen Code durch Fehlversuche sperren. Der Kunde fordert dann einen neuen an.
- Eine Begrenzung der Anfragen je Herkunft folgt mit Schritt 19. Vorher darf die Seite nicht öffentlich erreichbar sein.
- Anfragen über dem Limit werden nicht gespeichert.
- Bestandskunden ohne Konto erhalten keine nachträgliche Einladung, können aber einen Code anfordern.
- Schreiben zum Portalzugang haben noch keinen Versandnachweis wie [Vertragsdokumente](../betrieb/dokumentenversand.md).
- Das Verfahren ist nicht juristisch geprüft.
