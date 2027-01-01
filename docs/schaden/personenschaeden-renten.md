# Personenschäden, Großschäden, Renten und Sachverständige

Schritt 80 im [Plan der Pflichtprozesse](../plaene/pflichtprozesse-plan.md#80-personenschäden-renten-und-großschäden). Rechtlicher Hintergrund: Gutachten N8, N9, B42 und B43. Regeln `grossschaden-demo-v1`, `rente-demo-v1`, `gesundheitsakte-demo-v1` und `sachverstaendige-demo-v1`. Alle Gutachten sind von einer KI geschrieben und nicht juristisch geprüft.

Mitarbeitende arbeiten auf der Seite „Große Schäden“ (`/intern#/injuries`). Jeder Schaden führt von dort und aus der Schadenakte zu seiner eigenen Seite.

## Abnahmekriterien

1. Gesundheitsdaten liegen in einer eigenen Datenbank. Lesen kann sie nur, wer allgemein zugelassen und für diesen Schaden zuständig ist.
2. Jeder Zugriff wird gespeichert, auch ein abgewiesener.
3. Unterlagen von Ärzten und Krankenhäusern nimmt die App nur mit einer gültigen Einwilligung für diese Stelle an.
4. Steigt die Leistung eines Schadens über 50.000 Euro, entscheiden vorher zwei Personen der Geschäftsleitung. Das gilt für Entscheidungen, Abschläge, Renten und Zahlungen.
5. Eine Rente beginnt erst nach Festsetzung durch eine Person, bestätigter Rückstellung und Freigabe durch eine weitere Person.
6. Fällige Raten zahlt ein Tageslauf nach der Sanktionsprüfung. Jede Rate entsteht genau einmal.
7. Spätestens nach zwölf Monaten prüft eine Person die Rente. Ohne Prüfung zahlt die App weiter und meldet die Frist im Arbeitskorb. Kürzen und beenden kann nur eine Person, freigeben eine zweite.
8. Sachverständige erhalten nur eine feste Liste von Angaben. Die App speichert den Auftrag genau so, wie er hinausgeht.
9. Über einen Personenschaden entscheidet nie eine Regel.

## Wo eine Person nötig ist

| Aufgabe | Wer | Vorschrift |
| --- | --- | --- |
| Personen für Gesundheitsakten zulassen | Rolle `management`, nie für sich selbst | Art. 9, 32 DSGVO; § 22 BDSG |
| Angaben, Einwilligungen und Unterlagen prüfen | Zugelassene Zuständige | § 213 VVG; § 22 BDSG |
| Leistung über 50.000 Euro | Zwei Personen mit Rolle `management` | § 23 VAG, Grenze selbst festgelegt (E67) |
| Rente festsetzen, ändern, beenden, prüfen | Rolle `internal` | § 843 BGB; Art. 22 DSGVO |
| Rückstellung bestätigen | Bestellte Person für die [Versicherungsmathematik](../betrieb/schluesselfunktionen.md) | § 162 VAG; § 341g Abs. 5 HGB |
| Rente freigeben | Weitere Person mit Rolle `internal` | § 23 VAG |
| Stellen für Gutachten zulassen | Rolle `management` | §§ 23, 32 VAG; Art. 28 DSGVO |
| Gutachten würdigen | Wer den Schaden prüft | Art. 22 DSGVO |
| Raten zahlen, Stelle wählen, Auftrag zusammenstellen, Rechnung prüfen | Regel | keine verlangt eine Person |

## Gesundheitsakte

- **Ort:** `health.db` im Datenordner, nur für das Konto des Servers lesbar. KI, Datenbank-Explorer und die allgemeine Schadenakte öffnen sie nicht. Name und Nummer des Schadens stehen dort nicht, nur seine Kennung.
- **Zugang:** Die Geschäftsleitung lässt Personen zu. Die Akte legt an, wer zugelassen ist und den Schaden prüft. Zuständige tragen weitere Zugelassene ein. Hat eine Akte niemanden mehr, steht sie im Arbeitskorb, und die Geschäftsleitung trägt jemanden ein. Lesen kann sie selbst nicht.
- **Protokoll:** Die App speichert den Zugriff, bevor sie Inhalte zeigt. Geschäftsleitung, Revision und die Rolle `legal` sehen die Zugriffe ohne Inhalte.
- **Einwilligung:** Für Unterlagen von Ärzten, Krankenhäusern und anderen Stellen gilt § 213 VVG. Gespeichert sind Stelle, Umfang, Tag der Belehrung und Tag der Einwilligung. Eine Einwilligung für eine einzelne Anfrage trägt genau eine Unterlage. Nach einem Widerruf nimmt die App keine weitere an.
- **Löschen:** Der [Löschlauf](../recht/datenschutz-loeschkonzept.md) entfernt Akte und Protokoll zusammen mit den Vertragsdaten.

## Großschäden

Es zählen alle Zusagen und Abschläge eines Schadens und je Rente die bestätigte Rückstellung. Steigt die Summe über die Grenze, legt die prüfende Person den Schaden mit einem Höchstbetrag vor. Die Abstimmung läuft unter „Leitung und Beschlüsse“. Ohne Zustimmung speichert die App die Entscheidung nicht. Reicht der Betrag später nicht, folgt eine neue Vorlage. Eine Kürzung ist immer möglich.

Auch die Leistungsgrenze des Vertrags rechnet Renten mit, bei der Freigabe einer Rente und bei späteren Entscheidungen.

Gerichtliche Urteile, Anerkenntnisse und Vergleiche speichert die App auch ohne Zustimmung, weil sie schon gelten. Die Zahlung wartet darauf.

Die Grenze steht in `backend/modules/injuries/large_losses.py`. Für eine andere Höhe braucht es dort eine neue Regelversion.

## Renten

1. **Festsetzen:** Empfänger, Konto, Betrag im Monat, Beginn, höchstens ein Endtag. Der Endtag schließt einen Zeitraum von drei Monaten ab.
2. **Rückstellung:** Die Versicherungsmathematik nennt Betrag und Verfahren. Ohne besetztes Amt beginnt keine Rente.
3. **Freigabe:** Weder die festsetzende noch die rechnende Person darf freigeben. Das sichert auch die Datenbank.
4. **Zahlen:** Der Ablauf `annuity-payments` zahlt je drei Monate im Voraus. Jede Rate hat genau einen [Zahlungsauftrag](../zahlung/zahlungsverkehr.md). Hält die Sanktionsprüfung eine Rate an, versucht es der nächste Lauf erneut.
5. **Prüfen:** Spätestens nach zwölf Monaten, mit einem Lebensnachweis von höchstens 90 Tagen. Das Ergebnis ändert nichts von selbst.
6. **Ändern oder beenden:** Frühestens ab der nächsten offenen Rate und mit neuer Freigabe. Bis dahin gilt die bisherige Rente.

Der Kunde erhält zu jeder freigegebenen Entscheidung ein Schreiben ohne den Namen der verletzten Person.

## Sachverständige

- **Zulassung:** Fachgebiet, Konto sowie Nachweise zu Eignung, Unabhängigkeit und Datenschutz.
- **Auswahl:** Die Regel nimmt die passende Stelle mit den wenigsten offenen Aufträgen. Stellen mit demselben Namen wie Kunde oder Geschädigte fallen weg. Nach einem zurückgezogenen Auftrag kommt für diesen Schaden eine andere Stelle an die Reihe.
- **Inhalt:** Auftragsnummer, Stelle, Art und Tag des Schadens, Fachgebiet, Fragen, Sachverhalt, Zahl der Unterlagen, Frist und Honorar. Die App weist Texte mit Namen, Anschrift, Vertragsnummer, Kontaktdaten oder Hinweisen auf Gesundheit ab. Die Prüfung erkennt nur bekannte Angaben und Muster. Die Vorschau zeigt deshalb den ganzen Auftrag.
- **Medizin:** Nur diese Gutachten erhalten Unterlagen aus der Gesundheitsakte, einzeln gewählt. Die Akte vermerkt, welche Unterlage zu welchem Auftrag gehört.
- **Ergebnis:** Es ändert den Schaden nicht. Medizinische Einzelheiten gehören in die Gesundheitsakte.
- **Rechnung:** Die Regel zahlt einmal, wenn das Gutachten vorliegt und der Betrag das Honorar nicht übersteigt. Sonst weist sie die Rechnung mit Grund ab.

Höchstens 5.000 Euro Honorar und 90 Tage Frist sind eigene Festlegungen.

## Umsetzung

| Ort | Inhalt |
| --- | --- |
| `backend/modules/injuries/` | Regeln ohne Uhr und ohne Transaktionen: `large_losses`, `annuities`, `health`, `experts` |
| `backend/database/health_store.py` | `health.db` mit Zulassungen, Akten, Einwilligungen, Unterlagen und Protokoll |
| `backend/database/large_loss_store.py`, `annuity_store.py`, `expert_store.py`, `injury_store.py` | Transaktionen und Übersicht |
| Migration v064 | Zwölf unveränderliche Tabellen, `payment_orders` mit den Arten `annuity` und `expert` |
| `webapp/internal-workspace/injuries.mjs` | Seite „Große Schäden“ |

Schnittstellen unter `/api/internal/injuries`:

| Weg | Zweck |
| --- | --- |
| `GET` ohne Zusatz, `GET /claims/{id}` | Übersicht, ein Schaden |
| `POST /staff`, `/experts`, `/experts/{id}/end` | Zulassungen, nur Rolle `management` |
| `POST /claims/{id}/large-loss` | Großschaden vorlegen |
| `POST /claims/{id}/annuities`, `/annuities/{id}/change`, `reserve`, `decision`, `review` | Renten |
| `POST /claims/{id}/commissions/preview`, `/claims/{id}/commissions`, `/commissions/{id}/result`, `invoice` | Gutachten. Beauftragt wird nur mit der Prüfsumme der Vorschau |
| `GET`, `POST /claims/{id}/health/{nr}` | Akte lesen, anlegen |
| `POST …/entries`, `consents`, `withdrawal`, `members`, `documents/{einwilligung}`, `GET …/documents/{id}` | Inhalt der Akte. `0` steht für Unterlagen der verletzten Person selbst |

## Übergang zum Zielsystem

| Heute | Zielsystem | Auslöser | Schnittstelle | Datenübernahme | Abnahme |
| --- | --- | --- | --- | --- | --- |
| `health.db` ohne eigene Verschlüsselung | Getrennte PostgreSQL-Datenbank mit eigenen Zugangsdaten, Verschlüsselung und Schlüsselverwaltung | Vor den ersten echten Gesundheitsdaten | Öffentliche Funktionen in `health_store.py` | Alle Tabellen samt Protokoll in Reihenfolge der Nummern | Kein anderer Dienst kann lesen, gleiche Zahl an Einträgen und Prüfsummen, jeder Zugriff im Protokoll |
| Auftrag wird von Hand übergeben | Gesicherter Austausch mit den Stellen | Erster echter Auftrag | `expert_store.commission` liefert Inhalt und Prüfsumme | Keine, offene Aufträge laufen aus | Die Stelle erhält genau den gespeicherten Inhalt |

## Grenzen

- Das Gesetz sieht für Renten in der Haftpflicht einen Verantwortlichen Aktuar vor (§ 162 VAG). Die App kennt nur das Amt der Versicherungsmathematik.
- § 760 BGB zur Zahlung für drei Monate im Voraus fehlt in der Rechtsdatenbank und ist zu prüfen.
- Die Rückstellung rechnet die App nicht nach. Die Anzeige zieht nur gezahlte Raten ab.
- Zu viel gezahlte Raten fordert sie nicht zurück. Eine Abfindung statt der Rente fehlt.
- Ein Urteil prüft die App nur gegen Zusagen, nicht gegen Renten desselben Schadens. Diesen Fall klärt eine Person vor der Zahlung.
- Großschäden meldet sie keinem Rückversicherer.
- Die verletzte Person ist kein Kunde und erhält von der App keine Information nach Art. 14 DSGVO.
- Auftrag, Gutachten und Rechnung kann dieselbe Person erfassen. Schutz bieten die Zulassung durch die Geschäftsleitung, die Auswahl durch die Regel und das begrenzte Honorar.
- Den Lebensnachweis fordert sie nicht von selbst an.
- Alle Zahlungen sind gespeicherte Aufträge. Es fließt kein Geld.
