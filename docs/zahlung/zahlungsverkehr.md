# Zahlungsverkehr und Sanktionsprüfung

Schritt 51 des [Umbaus](../plaene/automatisierungsumbau.md), Grundlage sind die Gutachten B12, B18 und N11. Es ist keine Bank angebunden und es fließt kein Geld. Kontoauszüge und Sanktionslisten sind erfunden. Die Anbindung einer Bank braucht einen eigenen Beschluss.

## Grundsätze

- **Eindeutig oder fragen:** Eine Regel bucht nur, was sich eindeutig zuordnen lässt. Alles andere klärt eine Person, und solange leidet kein Kunde darunter.
- **Keine Zahlung ohne Prüfung:** Jede ausgehende Zahlung braucht einen Zahlungsauftrag, und jeder Zahlungsauftrag eine Prüfung gegen die neueste Sanktionsliste. Das sichert auch die Datenbank ab.

## Akzeptanzkriterien

1. Derselbe Auszug, doppelt eingelesen, bucht nichts doppelt. Das gilt auch für denselben Umsatz in einem anderen Auszug und für eine schon von Hand gebuchte Zahlung.
2. Ein Auszug mit falschem Konto, falscher Währung, falscher Summe oder unvollständigen Umsätzen wird ganz abgelehnt. Es bleibt nichts halb gebucht.
3. Nennt der Zahler eine Rechnung, einen Vertrag oder einen Schaden, gilt das. Sonst bucht die Regel nur bei bekanntem Konto und genau einer offenen Forderung in dieser Höhe.
4. Einen unklaren Eingang bucht die Regel nicht. Kommt nur ein Kunde als Zahler infrage, fragt sie ihn, ohne Betrag und Absender zu nennen.
5. Solange ein Eingang unklar ist, wird kein möglicher Zahler gemahnt und keinem wegen Zahlungsverzugs gekündigt. Nicht ausgewertete Umsätze halten alle Mahnungen an.
6. Eine Rücklastschrift hebt genau die ursprüngliche Buchung auf. Der Kunde erfährt davon.
7. Rückzahlungen zu einem Schaden mindern die Rückforderung, höchstens bis zu ihrer Höhe.
8. Jedes Guthaben folgt derselben Regel: nach Vertragsende sofort, sonst nach 30 Tagen ohne Bewegung, nur auf ein bekanntes Konto. Nach einem Todesfall oder Kontowechsel wartet die Auszahlung.
9. Ohne aktuelle Prüfung verlässt keine Zahlung das System: weder Beitragsguthaben noch Schadenzahlung noch Rücküberweisung.
10. Ein möglicher Treffer hält jede Zahlung an diese Person an und steht am selben Tag im Arbeitskorb. Nur eine Person mit der Rolle `legal` bestätigt ihn oder schließt ihn aus, mit Begründung.
11. Ein ausgeschlossener Treffer kommt bei gleichen Angaben nicht wieder. Ändern sich die Angaben der Person oder des Listeneintrags, wird neu geprüft.
12. Jede neue Liste und jeder neue Kunde werden im nächsten Tageslauf geprüft.
13. Kommt eine Auszahlung zurück, steht das Guthaben wieder auf dem Konto und geht nicht erneut an dasselbe Konto.
14. Täglich vergleicht eine Regel Bank und Buchung. Jede Abweichung ist im Arbeitskorb sichtbar.
15. Eine IBAN verlässt die Abrechnung nur maskiert. Kunden sehen weder Umsätze anderer noch Treffer.

## Zuordnung von Umsätzen

Regel `bank-matching-demo-v1`, Vorgaben in B12. Die erste passende Zeile gilt.

| Umsatz | Ergebnis |
| --- | --- |
| Eingang mit der Nummer eines Zahlungsauftrags | Die Auszahlung kam zurück: Das Guthaben steht wieder auf dem Konto. Bei Schadenzahlungen und Rücküberweisungen klärt eine Person |
| Eingang nennt genau einen Schaden | Rückzahlung, wenn genau ein Teilschaden eine Rückforderung in dieser Höhe hat |
| Eingang nennt genau eine Rechnung oder einen Vertrag | Gebucht, auch als Teil- oder Überzahlung |
| Eingang von einem bekannten Konto | Gebucht, wenn genau eine offene Forderung diese Höhe hat |
| Rücklastschrift | Hebt den Eingang mit derselben Kennung auf, sonst den einzigen passenden zum Mandat oder Vertrag |
| Abbuchung mit der Nummer eines Zahlungsauftrags | Auszahlung bestätigt |
| Alles andere | Eine Person klärt |

- Nennt ein bekannter Zahler die Rechnung eines anderen und passt der Betrag nicht, ist vermutlich die Nummer falsch. Eine Person klärt.
- Gibt es in den fünf Tagen davor oder danach eine gleich hohe Handbuchung, verbindet die Regel beide und bucht nicht noch einmal.
- Ein Name allein bucht nie. Er macht einen Kunden nur zum möglichen Zahler.

