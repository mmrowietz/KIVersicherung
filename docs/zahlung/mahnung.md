# Mahnung

## Abnahmekriterien

1. Der Tageslauf erkennt überfällige Forderungen und erstellt je Verfahren und Stufe genau ein Mahndokument, auch bei wiederholtem oder parallelem Lauf.
2. Fristen und Stufen stehen in einer versionierten Regel. Jede Forderung durchläuft alle Stufen mit voller Frist, auch nach verpassten Läufen.
3. Sind alle Forderungen eines Verfahrens ausgeglichen, endet es im selben Vorgang wie die Zahlung oder Gutschrift.
4. Eine Mahnsperre mit Begründung verhindert neue Mahnungen, bis sie aufgehoben wird oder ihr letzter Tag vorbei ist. Kurze [Zahlungsaufschübe](../betrieb/folgearbeiten.md) sagt eine Regel im Portal zu und setzt dafür die Sperre. Ein offener [Einspruch](../schaden/einsprueche.md) gegen eine Rechnung oder Mahnung und ein laufendes [Verfahren](../schaden/verfahren.md) dazu wirken ebenso, ohne dass jemand eine Sperre setzt.
5. Nach der letzten Frist folgt keine automatische Kündigung.
6. Die letzte Mahnung nennt Betrag, Frist und Rechtsfolgen. Ohne nachgewiesenen Zugang und zwei volle Wochen danach ist das Verfahren nicht abgeschlossen. Es gibt dann keinen Kündigungsvorschlag.
7. Beim ersten Beitrag nennt die letzte Mahnung statt der Kündigung den Rücktritt und den fehlenden Versicherungsschutz nach § 37 VVG.
8. Kunden sehen Mahnungen und Fristen eigener Verträge, aber keine Angaben zur Sperre.

## Regel `dunning-demo-v2`

| Zeitpunkt | Folge |
| --- | --- |
| Tag nach der Fälligkeit | 1. Mahnung, zahlbar innerhalb von 14 Tagen |
| Tag nach Ablauf der ersten Frist | 2. und letzte Mahnung mit Rechtsfolgen, zahlbar innerhalb von 18 Tagen: zwei Wochen und vier Tage bis zum Zugang. Endet die Frist an einem Wochenende oder bundesweiten Feiertag, zählt der nächste Werktag |
| Tag nach Ablauf der zweiten Frist, frühestens zwei Wochen nach dem nachgewiesenen Zugang | Verfahren gilt als `completed`, der Betrag bleibt offen |

Fristen zählen ab dem Tag der Mahnung. Es entstehen keine Gebühren. Geht die letzte Mahnung später zu als angenommen, hat der Kunde laut Schreiben ab Zugang zwei Wochen.

Verfahren, die nach `dunning-demo-v1` begonnen haben, erhalten eine dritte Mahnung. Deren zweite Mahnung nannte keine Rechtsfolgen und trägt keine Kündigung.

- Ein Verfahren umfasst die Forderungen, die bei seinem Beginn überfällig sind. Dazu gehören auch zurückzufordernde Auszahlungen. Später überfällige Forderungen erhalten ein eigenes Verfahren.
- **Erster Beitrag:** Er ist die erste Rechnung des Vertrags, bei Raten die erste Rate. § 37 VVG verlangt dafür keine Mahnung. Die App mahnt trotzdem zweimal, bevor sie einen [Rücktritt](../vertrag/versichererkuendigung.md#rücktritt-beim-ersten-beitrag) vorschlägt. Den gesonderten Hinweis auf den fehlenden Schutz (§ 37 Abs. 2 VVG) enthält erst die letzte Mahnung.
- Bei unterjähriger [Zahlweise](zahlweise-mandat.md) ist jede Rate eine eigene Forderung.
- Jeder Kunde wird nur für eigene Forderungen gemahnt. Rückstände eines früheren Versicherungsnehmers berechtigen nicht zur Kündigung.
- Teilzahlungen verringern den angemahnten Betrag und beenden das Verfahren nicht.
- Wird eine Zahlung nach dem Ende des Verfahrens zurückgebucht, beginnt ein neues Verfahren mit der ersten Stufe.
- Nach einer [Todesfallmeldung](../kunden/todesfall.md) ruhen nur die Verfahren dieses Kunden, bis die Meldung zurückgenommen wird.
- Kommt ein Kunde als Zahler eines [unklaren Umsatzes](zahlungsverkehr.md#unklare-umsätze) infrage, ruhen seine Verfahren bis zur Klärung. Nicht ausgewertete Eingänge halten alle Mahnungen an.
- **Zugang der letzten Mahnung** (`receipt-proof-demo-v1`): Er ist nachgewiesen, wenn der Kunde sie im Portal geöffnet oder die Post die Zustellung gemeldet hat. Hat er sie beim nächsten Versandlauf noch nicht geöffnet, geht sie zusätzlich als Brief mit Zustellnachweis hinaus, siehe [Dokumentenversand](../betrieb/dokumentenversand.md#nachweis-des-zugangs). Der frühere Tag zählt.
- Bei Verfahren aus der Zeit vor dieser Regel fehlt der Nachweis. Der nächste Versandlauf holt den Brief nach, die zwei Wochen beginnen dann neu.
- Während einer Sperre laufen gesetzte Fristen weiter. Danach entsteht höchstens die nächste Stufe.

## Umsetzung

- `backend/modules/billing/dunning.py` enthält Verfahren und Sperren, `dunning_rules.py` die Regelversionen, `backend/jobs/daily.py` den Lauf `dunning` nach den Folgerechnungen. Beide Läufe werden getrennt protokolliert.
- Beginn, Mahnung und Ende sind eigene Zeilen in `dunning_cases`, `dunning_notices` und `dunning_closures`. Sperren und Aufhebungen stehen in `dunning_holds` und `dunning_hold_releases`. Bestehende Zeilen werden nicht geändert.
- `GET /api/{internal|customer}/policies/{id}/account` enthält unter `dunning` den Mahnstand.
- `POST /api/internal/policies/{id}/dunning-hold` mit `reason`, optional `last_day`
- `POST /api/internal/policies/{id}/dunning-hold/release` mit `reason`

## Architekturentscheidung

Offene Beträge kommen immer aus dem [Zahlungsstand](zahlungen.md). Das Verfahren speichert nur, was angemahnt wurde. Je Verfahren gelten die bei Beginn überfälligen Forderungen, damit keine Forderung ohne erste Mahnung in die letzte Stufe gelangt.

## Grenzen

- Mahnungen werden erstellt und angezeigt. Der [Versand](../betrieb/dokumentenversand.md) ist simuliert.
- Nicht erfasste Zahlungen führen zu einer Mahnung. Es gibt keine Karenz und keinen Mindestbetrag.
- Nach der letzten Frist schlägt der Tageslauf eine [Kündigung oder den Rücktritt](../vertrag/versichererkuendigung.md) vor. Die Entscheidung trifft ein Mensch. Offene Beiträge lassen sich danach auch [gerichtlich geltend machen](../schaden/eigene-klagen.md).
- Stufen, Fristen und Texte sind Demoannahmen. Vorlage sind §§ 37 und 38 VVG, eine juristische Prüfung fehlt. Vor einem echten Betrieb sind sie rechtlich zu prüfen.
