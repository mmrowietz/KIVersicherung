# Auskunft, Sperrung und Löschung

## Abnahmekriterien

1. Eine Auskunft enthält alle gespeicherten Daten eines Kunden, auch aus zusammengeführten Datensätzen, und keine Daten Dritter. Jede Auskunft wird protokolliert, ohne ihren Inhalt.
2. Ein Löschersuchen wird immer gespeichert. Sonst wird die Verarbeitung bis zur Löschung eingeschränkt. Bei laufendem Vertrag entscheidet im [Portal](../kunden/kundenportal-daten.md) eine Person, intern wird es abgelehnt.
3. Eine Einschränkung sperrt Portalzugang und Änderungen und blendet Anschrift, E-Mail und Geburtsdatum aus. Sie ist mit Begründung aufhebbar.
4. Eine Löschsperre verhindert jede Löschung zum Kunden, bis sie aufgehoben wird.
5. Ein Löschlauf zeigt zuerst eine Vorschau. Von Hand wirkt er erst nach Freigabe durch einen Admin. Die [Regel des Monatslaufs](../betrieb/folgearbeiten.md) gibt ihn selbst frei, sichert vorher und bricht über der Obergrenze ab, ohne zu löschen (E39).
6. Jeder Eintrag wird bei der Ausführung erneut geprüft. Neu hinzugekommene Fälle werden nicht gelöscht, inzwischen gesperrte übersprungen.
7. Danach ist in den Datenbankdateien kein Personenbezug des Kunden auffindbar. Zeitintervalle, Beträge und Entscheidungen bleiben gültig.
8. Bei einem übertragenen Vertrag werden nur die Daten des Kunden gelöscht, dessen Frist abgelaufen ist. Der Vertrag des anderen bleibt änderbar.
9. Jede Tabelle ist im Personenbezugskatalog eingeordnet. Eine neue Tabelle ohne Einordnung lässt die Tests fehlschlagen.

## Fristen `retention-demo-v5`

| Eintrag | Auslöser | Frist | Maßnahme |
| --- | --- | --- | --- |
| `calculations`: Berechnungen ohne Personenbezug | Berechnung | 90 Tage | Löschen |
| `calculations`: [Unterlagen](../vertrag/vorvertragliche-unterlagen.md) ohne Antrag | Erstellung | 90 Tage | Löschen |
| `calculations`: nie angenommene [Angebote](../vertrag/angebote.md) | Ablauf | 90 Tage | Postleitzahl und Geburtsdatum entfernen |
| `calculations`: [Widerrufserklärungen](../zahlung/widerruf-fristen.md) ohne zugehörigen Antrag | Eingang | 3 Jahre zum Jahresende, dazu 90 Tage | Name, Nummer, E-Mail und Bestätigungstext überschreiben |
| `application`: Antrag ohne Vertrag, mit [Anfragen und Schreiben](../vertrag/automatischer-abschluss.md) | letzte Entscheidung oder letzter Eintrag zu einem Einspruch oder Verfahren | 3 Jahre zum Jahresende | Überschreiben |
| `contract`: Vertrag je Kunde | Vertragsende oder Übertragung, spätestens letzte Rechnung, Zahlung, letztes Dokument oder letzter Eintrag zu einem Schaden, [Anliegen](../betrieb/postfach.md) oder [Einspruch](../schaden/einsprueche.md) samt Verfahren oder zu einer eigenen Klage | 10 Jahre zum Jahresende | Überschreiben |
| `billing`: Rechnungen, Mahnungen, Zahlungstexte, beendete Mandate und Mahnsperren im laufenden Vertrag | jeweiliger Eintrag oder sein Ende | 10 Jahre zum Jahresende | Überschreiben |
| `customer`: Kundenmerkmale, Meldungen, Kundenkonto, allgemeine [Anliegen](../betrieb/postfach.md), Schreiben und Codes zum [Portalzugang](../kunden/portalzugang.md) | letzter Vertrag oder Antrag abgelaufen und gelöscht, bei allgemeinen Anliegen auch deren letzter Eintrag | keine eigene, nach einem Anliegen 3 Jahre zum Jahresende | Überschreiben, Konto löschen |
| `security`: Sitzungen, Anmeldeversuche und Codes | Ablauf | 30 Tage | Löschen |
| `backup`: Dateien unter `data/backups/` | Änderungsdatum | 90 Tage | Datei löschen |

