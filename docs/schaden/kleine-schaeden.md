# Kleine Schäden nach Regel

Schritt 52 des [Automatisierungsumbaus](../plaene/automatisierungsumbau.md), baut auf [Schadendialog](schadendialog.md), [Entscheidung](schadenentscheidung.md) und [Zahlung](schadenzahlung.md) auf. Eine feste Regel sagt eindeutige kleine Sachschäden voll zu und zahlt sie. Jeden anderen Fall entscheidet eine Person.

## Abnahmekriterien

1. Die Regel kennt zwei Ergebnisse: volle Zusage oder „Eine Person entscheidet“ mit allen Gründen. Sie lehnt nie ab, kürzt nie und schließt nichts.
2. Personenschäden, Hinweise auf Gesundheit und Fälle mit Kindern erreichen immer eine Person, auch wenn sie nur im Freitext stehen.
3. Zugesagt wird der ganze Schaden oder nichts davon, und zwar genau der Betrag, den der Kunde belegt und bestätigt hat.
4. Ohne Freigabe rechnet die Regel nur mit (Stufe 1). Ihr Ergebnis steht intern erst nach der Entscheidung der Person, damit es sie nicht beeinflusst.
5. Stufe 2 startet nur nach einer Freigabe mit Test und Folgenabschätzung, mit freigegebenen Gutachten und ohne falsche Zusage im Testbestand und im Vergleich mit Personen. Auch ein neu eingerichteter Bestand startet in Stufe 1.
6. Je Schaden und je Tag gilt eine feste Obergrenze. Auch die Datenbank lehnt Zahlungen der Regel darüber ab.
7. Prüfung, Entscheidung, Zahlung und Schreiben entstehen gemeinsam oder gar nicht. Ohne Sanktionsprüfung wird nichts zugesagt.
8. Auffälligkeiten sind einzelne nachprüfbare Tatsachen. Sie führen zu einer Person, nie zu einer Ablehnung. Ihre Treffer und Fehlalarme werden gemessen, und sie werden nach fester Frist gelöscht.
9. Ein Kunde erfährt, dass eine Person seinen Schaden prüft, aber keine Auffälligkeit.
10. Nach jeder neuen Angabe gilt eine frühere Bestätigung nicht mehr.

## Angaben des Kunden

Im Portal unter **Meine Schäden** erscheint nach abgeschlossenem Dialog das Formular **Forderung bestätigen**, wenn alle Teilschäden einer Leistung für Sachschäden zugeordnet sind. Es ist freiwillig. Gefragt wird:

| Angabe | Zweck |
| --- | --- |
| Je Teilschaden Forderung, Rechnungsnummer, Aussteller und hochgeladener Beleg | Belegte Forderung, Vergleich mit anderen Schäden |
| Empfänger: geschädigte Person oder Kunde, wenn er schon bezahlt hat | Zahlung |
| Der Hergang ist richtig und vollständig beschrieben | Pflicht für die Bestätigung |
| Verantwortung: ja oder nein | Bestreitet der Kunde sie, prüft eine Person die Abwehr |
| War ein Kind beteiligt: nein, ja oder unbekannt | Haftung von Kindern prüft immer eine Person |

Jede Bestätigung bleibt gespeichert, die neueste gilt. Ändert sich darin eine Angabe, entscheidet eine Person über den Widerspruch.

## Regel `kleinschaden-demo-v2`

Alle Bedingungen müssen erfüllt sein. Jede nicht erfüllte steht als eigener Grund im Ergebnis.

