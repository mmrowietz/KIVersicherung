# Abschluss, Portalzugang und Widerruf ohne Mitarbeitende (Plan, umgesetzt)

**Stand 25. Dezember 2026: [Widerruf](../zahlung/widerruf-fristen.md), [Rücknahme der eigenen Kündigung](../kunden/kundenkuendigung.md), [Abschluss](automatischer-abschluss.md), [Unterlagen vor dem Antrag](vorvertragliche-unterlagen.md) und [Portalzugang](../kunden/portalzugang.md) sind umgesetzt.** Dieser Plan bleibt als Herleitung erhalten, es gelten die verlinkten Beschreibungen. Vorgabe vom selben Tag: Abschluss, Portalzugang und Widerrufe laufen automatisch nach Regeln, ohne dass Mitarbeitende eingreifen. Anforderungen A1, A2 und A5 im [Abgleich](../betrieb/anforderungsabgleich.md), Schritte 20 und 21 im [Umsetzungsplan](../plaene/umsetzungsplan.md#block-h-kundenkontakt-und-streitfälle), Entscheidungen E19 und E20.

## Grundsätze

1. Jeder Fall endet durch eine Regel. Es gibt keinen Zustand, der auf Mitarbeitende wartet, auch nicht bei unklarer Identität.
2. Regeln sind versioniert und gehören zur Produktversion, soweit sie das Produkt betreffen. Jede Entscheidung speichert Regel, Version, Eingaben, Ergebnis und Grund.
3. Fehlt eine Angabe, fragt das System den Kunden, nicht die Sachbearbeitung. Nach einer Frist greift eine festgelegte Folge.
4. Antworten verraten nie, ob jemand bereits Kunde ist oder ein Vertrag existiert.
5. Technische Fehler ändern nichts am Bestand. Der Tageslauf wiederholt den Vorgang. Bleibt er erfolglos, wird das als Betriebsstörung gemeldet. Die Technik behebt die Ursache, entscheidet aber nicht über den Fall.
6. **Ausnahme auf Verlangen des Kunden:** Bei ausschließlich automatisierten Entscheidungen mit rechtlicher Wirkung verlangt Art. 22 Abs. 3 DSGVO in den dort genannten Fällen, dass Betroffene das Eingreifen einer Person verlangen und die Entscheidung anfechten können. Eine Ablehnung nennt deshalb diesen Weg. Er führt in den [Einspruch](../schaden/einsprueche-rechtsstreitigkeiten.md).

## Wo heute jemand eingreifen muss

| Stelle | Heute | Künftig |
| --- | --- | --- |
| Policierung (`contract_issue`) | Niemand (umgesetzt) | Direkt nach der Annahme |
| Unklare Identität (`identity_review`) | Niemand (umgesetzt) | Nachweis durch den Kunden, sonst feste Folge |
| Kundenkonto | Niemand (umgesetzt) | Einladung mit der Police, Kunde wählt sein Passwort |
| Vergessenes Passwort | Niemand (umgesetzt) | Neuer Code an die gespeicherte Anschrift |
| Antrags- und Vertragswiderruf | Niemand (umgesetzt) | Öffentliche Widerrufsfunktion |
| Rücknahme der eigenen Kündigung | Niemand (umgesetzt) | Schaltfläche im Portal |
| Erstattung nach Widerruf | Niemand (umgesetzt) | Automatischer Auszahlungsauftrag |

## Abschluss

Umgesetzt. Die geltenden Regeln stehen unter [automatischer Abschluss](automatischer-abschluss.md) und [Unterlagen vor dem Antrag](vorvertragliche-unterlagen.md), dieser Abschnitt ist der Entwurf dazu.

```text
Antrag -> Pflichtangaben und Zustimmungen -> Identität -> Annahmeregeln und Vertragsgrenze
  -> angenommen: Vertrag, Police, Rechnung, Einladung in einem Vorgang
  -> abgelehnt: Schreiben mit Grund und Recht auf Prüfung durch einen Menschen
```

| Ergebnis der Suche nach Bestandskunden | Regel |
| --- | --- |
| Kein Treffer | Neuer Kunde (wie heute) |
| Eindeutiger Volltreffer | Zuordnung zum Kunden (wie heute) |
| Teiltreffer, mehrere Treffer, abweichendes Geburtsdatum | Der Antragsteller kann nachweisen, dass er bereits Kunde ist: Anmeldung im Portal oder Code an die **gespeicherte** Anschrift. Bei Erfolg Zuordnung |
| Dasselbe, aber ohne Nachweis innerhalb von 14 Tagen | Eigener neuer Kunde. Keine Zuordnung auf Verdacht |
| Alle Angaben entsprechen einem früheren Kundenstand | Nur mit Nachweis. Ohne Nachweis endet der Antrag, weil die Angaben veraltet sind |

- Die Frage „Sind Sie bereits Kunde?“ und die Bestätigungsseite sind für alle gleich. So lässt sich kein Bestand abfragen.
- Möchte jemand nicht warten, kann er die Frage mit Nein beantworten. Dann gilt bei Teiltreffern sofort die Regel ohne Nachweis.
- Möglicherweise doppelte Kunden werden markiert. Weist sich der Kunde später im Portal nach, führt eine Regel beide Datensätze zusammen, sofern sich keine Verträge überschneiden.
- **Restrisiko:** Wer bewusst andere Angaben macht, umgeht die Grenze von einem Vertrag je Kunde. Das ist auch heute möglich. Mehrere Verträge für denselben Schaden sind bei der Schadenprüfung zu beachten.
- Der Versicherungsbeginn darf zum Zeitpunkt der Policierung nicht in der Vergangenheit liegen. Verzögert der Nachweis den Abschluss, beginnt der Schutz am nächsten Tag, und der Kunde erhält den neuen Beginn vor der Annahme zur Bestätigung.
- Vor dem Antrag erhält der Kunde Bedingungen, Pflichtinformationen und Widerrufsbelehrung. Er stimmt gesondert zu, wenn der Schutz vor Ende der Widerrufsfrist beginnt (§ 9 Abs. 2 VVG).
- Offene Altanträge werden beim Wechsel nicht still zu Verträgen. Antragsteller erhalten eine Nachricht und bestätigen den Beginn, sonst endet der Antrag nach 14 Tagen.

## Portalzugang

Umgesetzt, siehe [Portalzugang](../kunden/portalzugang.md).

1. Mit der Police entsteht eine Einladung. Hat der Kunde bereits ein Konto, entfällt sie.
2. Ein Schreiben enthält einen einmaligen Code, gültig 30 Tage. Gespeichert wird nur sein Hashwert. Lokal landet das Schreiben in der simulierten Postablage und ist weder im Portal noch in der internen Steuerung lesbar.
3. Unter **Zugang einrichten** gibt der Kunde Vertragsnummer und Code ein und wählt Benutzername und Passwort. Erst danach sieht er Daten.
4. Fünf Fehlversuche sperren den Code. Ein neuer Code ersetzt den alten und geht immer an die gespeicherte Anschrift, höchstens dreimal in 30 Tagen. Die Rückmeldung ist bei falschen Angaben dieselbe.
5. Derselbe Weg gilt bei vergessenem Passwort. Alle Sitzungen enden dabei.
6. Nach einer kürzlichen Anschriftenänderung geht zusätzlich ein Hinweis an die bisherige Anschrift.
7. Bei Todesfall, Einschränkung der Verarbeitung oder Löschung entsteht kein Zugang.

Die E-Mail-Adresse aus dem Antrag ist ungeprüft und eignet sich deshalb zunächst nicht für den Code. Eine bestätigte Adresse könnte die Post ersetzen. Eine Bestätigung gibt es noch nicht.

## Widerruf von Antrag und Vertrag

Umgesetzt. Die geltenden Regeln, Tabellen und Grenzen stehen unter [Widerruf](../zahlung/widerruf-fristen.md). Dieser Abschnitt ist der ursprüngliche Plan.

1. **Vertrag widerrufen** steht auf der öffentlichen Seite und im Portal. Ohne Anmeldung genügen Name, Antrags- oder Vertragsnummer und ein Weg für die Bestätigung, wie es § 356a BGB vorsieht. Eine Begründung ist nicht nötig.
2. Nach **Widerruf bestätigen** wird die Erklärung mit Datum und Uhrzeit gespeichert. Die Eingangsbestätigung entsteht sofort, auch wenn die Prüfung später scheitert.
3. Die Regel entscheidet:

| Prüfung | Folge |
| --- | --- |
| Antrag noch kein Vertrag | Antrag endet |
| Vertrag gefunden, Frist läuft | Vertrag wird widerrufen |
| Zugang von Police, Bedingungen oder Belehrung nicht nachweisbar | Die Frist hat nicht begonnen, der Widerruf gilt. Höchstdauer nach § 8 Abs. 4 VVG |
| Frist abgelaufen | Schreiben mit Grund und dem nächstmöglichen Kündigungstermin. Eine Kündigung entsteht nur, wenn der Kunde sie auslöst |
| Angaben passen zu keinem Vertrag | Neutrale Antwort mit Bitte um die Nummer. Die ergänzte Erklärung behält den ersten Eingangstag |
| Bereits widerrufen | Bestätigung des früheren Widerrufs, keine zweite Buchung |

4. Name und Nummer müssen zusammenpassen. Zusätzlich geht eine Bestätigung an die gespeicherte Anschrift. Hat ein Fremder widerrufen, kann der Kunde das über den Einspruch rückgängig machen.
5. Die Erstattung folgt § 9 VVG: Beitrag für die Zeit nach dem Widerruf, bei fehlendem Hinweis oder fehlender Zustimmung mehr. Bereits erbrachte Leistungen berücksichtigt dieselbe Regel.
6. Der Auszahlungsauftrag entsteht im selben Vorgang und ist innerhalb von 30 Tagen fällig. Geld geht nur auf das Konto des bestehenden Mandats oder auf ein im angemeldeten Portal genanntes Konto, nie auf ein Konto aus dem öffentlichen Formular. Fehlt ein Konto, fragt ein Schreiben danach. Lokal ist die Auszahlung simuliert.

## Rücknahme der eigenen Kündigung

Umgesetzt, siehe [Kündigung nach einem Schaden und Rücknahme](../kunden/kundenkuendigung.md).

- Das Portal zeigt **Kündigung zurücknehmen** bis zum Tag vor dem Vertragsende.
- Der Vertrag läuft unverändert weiter, der Beitrag wird ausgeglichen und eine Bestätigung geht hinaus.
- Eine Rücknahme gegen den Willen des Versicherers ist rechtlich nicht selbstverständlich. Die Regel hält deshalb fest, dass er vorab zustimmt.
- Ausgeschlossen bei Kündigung durch den Versicherer, nach Todesfall und wenn für die Zeit danach bereits ein anderer Vertrag besteht.

## Daten und Vorgänge

| Tabelle | Inhalt |
| --- | --- |
| `application_inquiries` und weitere (umgesetzt) | Angeforderter Nachweis, Art, Frist, Ergebnis |
| `application_information`, `application_consents` (umgesetzt) | Übergebene Unterlagen mit Version, Zustimmungen, Zeitpunkt |
| `portal_invitation_orders`, `portal_invitation_results`, `portal_letters` (umgesetzt) | Auftrag, Ergebnis, Schreiben ohne Code |
| `portal_codes`, `portal_code_attempts` (umgesetzt, in `auth.db`) | Hashwert, Gültigkeit, Fehlversuche, Einlösung oder Ersatz |
| `withdrawal_declarations` und weitere (umgesetzt) | Wortlaut, Angaben, Eingang mit Uhrzeit, Ergebnis der Regel |
| entfällt | Den Zugang belegt der vorhandene Versand, die Belehrung `withdrawal_instructions` |
| `refund_orders`, `refund_accounts`, `refund_results` (umgesetzt) | Betrag, Grund, Fälligkeit, Zielkonto, Ergebnis |

| Vorgang | Änderung |
| --- | --- |
| `contract_issue`, `application_withdrawal`, `cancellation_withdrawal` | Auslöser wird die Regel oder der Kunde |
| `identity_proof_request`, `identity_proof_result`, `identity_proof_expiry` | neu |
| `application_information`, `portal_invitation`, `portal_code_request`, `portal_activation`, `portal_code_expiry`, `portal_contract_link` | neu, umgesetzt |
| `withdrawal_declaration`, `withdrawal_supplement`, `withdrawal_check`, `refund_order`, `refund_account`, `refund_payout` | neu, umgesetzt |

`auth.db` und Vertragsbestand sind getrennte Datenbanken. Die Police schreibt nur den Auftrag zur Einladung. Ein wiederholbarer Schritt legt sie an, damit ein Ausfall weder Police noch Zugang verliert.

Mitarbeitende sehen alle Vorgänge und Gründe. Die Vorgänge für Einzelfälle, etwa Zusammenführung oder Berichtigung des Geburtsdatums, bleiben bestehen, sind für den Ablauf aber nicht mehr nötig.

## Abnahme

1. Ein Test spielt jede Zeile der drei Regeltabellen durch. Kein Antrag und kein Widerruf bleibt in einem Zustand, der auf Mitarbeitende wartet.
2. Antrag, Vertrag, Police, Rechnung und Auftrag zur Einladung entstehen gemeinsam oder gar nicht. Gleichzeitige und wiederholte Anfragen ergeben einen Vertrag, eine Einladung und eine Erstattung.
3. Bekannte und unbekannte Personen erhalten bei Antrag, Zugang und Widerruf dieselbe Antwort.
4. Ein Code funktioniert einmal, nur bis zum Ablauf und nur für seinen Vertrag. Er steht in keiner Datenbank, keinem Protokoll und keinem Dokument im Klartext.
5. Fristen sind an den Grenztagen geprüft: letzter Tag, Tag danach, fehlender Zugangsnachweis und Höchstdauer.
6. Die Erstattung stimmt für Widerruf vor Beginn, nach Beginn, ohne Hinweis, ohne Zustimmung und nach einer Schadenleistung.
7. Aus dem öffentlichen Formular lässt sich kein Auszahlungskonto setzen.
8. Jede Entscheidung nennt Regel, Version und Grund. Jede Ablehnung nennt das Recht auf Prüfung durch einen Menschen.

## Grenzen

- Fristen und Rechtsfolgen stammen aus den gespeicherten Gesetzestexten in der Lesart von Claude. Vor echtem Betrieb ist eine juristische Prüfung nötig, besonders zu Art. 22 DSGVO, Zugangsnachweis und Erstattung.
- Vor dem öffentlichen Betrieb braucht das Formular eine Begrenzung der Anfragen (Schritt 19).