Auffälligkeiten zu Schäden löscht der Tageslauf schon nach 180 Tagen, zutreffende ein Jahr nach der Prüfung. Je Tatsache bleibt eine Zählung ohne Bezug zu Schaden oder Person. Beteiligte und [Rückgriffe](../schaden/rueckgriff.md) folgen dem Vertrag.

„Zum Jahresende“ heißt: löschbar ab dem 1. Januar nach Ablauf der vollen Jahre. Offene Beträge und Guthaben, offene [Schäden](../schaden/schadenentscheidung.md), unbeantwortete Anliegen, offene Einsprüche, laufende [Verfahren](../schaden/verfahren.md) dazu, laufende [Klagen gegen den Kunden](../schaden/abwehr-fuer-kunden.md), offene Vorschläge und Verfahren zu [eigenen Klagen](../schaden/eigene-klagen.md), ein offener [Rückgriff](../schaden/rueckgriff.md), ein [Sanktionstreffer](../zahlung/zahlungsverkehr.md#sanktionsprüfung), den niemand ausgeschlossen hat, laufende Verträge und Löschsperren verhindern die Löschung.

Der Versicherungsschein und andere Vertragsunterlagen folgen abweichend vom ersten Entwurf dem Vertragsende. Ein laufender Vertrag braucht sie auch nach zehn Jahren.

## Was überschrieben wird

Name, Anschrift, E-Mail, Geburtsdatum, Kontoinhaber, IBAN, Dokumentinhalte, Dateinamen und Freitexte. Die Inhalte von [Dateien](../betrieb/dateianhaenge.md) und lokal abgelegte [E-Mails](../betrieb/email-hinweise.md) werden entfernt. Kennungen, Zeiträume, Beträge, Alter, Familienstand, Kinderzahl und Entscheidungen bleiben, damit Beiträge nachvollziehbar sind. Benutzernamen reiner Kundenkonten werden überall ersetzt. Pseudonym, Zuweisungen, Ereignisse und Widersprüche aus [Experimenten](../betrieb/experimente.md) werden mit dem Kunden gelöscht, die Auskunft enthält sie als eigenen Abschnitt. [Gesundheitsakten](../schaden/personenschaeden-renten.md#gesundheitsakte) entfernt der Löschlauf samt ihrem Protokoll.

SQLite läuft dabei mit `secure_delete`. Alte Inhalte werden in der Datei mit Nullen überschrieben.

## Auskunft

- Sie entsteht aus dem Personenbezugskatalog, der auch die Löschung steuert. Beide erfassen damit dieselben Tabellen.
- Weggelassen werden Ansprechpartner und Angaben aus Todesfallmeldungen, andere Versicherungsnehmer, Begründungen von Übertragungen, interne Notizen, interne Dateien, Gründe abgeschlossener Anliegen, Bewertungen von [Einsprüchen](../schaden/einspruch-entscheidung.md), Texte der [Auswertung mit KI](../schaden/schadenauswertung.md), [Eingaben der KI, Begründungen der Einordnung und Schreiben in Verfahren](../betrieb/post-mit-ki.md), Notizen, Fristen, Kosten und Reserven von Verfahren, Gründe für eigene Klagen und Geschädigte bei Schäden und Klagen sowie Namen von Beschäftigten. Die IBAN ist maskiert.
- Von weiteren Beteiligten an einem Schaden zeigt die Auskunft nur, was der Kunde selbst gemeldet hat. [Rückgriffe](../schaden/rueckgriff.md) samt Forderungssachen dazu betreffen den Dritten und fehlen.
- Nicht enthalten sind Auffälligkeiten aus dem Vergleich von [Schäden](../schaden/kleine-schaeden.md#auffälligkeiten). Ob sie im Einzelfall mitzuteilen sind, entscheidet die Rolle legal. Eigene Forderungen und Ergebnisse der Regel stehen in der Auskunft.
- Nicht enthalten sind Sanktionsprüfungen und Umsätze, bei denen der Kunde nur als Zahler infrage kam, siehe [Zahlungsverkehr](../zahlung/zahlungsverkehr.md).
- Prüfungen von Vertragsänderungen liegen in einer Tabelle, erscheinen aber je Art als eigener Abschnitt, siehe [Prüfungen](../vertrag/aenderungspruefungen.md).
- **Im Portal** entsteht die Auskunft mit allen Pflichtangaben [ohne Mitarbeitende](../kunden/kundenportal-daten.md). Zurück bleiben nur Texte von Mitarbeitenden, die der Kunde noch nicht kennt (`staff_text` und `FREE_TEXT` im Katalog). Eine Person sieht sie durch.
- **Intern** können Freitexte Dritte nennen. Vor der Herausgabe prüft ein Mensch die Datei.
- Prüfwerte von Codes und Sitzungen fehlen, weil sie den Zugang schützen.

## Umsetzung

- `backend/modules/customers/privacy/`: `inventory.py` (Personenbezugskatalog), `retention.py` (Fristen und Fälligkeit), `measures.py` (Einschränkung, Löschsperre, Ersuchen), `erasure_journal.py` (Läufe und Ergebnisse).
- `backend/database/privacy_store.py` führt Auskunft, Ersuchen und Maßnahmen aus, `backend/jobs/erasure.py` Vorschau und Löschlauf über alle Datenbanken und Sicherungen.
- `backend/database/own_data_store.py` und `privacy/information.py`: Ersuchen und Pflichtangaben im Portal.
- Migration v014 mit `customer_privacy_*` und `erasure_*`. Ein Lauf, seine Einträge, die Entscheidung und jedes Ergebnis sind eigene Zeilen.
- Gelöschte Vertragsstände tragen `erased`. `endorsements.rebuild` übernimmt sie unverändert, damit spätere Änderungen eines anderen Versicherungsnehmers sie nicht neu ableiten.

| Route | Zweck |
| --- | --- |
| `GET /api/internal/customers/{id}/privacy` | Maßnahmen, Ersuchen und Fristen |
| `/api/customer/privacy…` | [Eigene Ersuchen im Portal](../kunden/kundenportal-daten.md#bedienung-und-api) |
| `POST /api/internal/customers/{id}/privacy/disclosure` mit `reason` | Auskunft erstellen und protokollieren |
| `POST /api/internal/customers/{id}/privacy/erasure` mit `reason` | Löschersuchen erfassen |
| `POST /api/internal/customers/{id}/privacy/measures` mit `kind`, `reason` | `restriction` oder `hold` setzen |
| `POST /api/internal/customers/{id}/privacy/measures/lift` mit `kind`, `reason` | Maßnahme aufheben |
| `GET /api/admin/erasure-runs` | Läufe mit Einträgen und Ergebnissen |
| `POST /api/admin/erasure-runs` | Vorschau erstellen |
| `POST /api/admin/erasure-runs/{id}/approve` mit `confirm: true` | Freigeben und ausführen, ein abgebrochener Lauf wird fortgesetzt |
| `POST /api/admin/erasure-runs/{id}/reject` mit `reason` | Vorschau verwerfen |

## Architekturentscheidung

Fristen gelten für alle Sparten und stehen in einer eigenen versionierten Regel, nicht im [Vorgangskatalog](../betrieb/vorgangskatalog.md). Sie folgen aus der Aufbewahrung, nicht aus einem Vorfall eines Vertrags. Braucht eine Sparte andere Fristen, gehört die Regel an die Produktversion.

Jeder Eintrag läuft in einer eigenen Transaktion. Ein Fehler hält die übrigen nicht auf, der Lauf lässt sich danach fortsetzen.

## Grenzen

- Fristen, Texte und Umfang sind Demoannahmen und rechtlich nicht geprüft.
- Sicherungen können gelöschte Daten noch bis zu 90 Tage enthalten. Nach dem Einspielen einer Sicherung ist ein neuer Löschlauf nötig.
- Einen zweiten Admin für die Freigabe verlangt die App nicht.
- Kopien außerhalb des Datenverzeichnisses, etwa heruntergeladene Auskünfte, erfasst der Löschlauf nicht.
- Die Vorschau prüft alle Kunden. Für große Bestände braucht das Zielsystem gespeicherte Fälligkeiten mit Index.