| Bereich | Bedingung |
| --- | --- |
| Schutz | Alle Teilschäden sind versichert, und die Deckung ist seit der Prüfung unverändert. |
| Zuordnung | Der Dialog hat jeden Teilschaden eindeutig zugeordnet. |
| Art | Sachschaden, Mietsachschaden, geliehene Sache oder Gefälligkeit. Schlüssel, Kinder, Personen- und Vermögensschäden und Forderungsausfall sind ausgenommen. |
| Verursacher | Der Kunde oder eine mitversicherte Person, kein Kind. Freitexte mit Hinweisen auf Kinder oder Gesundheit gehen an eine Person. |
| Forderung | Betrag und geprüfter Beleg je Teilschaden, Hergang und Verantwortung sind bestätigt. |
| Grenzen (E38) | Höchstens 500 € je Schaden und 5.000 € je Tag für alle Zusagen der Regel, dazu die Leistungsgrenze. Der Tarif sieht keine Selbstbeteiligung vor. |
| Empfänger | Eine Person. Nennt die Meldung eine geschädigte Person, muss der Name übereinstimmen. |
| Ruhe im Fall | Keine Klage, kein Einspruch, kein Abschlag, keine frühere Entscheidung oder Zahlung, keine Notiz, kein Anliegen zum Schaden, keine neue Angabe seit der Bestätigung. In Stufe 2 prüft noch niemand den Schaden. |
| Auffälligkeiten | Keine, siehe unten. |

Die Beträge aus E38 sind Startwerte der Demo und fachlich nicht hergeleitet. Im echten Betrieb beschließt sie die Geschäftsleitung. Sie stehen in der Regel und als unabhängige Kontrolle in der Datenbank. Eine Änderung braucht eine neue Regelversion, eine Migration und eine neue Freigabe.

### Auffälligkeiten

| Tatsache | Bedeutung |
| --- | --- |
| `same_file` | Dieselbe Datei liegt auch in einem anderen Schaden. |
| `same_invoice` | Rechnungsnummer und Aussteller stehen auch in einem anderen Schaden. |
| `same_day` | Derselbe Kunde hat zum selben Vertrag und Schadentag einen weiteren Schaden gemeldet. |

