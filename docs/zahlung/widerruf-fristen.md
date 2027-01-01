# Widerruf und Stornofristen

Kunden widerrufen einen Antrag oder Vertrag selbst, mit oder ohne Konto. Eingang, Prüfung, Folgen und Erstattung laufen nach Regeln, ohne dass Mitarbeitende eingreifen (Anforderung A5, Entscheidung E20).

## Abnahmekriterien

1. **Vertrag widerrufen** ist auf jeder öffentlichen Seite und im Portal erreichbar. Nach **Widerruf bestätigen** ist die Erklärung mit Datum und Uhrzeit gespeichert und sofort bestätigt, auch wenn die Prüfung danach scheitert.
2. Die öffentliche Antwort ist für bekannte und unbekannte Angaben gleich.
3. Die Frist gilt am letzten Tag noch und am Tag danach nicht mehr. Ohne nachgewiesenen Zugang der Belehrung läuft keine Frist.
4. Wiederholte und gleichzeitige Erklärungen ergeben einen Widerruf und eine Erstattung.
5. Geld geht nur auf das Konto des Mandats oder auf eines, das der angemeldete Kunde nennt. Das öffentliche Formular nimmt kein Konto an.
6. Jede Entscheidung speichert Fristbeginn, Grund und Regelversion. Eine Ablehnung nennt den Grund, den nächsten Kündigungstermin und das Recht auf Prüfung durch einen Menschen.
7. Vor einem Storno prüft das System Vorfrist und Rückdatierung der Produktversion. Abgelehnte Prüfungen bleiben gespeichert.

## Ablauf

```text
Erklärung -> gespeichert und bestätigt -> Name und Nummer passen zusammen? -> Frist
  -> wirksam: Antrag oder Vertrag endet, Beitrag ausgeglichen, Erstattung beauftragt, Schreiben
  -> unwirksam: Schreiben mit Grund, der Vertrag besteht weiter
  -> nicht zugeordnet: 14 Tage lang berichtigbar, der erste Eingang zählt
```

- Vorname, Nachname und Vertrags- oder Antragsnummer müssen gemeinsam passen. Frühere Namen gelten ebenfalls. Beim Berichtigen bleibt der Name oder die Nummer gleich.
- Ein bereits widerrufener Antrag oder Vertrag ergibt das Ergebnis „Bereits widerrufen“, ohne weitere Buchung oder weiteres Schreiben.
- Scheitert die Prüfung technisch, wiederholt sie der [Tageslauf](../betrieb/tageslauf.md) mit dem ersten Eingang.
- Mitarbeitende sehen alle Erklärungen unter **Neuanträge**. Ein Widerruf auf anderem Weg lässt sich dort unter **Widerruf erfassen** eintragen. Es gelten dieselben Regeln.

## Fristregel `phv-termination-demo-v3`

| Lage | Letzter Tag |
| --- | --- |
| Antrag ohne Vertrag | Keine Frist |
| Vertrag, Zugang der Belehrung nicht nachgewiesen | Keine Frist |
| Vertrag, Versicherungsschein mit Belehrung zugegangen | 14 Tage nach Zugang, nicht vor 14 Tagen nach Vertragsschluss, sonst der nächste Werktag |
| Belehrung zugegangen, Unterlagen nicht | 12 Monate und 14 Tage nach Vertragsschluss, mindestens 14 Tage nach der Belehrung |

