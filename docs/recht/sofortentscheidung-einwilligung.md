# Einwilligung in die Sofortbearbeitung durch KI

Kunden können einwilligen, dass eine KI ohne Beteiligung einer Person über ihre Schäden entscheidet. **Diese Entscheidung gibt es noch nicht.** Gespeichert wird nur die Einwilligung. Bis zur Rechtsprüfung und Umsetzung entscheidet keine KI, und das steht auch im Hinweistext. Die feste [Regel für kleine Schäden](../schaden/kleine-schaeden.md) ist keine KI und braucht keine Einwilligung, weil sie nur voll zusagt.

Rechtliche Grundlage ist das Gutachten G1, Abschnitt „Genügt eine Prüfung durch eine Person erst nach Anfechtung?“ (Art. 7 und 22 DSGVO).

## Abnahmekriterien

1. Im Kundenportal unter „Meine Daten“ gibt es eine allgemeine Einstellung. Sie ist aus, bis der Kunde sie einschaltet.
2. Im Formular der Schadenmeldung gibt es eine eigene Auswahl nur für diesen Schaden. Sie ist nicht angekreuzt.
3. Der Hinweistext steht sichtbar daneben: was geschieht, dass die Einwilligung freiwillig ist, dass eine Person die Entscheidung auf Wunsch prüft und dass die Sofortbearbeitung noch nicht in Betrieb ist. Einzelheiten öffnet das „i“.
4. Einschalten kann nur der Kunde selbst im Portal. Mitarbeitende können eine Einwilligung nicht erteilen, aber einen Widerruf erfassen.
5. Der Widerruf ist so einfach wie die Erteilung und jederzeit möglich. Schaltet der Kunde die allgemeine Einstellung aus, endet die Einwilligung auch für alle gemeldeten Schäden.
6. Jede Änderung bleibt mit Zeitpunkt, Person, Weg und Fassung des Textes gespeichert.
7. Eine Einwilligung gilt nur für die Textfassung, die der Kunde gesehen hat. Mit einer neuen Fassung ist sie erneut nötig.
8. Ohne Einwilligung ändert sich nichts an Meldung, Prüfung oder Leistung.
9. Für Kündigungen gilt die Einwilligung nicht.

## Regeln

| Fall | Ergebnis |
| --- | --- |
| Einstellung aus, Auswahl nicht angekreuzt | Keine Einwilligung |
| Einstellung aus, Auswahl angekreuzt | Einwilligung nur für diesen Schaden |
| Einstellung an | Neue Schäden sind einbezogen. Im Formular lässt sich ein Schaden ausnehmen |
| Einstellung wird eingeschaltet | Gilt für Schäden, die der Kunde danach meldet |
| Einstellung wird ausgeschaltet | Widerruf für alle gemeldeten Schäden |
| Schaden intern erfasst | Keine Einwilligung. Der Kunde kann sie im Portal am Schaden erteilen, solange nicht alles entschieden ist |

Regelversion `instant-decision-consent-demo-v1`, Textfassung `sofortentscheidung-demo-v2`. Die zweite Fassung nennt seit Schritt 52 die Regel für kleine Schäden. Einwilligungen zur ersten Fassung gelten nicht weiter, der Kunde wird im Portal erneut gefragt. Alte Textfassungen bleiben in `consents.py` stehen, damit der Wortlaut jeder Einwilligung nachweisbar ist.

Personenschäden und Gesundheitsdaten soll auch später immer eine Person entscheiden. Der Text sagt das zu.

## Vor dem Einsatz nötig

- Anwaltliche oder datenschutzrechtliche Prüfung des Textes und der Freiwilligkeit. Eine allgemeine Einwilligung im Voraus ist schwächer als die Wahl im konkreten Schaden.
- Datenschutz-Folgenabschätzung.
- Grenzen aus G1 und B17 im Verfahren und im neuen Text: Fälle mit Kindern und die Abwehr fremder Forderungen entscheidet eine Person. Die Einwilligung des Kunden gilt nicht für den Geschädigten. Der heutige Text nennt beides noch nicht, ein Abschlag ist darin auch nicht erfasst.
- Neue Textfassung, die das eingesetzte Verfahren beschreibt. Damit enden die bisherigen Einwilligungen, und jeder Kunde wird neu gefragt.
- Weg zu einer Person für jede automatische Entscheidung, siehe [Schadenauswertung](../schaden/schadenauswertung.md) und [Einsprüche](../schaden/einsprueche.md).

## Umsetzung

- `backend/modules/claims/consents.py`: Texte, Regel und Protokoll. `backend/database/consent_store.py`: Einstellung, Auswahl je Schaden und Widerruf in je einer Transaktion.
- Migration v045: `instant_decision_consents`, nur Anfügen. `claim_id` ist leer bei der allgemeinen Einstellung.
- Vorgang `instant_decision_change` im [Vorgangskatalog](../betrieb/vorgangskatalog.md).
- `webapp/shared/instant-decision.mjs`: Hinweistext, Einstellung und Auswahl.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/customer/instant-decision` | Einstellung und Hinweistext |
| POST | `/api/customer/instant-decision` | `granted`, beim Einschalten `notice_version` |
| POST | `/api/customer/claims` | zusätzlich optional `instant_decision`, beim Ankreuzen mit `notice_version` |
| POST | `/api/customer/claims/{id}/instant-decision` | `granted`, beim Einschalten `notice_version` |
| GET | `/api/internal/customers/{id}/instant-decision` | Stand und Änderungen |
| POST | `/api/internal/customers/{id}/instant-decision/withdrawal` | `reason` |

## Tests

`tests/test_sofortentscheidung.py` und `tests/instant-decision.test.mjs`.