### Unklare Umsätze

Mögliche Zahler sind Kunden, auf die Nummer, Konto, Name oder Betrag hinweisen. Sie werden nicht gemahnt, und ihr Vertrag wird nicht wegen Verzugs gekündigt, bis der Umsatz geklärt ist. Weist mehr als der Betrag auf genau einen Kunden hin, erhält er eine Frage im [Postfach](../betrieb/postfach.md). Kommen mehrere infrage, wird niemand gefragt, denn die Frage verriete die Zahlung eines anderen.

Unter **Interne Steuerung, Zahlungsverkehr** ordnet eine Person den Umsatz einer Rechnung, einem Vertrag oder einem Schaden zu, überweist ihn zurück oder erklärt ihn, etwa eine Gebühr der Bank. Jede Entscheidung braucht eine Begründung.

## Guthaben

Regel `credit-refund-demo-v2`, Vorgaben in B18. Der Tageslauf `withdrawal-refunds` zahlt jedes Guthaben aus.

| Anlass | Auszahlung |
| --- | --- |
| Widerruf | Spätestens 30 Tage nach dem Eingang, siehe [Widerruf](widerruf-fristen.md) |
| Ende des Vertrags oder Wechsel des Versicherungsnehmers | Nächster Tageslauf |
| Überzahlung im laufenden Vertrag | Nach 30 Tagen ohne Rechnung oder Buchung |

- Gezahlt wird auf das Konto des Mandats oder auf eines, das der Kunde im Portal unter **Guthaben** nennt. Ohne Konto fragt ein Schreiben danach.
- Nennt ein Kunde ein anderes Konto als bisher, wartet die Auszahlung sieben Tage. So kann ein fremder Zugriff auf das Portal kein Geld umleiten.
- Nach einer [Todesfallmeldung](../kunden/todesfall.md) wartet die Auszahlung, bis eine Person die Berechtigten geklärt hat.
- Auf ein Konto, von dem eine Auszahlung zurückkam, wird nicht erneut gezahlt.

## Sanktionsprüfung

Regel `sanktionsabgleich-demo-v1`, Vorgaben in N11.

- **Wann:** vor jedem Zahlungsauftrag, bei jeder neuen Liste und im Tageslauf für neue oder geänderte Kunden.
- **Wer:** der Empfänger, ein abweichender Kontoinhaber und bei Schadenzahlungen immer auch der Kunde.
- **Wie:** Alle Teile des kürzeren Namens müssen im längeren vorkommen, mindestens zwei. Reihenfolge, Umlaute, Rechtsform, abgekürzte Vornamen und ein Tippfehler je längerem Namensteil ändern nichts. Ein anderes Geburtsdatum wird angezeigt, schließt aber nichts aus.
- **Liste:** Der letzte Abruf muss von heute sein. Scheitert er, wird nichts ausgezahlt.
- **Treffer:** Er hält alle Zahlungen an diese Person an und steht am selben Tag im [Arbeitskorb](../betrieb/arbeitskorb.md). Eine Person mit der Rolle `legal` schließt ihn aus oder bestätigt ihn. Ein bestätigter Treffer ist der Deutschen Bundesbank zu melden. Die App hält die Meldung fest, sendet sie aber nicht.
- **Stillschweigen:** Weder das Portal noch eine Auskunft nennt einen Treffer. Ob und wann Betroffene davon erfahren, klärt die Rolle `legal` im Einzelfall.

## Täglicher Abgleich

Regel `bank-abgleich-demo-v1`. Der Tageslauf `bank-statements` meldet:

| Abweichung | Ab wann |
| --- | --- |
| Auszahlung fehlt im Auszug | 3 Arbeitstage nach dem Auftrag |
| Von Hand gebuchter Eingang fehlt im Auszug | 7 Tage nach dem Eingang |
| Auszüge schließen nicht aneinander an | Sofort |
| Zugeordnete Buchung wurde von Hand aufgehoben | Sofort |

Eine Abweichung verschwindet, wenn sie behoben ist oder eine Person sie mit Begründung erklärt.

## Beteiligung von Menschen

| Aufgabe | Grund |
| --- | --- |
| Treffer klären | Ein Namensvergleich erkennt nicht, ob es dieselbe Person ist. Zahlungen an gelistete Personen sind verboten (§ 18 AWG), eine falsche Sperre trifft einen Unbeteiligten erheblich (Art. 22 DSGVO) |
| Unklare Umsätze klären | Keine Vorschrift verlangt es. Die Regel hat keine sichere Grundlage, und eine falsche Buchung schadet zwei Kunden |
| Abweichungen erklären | § 29 VAG verlangt wirksame Kontrollen. Der Vergleich prüft die automatischen Buchungen, sein Ergebnis muss jemand ansehen |

