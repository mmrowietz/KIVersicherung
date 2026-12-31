# Abwehr von Klagen gegen Kunden

Schritt 25, zweiter Teil (Anforderung A14), Umfang nach E18. Verklagt eine geschädigte Person den Kunden, führt der Versicherer das Verfahren für ihn. Die Haftpflichtversicherung stellt von berechtigten Ansprüchen frei und wehrt unberechtigte ab (§ 100 VVG). Baut auf [Schadenentscheidung](schadenentscheidung.md) und [Verfahren](verfahren.md) auf. Die App gibt keine Rechtsberatung und übermittelt nichts an Gerichte.

## Abnahmekriterien

1. Die Abwehr gehört zum Schaden und ist vom Streit mit dem Kunden getrennt. Niemand ist für beides zum selben Schaden zuständig.
2. Eine Abwehr beginnt nur für Teilschäden mit Versicherungsschutz. Der Kunde erhält sofort ein Schreiben mit Zusage der Verteidigung, Kosten und seinen Aufgaben.
3. Fristen, Instanzen, Kosten und Zuständigkeit folgen denselben Regeln wie andere [Verfahren](verfahren.md).
4. Ein Ergebnis mit Zahlungspflicht nennt den Betrag. Umgesetzt wird es als Schadenentscheidung je betroffenem Teilschaden. Die Summe entspricht dem Betrag oder schöpft die Leistungsgrenze aus.
5. Die Zahlung braucht weiter eine zweite Person. Die Akte nennt den letzten Tag der Freistellung (§ 106 VVG).
6. Kosten der Abwehr zählen nicht gegen die Leistungsgrenze (§ 101 Abs. 2 VVG).
7. Solange eine Abwehr läuft, gilt der Schaden nicht als abgeschlossen, und die Daten werden nicht gelöscht. Ein abgelehnter Teilschaden behält eine Reserve.
8. Der Kunde darf den Vertrag während der Abwehr und nach einem rechtskräftigen Urteil kündigen (§ 111 VVG).
9. Kunden sehen Gericht, Stand und Ergebnis, aber weder Notizen noch Fristen, Kosten oder Reserve. Der Name der geschädigten Person fehlt in Portal, Schreiben und Auskunft.

## Ablauf

1. Der Kunde lädt Klage oder Mahnbescheid beim Schaden hoch. Das Portal weist darauf hin, dass Eile nötig ist.
2. Interne Konten nehmen die Klage unter **Schäden** auf: Gericht, Zustellung, geschädigte Person, Forderung und betroffene Teilschäden. Das Schreiben an den Kunden entsteht sofort. Liegt die Forderung über der Leistungsgrenze, nennt es den Unterschied.
3. Fristen, Einträge, Kosten und Zuständigkeit laufen wie bei jedem [Verfahren](verfahren.md).
4. Die zuständige Person trägt Ergebnis und Wirksamkeit ein und setzt um. Daraus entstehen Schadenentscheidung, Reserve und Schreiben gemeinsam oder gar nicht.
5. Die [Zahlung](schadenzahlung.md) an die geschädigte Person schlägt jemand vor, eine zweite Person gibt sie frei.

| Ergebnis | Betrag nötig | Wirksam durch |
| --- | --- | --- |
| `upheld`, `partly_upheld` Anspruch ganz oder teilweise zugesprochen | ja | vorläufige Vollstreckbarkeit, Rechtskraft |
| `acknowledged` Anerkannt | ja | Annahme |
| `settled` Vergleich | nein, ohne Betrag keine Leistung | Annahme |
| `repelled` Anspruch abgewehrt | nein | Rechtskraft, endet ohne Umsetzung |
| `withdrawn`, `dismissed` Zurückgenommen, ohne Entscheidung beendet | nein | sofort beendet |

## Regeln `proceeding-demo-v3`