- Die Tabelle zeigt die Werte der Demotarife. Jedes Produkt darf günstigere festlegen, siehe [gesetzliche Mindestanforderungen](../recht/gesetzliche-mindestfristen.md).
- Vertragsschluss ist der Tag der Policierung. Als Zugang gilt der vierte Tag nach einer erfolgreichen Zustellung im [Dokumentenversand](../betrieb/dokumentenversand.md). Es zählen Kalendertage in Deutschland, siehe [fachlicher-tag.md](../betrieb/fachlicher-tag.md).
- Der Versicherungsschein enthält die Widerrufsbelehrung. `withdrawal_instructions` hält fest, welche Schreiben sie enthalten. Für ältere Verträge fehlt dieser Nachweis, sie bleiben deshalb ohne Frist widerrufbar.
- Die Regel gilt für alle Verträge. Sie ist nie kürzer als die frühere Frist von 14 Tagen ab Antragseingang, eine neue Produktversion war deshalb nicht nötig.
- Ist der Vertrag bereits auf eine andere Person übergegangen, ist ein Widerruf nicht mehr möglich. Eine nur geplante [Übertragung](../kunden/versicherungsnehmerwechsel.md) entfällt, die andere Person erhält ein Schreiben.

## Folgen für Schutz und Beitrag

| Schaden zum Vertrag | Schutz | Beitrag |
| --- | --- | --- |
| Kein versicherter Schaden | Entfällt ab Beginn | Volle Erstattung |
| Versicherter Schaden, noch offen | Bis zum Ende des Eingangstags | Taggenau bis dahin |
| Schaden mit Leistung entschieden | Bis zum Ende des Eingangstags | Taggenau bis dahin, höchstens der Wert der Leistungen |

Hat der Kunde vor dem Antrag dem Beginn vor dem Ende der Widerrufsfrist [zugestimmt](../vertrag/vorvertragliche-unterlagen.md) und der Schutz schon begonnen, bleibt er in jedem Fall bis zum Ende des Eingangstags bestehen. Der Beitrag dafür ist dann ganz geschuldet (§ 9 Abs. 2 VVG). Ohne Zustimmung gilt die Tabelle, die für Kunden günstige Seite von § 9 VVG. Entscheidungen über offene Schäden gleicht der Tageslauf nachträglich aus.

## Erstattung `credit-refund-demo-v2`