## Umsetzung

- `backend/modules/bank/` liest Auszüge, ordnet zu, führt Aufträge und vergleicht. `backend/modules/sanctions/` liest Listen, vergleicht Namen und führt das Protokoll.
- Abläufe stehen in `bank_store.py`, `payout_store.py` und `sanctions_store.py` unter `backend/database/`. Nur `payout_store.py` legt Zahlungsaufträge an.
- Migration v055 legt 15 Tabellen an: `bank_statements`, `bank_entries`, `bank_reviews`, `bank_candidates`, `bank_assignments`, `bank_reconciliations`, `bank_clearances`, `payment_orders` und sieben mit `sanctions_` am Anfang. Einträge lassen sich nicht ändern oder löschen, nur persönliche Angaben überschreibt das [Löschkonzept](../recht/auskunft-loeschung.md).
- Trigger verhindern einen Auftrag ohne aktuelle, freie Prüfung und eine Auszahlung oder Freigabe ohne Auftrag.

| Methode | Pfad | Felder |
| --- | --- | --- |
| GET | `/api/internal/bank` | Umsätze, Aufträge, Abweichungen und Treffer |
| POST | `/api/internal/bank/statements` | Datei als Inhalt der Anfrage |
| POST | `/api/internal/bank/entries/{id}/assignment` | `number`, `reason` |
| POST | `/api/internal/bank/entries/{id}/return` | `reason` |
| POST | `/api/internal/bank/entries/{id}/explanation` | `reason` |
| POST | `/api/internal/bank/deviations` | `kind`, `subject`, `reason` |
| POST | `/api/internal/sanctions/hits/{id}/decision` | `outcome` (`confirmed` oder `excluded`), `reason`, Rolle `legal` |
| POST | `/api/internal/sanctions/hits/{id}/report` | `submitted_on`, Rolle `legal` |

## Ausprobieren

Der Befehl schreibt einen erfundenen Auszug zu den offenen Rechnungen der lokalen Datenbank. Die Datei lässt sich unter **Zahlungsverkehr** einlesen.

```bash
python3 -m backend.jobs.bank_sample auszug.xml
```

`KIV_SANCTIONS_LIST` nennt den Pfad einer anderen Liste im selben Aufbau. Ohne Angabe gilt die erfundene Liste in `backend/modules/sanctions/erfundene_liste.xml`.

### Bestehende Installationen

Nach dem Update zahlt das System zunächst nichts aus. Die Rolle `legal` gibt unter [Automatische Abläufe](../betrieb/aufsicht-automatik.md) zuerst die geänderten Gutachten und danach diese Abläufe frei:

- Kontoauszüge zuordnen
- Namen mit Sanktionslisten vergleichen
- Guthaben auszahlen und Arbeitskorb, weil sich ihre Regeln geändert haben

Bis dahin lehnt das System auch Freigaben von Schadenzahlungen ab.

## Übergangslösungen

| Heute | Zielsystem | Auslöser | Schnittstelle | Datenmigration | Abnahme |
| --- | --- | --- | --- | --- | --- |
| Auszug als Datei, erfundenes Konto | Abruf bei der Bank, etwa über EBICS | Eigener Beschluss zur Bankanbindung | `bank_store.import_statement()` | Keine, erfundene Auszüge bleiben in der Testumgebung | Kriterien 1 und 2 mit Testauszügen der Bank |
| Auftrag nur gespeichert | Überweisung an die Bank (`pain.001`) mit Freigabe nach den Vorgaben der Bank | Wie oben | `payment_orders`, Nummer als Ende-zu-Ende-Kennung | Offene Aufträge einmal übergeben | Je Auftrag genau eine Überweisung, auch nach einem Abbruch |
| Erfundene Sanktionsliste | Täglicher Abruf der konsolidierten Liste der EU | Erste echte Zahlung | `sanctions_store._read()` | Neue Liste löst die Prüfung aller Kunden aus | Anzahl der Einträge stimmt mit der Quelle überein, ein gescheiterter Abruf hält Zahlungen an |

## Grenzen

- Die Regeln folgen den Gutachten in der Lesart von Claude. **Sie sind nicht juristisch geprüft.**
- Zu Empfängern von Schadenzahlungen ist kein Konto gespeichert. Ihr Auftrag nennt keine IBAN, und der Abgleich wartet nicht auf seine Bestätigung.
- Nennt ein Eingang mehrere Rechnungen, teilt die Regel ihn nicht auf. Sammelbuchungen und Fremdwährungen lehnt sie ab.
- Neue Kunden werden erst im nächsten Tageslauf geprüft, vor einer Zahlung aber immer.
- Rechtlich offen ist, wie lange Umsätze ohne Kunden gespeichert bleiben und wann eine Auskunft einen Treffer nennen darf.