Herkunft, Name, Wohnort und Schadenhäufigkeit zählen nicht. Seit [Schritt 81](rueckgriff.md#auffälligkeiten) sucht der Tageslauf in allen Schäden mit offener Entscheidung, auch ohne bestätigte Forderung. Die prüfende Person hält je Hinweis innerhalb von 14 Tagen fest, ob er zutrifft oder harmlos ist. „Trifft zu“ verlangt eine Anhörung des Kunden. Bis dahin ist nur die volle Leistung möglich. Ein harmloser oder ungeprüfter Hinweis wird 180 Tage nach seiner Entstehung gelöscht, ein zutreffender ein Jahr nach der Prüfung. Die Fristen sind eigene Festlegungen. Unter **Automatische Abläufe** und **Rückgriff** steht, wie viele Hinweise harmlos waren. Ab 20 Prüfungen mit mindestens 90 % harmlosen Treffern entscheidet die Geschäftsleitung, ob die Tatsache abgeschaltet wird.

Fassung 2 der Regel entstand mit dieser Änderung. Eine frühere Freigabe gilt für sie nicht.

## Zwei Stufen

| | Stufe 1 | Stufe 2 |
| --- | --- | --- |
| Wann | Ablauf `small-claims` ist nicht freigegeben oder angehalten | Ablauf ist freigegeben |
| Regel | rechnet und speichert | entscheidet und zahlt in einer Transaktion |
| Person | entscheidet jeden Schaden | entscheidet alles, was die Regel nicht zusagt, und prüft Stichproben |
| Arbeitskorb | wie bisher | nennt die Gründe der Regel |

Eine **falsche Zusage** liegt vor, wenn die Regel zusagt und die Person ablehnt, kürzt oder ohne Entscheidung schließt. Sie sperrt die Freigabe dieser Regelversion. Dasselbe gilt für den Testbestand `kleinschaden-faelle-v1` mit erfundenen Fällen.

## Warum kein Mensch nötig ist

Eine volle Zusage gibt dem Begehren statt, § 37 Abs. 1 Nr. 1 BDSG erlaubt sie ohne Person ([Gutachten B17](../recht/automatisierungsgutachten.md)). Die zweite Person bei Zahlungen ist die eigene Festlegung E8. Nach E37 entfällt sie bei Zusagen der Regel. An ihre Stelle treten nach Gutachten B18 die festen Grenzen, die Sperre doppelter Zahlungen, die Sanktionsprüfung, der tägliche Abgleich mit dem Konto und die Stichprobe. Alles, was für Kunden oder Geschädigte nachteilig sein kann, entscheidet eine Person.

Keine dieser Kontrollen liest den Inhalt des Belegs. Das Risiko trägt das Unternehmen, es ist durch die Tagesgrenze beschränkt.

Der Entwurf der [Folgenabschätzung](../recht/folgenabschaetzung-kleine-schaeden.md) gehört zur Freigabe und ist fachlich noch nicht geprüft.

## Umsetzung

- `backend/modules/claims/small_claims.py`: reine Regel ohne Datenbank. `demands.py`: Bestätigung des Kunden und Hinweistext. `small_claim_journal.py`: Ergebnisse, Auffälligkeiten, Vergleich mit Personen. `small_claim_cases.py`: erfundener Testbestand und Nachweis für die Freigabe.
- `backend/database/small_claim_store.py`: Bestätigung und Prüfung in getrennten Transaktionen. Scheitert die Prüfung, bleibt die Bestätigung gespeichert, und der Tageslauf holt sie nach. `small_claim_view.py`: Ansicht für Kunden und Mitarbeitende.
- Migration v056: `claim_demands`, `claim_demand_items`, `claim_rule_checks`, `claim_hints`, `claim_hint_reviews`. Nur Anfügen, Auffälligkeiten sind löschbar. Auslöser der Datenbank erlauben der Regel nur volle Zusagen mit gespeichertem Ergebnis, in bestätigter Höhe und innerhalb der Grenzen.
- Der Lauf `small-claims` im [Tageslauf](../betrieb/tageslauf.md) prüft Bestätigungen nach und löscht fällige Auffälligkeiten, auch in Stufe 1.
- Vorgänge `claim_demand`, `claim_grant_check`, `claim_hint_review`, `claim_hint_deletion`, `claim_hint_scan` und `claim_hint_switch` im [Vorgangskatalog](../betrieb/vorgangskatalog.md).
- Oberfläche: `webapp/customer-portal/claim-demand.mjs` und `webapp/internal-workspace/small-claims.mjs`. Nachweis und Freigabe stehen unter **Automatische Abläufe**.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| POST | `/api/customer/claims/{id}/demand` | `items` (`position`, `assessment_id`, `amount`, `invoice_number`, `issuer`, `attachment_id`), `recipient` (`claimant`, `customer`), bei `claimant` auch `recipient_name`, `course_confirmed`, `liability`, `child`, `notice_version` |
| POST | `/api/internal/claims/{id}/hints/{hinweis}/review` | `outcome` (`confirmed`, `dismissed`), `reason`, bei `confirmed` auch `hearing` |

`GET /api/customer/claims/{id}` liefert zusätzlich `demand`, `GET /api/internal/claims/{id}` `small_claim`, `GET /api/internal/oversight` je Ablauf `evidence`.

## Grenzen

- Ob der Beleg zur Forderung passt, prüft keine Maschine. Erst die Stichprobe von 5 % sieht ihn sich an.
- Hinweise auf Kinder und Gesundheit im Freitext erkennt eine Wortliste. Sie findet nicht jede Umschreibung, deshalb fragt das Formular nach Kindern.
- Der Testbestand ist erfunden und von derselben KI geschrieben wie die Regel. Vor echtem Einsatz braucht er eine fachliche Prüfung.
- Der Vergleich nennt nur Fälle, über die schon eine Person entschieden hat. Eine Mindestzahl verlangt die Freigabe nicht, sie zeigt die Zahl nur an.
- Die Bankverbindung des Empfängers fehlt, es fließt kein Geld.
- Auffälligkeiten nennt die Auskunft nach Art. 15 DSGVO nicht von selbst. Ob sie im Einzelfall mitzuteilen sind, entscheidet die Rolle legal.

## Tests

`tests/test_kleine_schaeden.py`, `tests/claims.test.mjs` und `tests/oversight.test.mjs`.