1. Der Auftrag entsteht im selben Vorgang wie der Widerruf und ist 30 Tage nach dem Eingang fällig.
2. Besteht ein Mandat des Kunden, gilt dessen Konto. Sonst fragt das Schreiben danach, und der Kunde nennt es im Portal unter **Vertrag widerrufen**.
3. Der nächste Tageslauf zahlt das aktuelle Guthaben aus, ohne zweite Person, aber nur nach der [Sanktionsprüfung](zahlungsverkehr.md#sanktionsprüfung). Nach einem Kontowechsel wartet er sieben Tage. Schadenzahlungen brauchen weiter zwei Personen (E8).
4. Geht später noch eine Zahlung ein, entsteht ein weiterer Auftrag.
5. Endet das Mandat vor der Auszahlung oder ist ein Todesfall gemeldet, wird nicht gezahlt.
6. Dieselbe Regel zahlt auch jedes andere [Guthaben](zahlungsverkehr.md#guthaben) aus.

Der Stand steht im Vertragskonto: Konto fehlt, beauftragt, ausgezahlt oder ohne Auszahlung erledigt.

## Storno

Die Fristen legt das Produkt innerhalb der [gesetzlichen Grenzen](../recht/gesetzliche-mindestfristen.md) fest. In den Demotarifen beträgt die Stornovorfrist 14 Kalendertage zwischen Eingang und gewünschtem Wirksamkeitsdatum. Rückdatierungen um höchstens 30 Kalendertage sind in dieser Demo möglich. Eine Stornierung am Eingangstag erfüllt die Vorfrist nicht. Nach einer Beitragserhöhung gilt stattdessen ein befristetes Sonderkündigungsrecht, siehe [Beitragsanpassung](../vertrag/beitragsanpassung.md). Zulässige Begründungen stehen in [beendigungsgruende.md](../vertrag/beendigungsgruende.md).

## Daten

| Tabelle | Inhalt |
| --- | --- |
| `withdrawal_declarations` | Erklärung mit Weg, Angaben, Bestätigungstext und Eingangszeit |
| `withdrawal_supplements` | Berichtigter Name oder berichtigte Nummer |
| `withdrawal_results` | Zuordnung und Ergebnis je Prüfung |
| `withdrawal_decisions` | Eingang, Vertragsschluss, Zugang, letzter Tag und Ende des Schutzes je Entscheidung |
| `withdrawal_instructions` | Schreiben mit Widerrufsbelehrung |
| `refund_orders`, `refund_accounts`, `refund_results` | Erstattung, Konto und Ergebnis |

[`change_reviews`](../vertrag/aenderungspruefungen.md) enthält weiter jede Prüfung mit Grund und Regelversion. Ein wirksamer Widerruf nimmt spätere Vertragsänderungen und Stornos in der neuen technischen Sicht zurück, frühere Sichten bleiben abrufbar. Fachliche Angaben sind nach dem Speichern unveränderlich. Angaben zur Person ersetzt nur der [Löschlauf](../recht/auskunft-loeschung.md).

## API

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| POST | `/api/public/withdrawals` | `first_name`, `last_name`, `contract_number`, `email` |
| POST | `/api/public/withdrawals/{vorgang}/supplement` | `first_name`, `last_name`, `contract_number` |
| GET, POST | `/api/customer/policies/{id}/withdrawal` | Frist und Stand, Widerruf mit leerem Objekt `{}` |
| POST | `/api/customer/policies/{id}/refund-account` | `account_holder`, `iban` |
| GET | `/api/internal/withdrawals` | Neueste Erklärungen mit Ergebnis |
| GET | `/api/internal/policies/{id}/withdrawal` | Frist, Entscheidung und Erstattung |
| POST | `/api/internal/applications/{id}/revoke` | `reason` |
| GET | `/api/internal/applications/{id}/terminations` | Historie der Fristprüfungen |
| POST | `/api/internal/policies/{id}/cancel` | `effective_at`, `reason` |
| GET | `/api/internal/products/versions` | Produktversionen mit Fristen |

## Übergangslösungen

| Heute | Zielsystem | Auslöser | Schnittstelle | Datenmigration | Abnahme |
| --- | --- | --- | --- | --- | --- |
| Bestätigung auf der Seite zum Speichern, keine E-Mail | E-Mail-Dienst, siehe [E-Mail-Hinweise](../betrieb/email-hinweise.md#übergangslösung) | Öffentlicher Betrieb | `confirmation` und `email` der Erklärung | Keine, frühere Bestätigungen bleiben gespeichert | Die E-Mail enthält denselben Text, ein Versandfehler ändert den Eingang nicht |
| Auszahlung nur gebucht | Zahlungsdienst der Bank, siehe [Zahlungsverkehr](zahlungsverkehr.md#übergangslösungen) | Betrieb mit echten Zahlungen | `payment_orders` | Offene Aufträge übergeben, erledigte bleiben | Je Auftrag eine Überweisung, auch nach einem Abbruch |

## Grenzen

- Die Regeln stammen aus den gespeicherten Gesetzestexten (§§ 8, 9 VVG, §§ 355, 356a BGB) in der Lesart von Claude. **Sie sind nicht juristisch geprüft.**
- Nach dem Gesetz genügt das rechtzeitige Absenden. Ein Brief zählt hier aber ab dem Tag, an dem er erfasst wird.
- Wer Name und Vertragsnummer eines anderen kennt, kann dessen Vertrag widerrufen. Das Schreiben an die gespeicherte Anschrift weist darauf hin. Dagegen ist ein [Einspruch](../schaden/einsprueche.md) als Beschwerde möglich. Eine eigene Abhilfe, die den Vertrag wieder in Kraft setzt, gibt es noch nicht.
- Das öffentliche Formular begrenzt die Zahl der Anfragen noch nicht (Schritt 19). Es darf vorher nicht öffentlich erreichbar sein.
- Ohne Mandat bleibt eine Erstattung beim Stand „Konto fehlt“, bis der Kunde seinen [Zugang einrichtet](../kunden/portalzugang.md) und ein Konto nennt.