- **Betrag:** Er enthält Zinsen und bereits Gezahltes, aber keine Verfahrenskosten. Die Leistungen je Teilschaden ergeben zusammen diesen Betrag. Weniger ist nur zulässig, wenn die Leistungsgrenze ausgeschöpft ist. Teilschäden ohne Versicherungsschutz bleiben außen vor.
- **Zuständigkeit:** Rolle `legal`, wenigste laufende Verfahren. Ausgeschlossen ist, wer zu demselben Schaden einen Einspruch oder ein Verfahren mit dem Kunden bearbeitet oder gerade zu irgendeiner Sache [gegen ihn klagt](eigene-klagen.md), und umgekehrt. Findet sich niemand, bleibt die Klage sichtbar offen, und der Tageslauf versucht es erneut.
- **Freistellung:** letzter Tag ist zwei Wochen nach dem Eintritt der Wirksamkeit. Der Hinweis bleibt, bis umgesetzt und gezahlt ist.
- **Reserve:** 3.000 EUR Kosten je Instanz als Demowert. Ein abgelehnter Teilschaden behält daneben die Pauschale aus den [Schadenreserven](schadenreserven.md), solange die Klage läuft.
- **Kündigung:** Das Recht nach einem Schaden besteht während der Abwehr und einen Monat nach ihrem Ende, siehe [Kündigung durch Kunden](../kunden/kundenkuendigung.md).
- **Einschränkung der Verarbeitung:** Aufnahme und Führung der Klage bleiben möglich, denn sie dienen der Verteidigung von Rechtsansprüchen (Art. 18 Abs. 2 DSGVO).

## Schnittstellen

| Route unter `/api/internal/` | Inhalt |
| --- | --- |
| `POST claims/{id}/proceedings` | `body`, `subject`, `received_on`, `claimant`, `positions`, optional `reference`, `claimed_amount` |
| `POST proceedings/{id}/result` | zusätzlich `amount` |
| `POST proceedings/{id}/implementation` | `amounts` mit Teilschaden und Leistung statt `remedy` |

Alle übrigen Routen gelten unverändert. Sie liefern zu einer Abwehr den Schaden (`claim`) statt des Einspruchs (`dispute`). `GET claims` nennt laufende Abwehren unter `defences`. Der Kundenbereich liefert beim Schaden `in_defence` und `proceedings`.

## Daten und Module

Migration v039 erweitert `proceedings` um Schaden, geschädigte Person und Forderung und `proceeding_entries` um den Betrag. Neu ist `proceeding_claim_items` mit den betroffenen Teilschäden. SQLite kann Prüfregeln nicht ändern, deshalb baut die Migration beide Tabellen neu auf und übernimmt alle Zeilen. Sie prüft danach die Verweise und bricht ohne Änderung ab, wenn dabei ein Fehler entstanden ist. Ältere Fehler an anderer Stelle halten sie nicht auf.

- `backend/modules/disputes/proceedings.py`: Regeln, Ergebnisse und Ausschluss bei Interessenkonflikt
- `backend/modules/claims/decisions.py`: Verteilung des Betrags auf die Teilschäden
- `backend/database/proceeding_opening.py`: Zuständigkeit und Aufnahme für beide Arten von Akten
- `backend/database/defence_store.py`, `defence_view.py`: Ablauf und Ansichten der Abwehr
- `backend/modules/documents/defences.py`: Schreiben an den Kunden

Vorgang `claim_defence` im [Vorgangskatalog](../betrieb/vorgangskatalog.md). Tests: `tests/test_abwehr.py`, Pfade in `tests/test_vorgangspfade.py`, Anzeige in `tests/claims.test.mjs`.

## Architekturentscheidungen

- Die Abwehr nutzt dieselben Tabellen und Abläufe wie Verfahren gegen den Versicherer. Fristen und Kosten gibt es dadurch nur einmal. Ein Verfahren gehört entweder zu einem Einspruch oder zu einem Schaden, das sichert die Datenbank.
- Das Ergebnis wird zur normalen Schadenentscheidung. Leistungsgrenze, Reserve und Freigabe durch zwei Personen gelten so ohne Sonderweg.
- Der Zielbetrieb auf einer Serverdatenbank ändert Prüfregeln ohne Neuaufbau. Der Umweg betrifft nur SQLite.

## Grenzen

- Texte, Fristen und Regeln sind nicht juristisch geprüft. Die Kostenreserve ist ein Demowert.
- Das Schreiben an den Kunden entsteht bei Aufnahme und Umsetzung sowie am Ende. Ein bloßes Ergebnis oder ein Rechtsmittel zeigt nur das Portal.
- Nach einer erfolgreichen Abwehr ändert sich eine frühere Schadenentscheidung nicht von selbst. Das prüft eine Person, ebenso eine Rückforderung nach einem geänderten Urteil.
- Die Einschränkung der Verarbeitung sperrt weiterhin die Zahlung. Sie ist vorher aufzuheben.
- Kosten der Verteidigung werden erfasst, aber nicht gezahlt. Sicherheitsleistungen, Kosten über der Leistungsgrenze (§ 101 Abs. 2 VVG), Strafverfahren und Direktansprüche fehlen.
- Vollmachten und beauftragte Kanzleien sind nicht abgebildet.
