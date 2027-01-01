# Folgearbeiten laufen von selbst

Schritt 50 im [Umbauplan](../plaene/automatisierungsumbau.md#50-folgearbeiten-laufen-von-selbst). Regeln erledigen, was einem Vorgang zwangsläufig folgt.

## Akzeptanzkriterien

1. **Schaden:** Nennt die entscheidende Person den Empfänger, entsteht der Zahlungsvorschlag in derselben Transaktion. Die Freigabe durch eine zweite Person bleibt. Ohne Angabe entsteht kein Vorschlag, nichts ist vorausgewählt.
2. **Zahlungsaufschub (E44):** Kunden beantragen ihn im Portal. Die Regel gewährt bis 30 Tage, einmal in zwölf Monaten je Vertrag, ohne laufendes Kündigungsverfahren. Jeder andere Antrag geht als Anliegen an eine Person. Die Regel lehnt nie ab. Die Sperre endet am vereinbarten Tag von selbst.
3. **Einspruch:** Ist der angegriffene Punkt nachweislich erledigt, gibt die Regel ihm statt. Sie weist nie zurück. Erledigt heißt: Die angemahnten Beträge waren am Tag der Mahnung bezahlt, der abgelehnte Antrag ist inzwischen angenommen oder der verneinte Schutz inzwischen festgestellt.
4. **Urteil:** Wird in einer Abwehr ein Urteil mit festem Betrag zu genau einem Teilschaden rechtskräftig, setzt die Regel es um und schlägt die Zahlung vor. Die Freigabe durch eine zweite Person bleibt. Alles andere setzt eine Person um.
5. **Eigene Forderungen (E40):** Die Regel schlägt Mahnbescheide für Beiträge nach festen Merkmalen vor. Freigeben muss sie eine Person mit der Rolle `legal`. Eine drohende Verjährung steht im Arbeitskorb.
6. **Versand:** Die Regel gibt einen gescheiterten Versandauftrag nach drei Tagen einmal neu frei, per Post mit wieder höchstens drei Versuchen. Danach entscheidet eine Person.
7. **Prüfliste:** Liegt das fehlende Dokument vor oder lässt es sich vollständig nacherzeugen, schließt die Regel den Eintrag.
8. **Löschlauf (E39):** Einmal im Monat, mit Sicherung davor. Über der Obergrenze bricht er ab, ohne etwas zu löschen, und steht im Arbeitskorb.
9. Jede Regel hat eine Version, ist ein [automatischer Ablauf](aufsicht-automatik.md) und lässt sich anhalten. Angehalten oder nicht freigegeben, bleibt der Fall bei einer Person.
10. Keine Regel lehnt etwas ab oder verschlechtert die Lage eines Kunden.

## Fehlende Dokumente nacherzeugen

Abnahmekriterien (Gutachten B24):

1. Fehlt zu einem Ereignis ein Dokument, dessen Angaben vollständig gespeichert sind (Versicherungsschein, Rechnung, Kündigungsbestätigung), erzeugt die Regel es nachträglich und schließt den Eintrag.
2. Das nachträgliche Dokument ist als solches erkennbar und geht den gewöhnlichen Zustellweg.
3. Alle übrigen Einträge bleiben bei einer Person.
4. Ein zweiter Lauf erzeugt nichts doppelt.

## Regeln

| Ablauf | Regelversion | Feste Werte | Protokoll |
| --- | --- | --- | --- |
| Zahlungsvorschlag mit der Entscheidung | Vorgang `claim_payment_proposal` | – | Schadenakte |
| `payment-deferrals` | `stundung-demo-v1` | höchstens 30 Tage ab heute, eine Zusage je Vertrag in zwölf Monaten | `rule_decisions` |
| `dispute-remedies` | `einspruch-abhilfe-demo-v1` | – | `rule_decisions` |
| `judgment-payments` | `urteil-umsetzung-demo-v1` | genau ein Teilschaden | `rule_decisions` |
| `recovery-proposals` | `klagevorschlag-demo-v1` | ab 50 EUR, 14 Tage nach Ende der Mahnfristen | `rule_decisions` |
| `delivery-retries` | `wiederholung-demo-v1` | 3 Tage nach dem letzten Versuch, einmal je Auftrag | `rule_decisions` |
| `event-review-closure` | `pruefliste-demo-v1` | – | `rule_decisions` |
| `erasure-runs` | `loeschlauf-demo-v1` mit der Aufbewahrungsregel | höchstens 100 Verträge, Anträge und Kunden je Lauf | `rule_decisions` |

Die Werte sind Demo-Werte und nicht rechtlich oder fachlich abgestimmt. Sie stehen in [`backend/modules/followups/rules.py`](../../backend/modules/followups/rules.py). Wer einen Wert ändert, ändert die Version. Der Ablauf wartet dann auf eine neue Freigabe.

## Ablauf

- **Zahlung:** In der Schadenentscheidung wählt die Person „Kunde“ oder „Geschädigte Person“ als Empfänger. „Später vorschlagen“ ist voreingestellt.
- **Aufschub:** Unter **Meine Policen** nennen Kunden den Tag, bis zu dem sie Zeit brauchen. Eine Zusage setzt eine Mahnsperre mit diesem Tag und erstellt ein Schreiben. Sonst entsteht das Anliegen „Bitte um Zahlungsaufschub“ mit dem Grund, warum die Regel nicht zugesagt hat. An eine Person geht: mehr als 30 Tage, laufende Sperre, Zusage in den letzten zwölf Monaten, Kündigungsvorschlag, Kündigung oder abgelaufene letzte Mahnfrist, offener Erstbeitrag, Todesfall, nichts offen.
- **Einspruch:** Die Regel prüft beim Eingang und im Tageslauf. Ob eine Mahnung zu Unrecht kam, bestimmt sich nach den Zahlungen mit Wertstellung bis zum Tag der Mahnung, auch wenn sie später gebucht wurden. Die Regel entscheidet unter dem Namen „Abhilferegel“, je Entscheidung höchstens einmal.
- **Urteil:** Die Regel setzt um, wenn die zuständige Person die Rechtskraft festhält. Offene Fristen oder ein anderer Hinderungsgrund lassen die Umsetzung bei ihr.
- **Versand und Prüfliste:** Ein Schreiben mit veränderter Prüfsumme gibt die Regel nie neu frei. Die Prüfliste schließt nur Einträge, deren erwartetes Dokument nach dem Ereignis und vor dem nächsten Ereignis des Vertrags entstanden ist. Nacherzeugt werden nur Versicherungsschein, Rechnung und Bestätigung einer Kündigung des Kunden, und nur solange danach nichts Weiteres am Vertrag geschah.
- **Löschlauf:** Der erste Tageslauf eines Monats erstellt die Vorschau. Unter der Obergrenze sichert er Vertrags-, Berechnungs- und Kontodatenbank nach `data/backups/` und führt den Lauf aus. Über der Obergrenze verwirft er die Vorschau. Die Sicherungen fallen nach 90 Tagen unter die [Löschfrist](../recht/auskunft-loeschung.md).

## Architektur

Die Regelwerte liegen im Modul `backend/modules/followups/`, das auch das Protokoll schreibt. Die Regel selbst steht bei dem Speicher, dessen Transaktion sie braucht (`deferral_store`, `dispute_rule_store`, `recovery_rule_store`, `delivery_store`, `review_store`, `proceeding_store`, `jobs/erasure.py`). Entscheidung und Folge entstehen in einer Transaktion. Scheitert eine Regel beim Eingang eines Einspruchs oder beim Urteil, wird nur ihre Arbeit zurückgenommen, die Handlung des Menschen bleibt gespeichert. Migration v050 legt `rule_decisions` an.

## Wer weiter gebraucht wird

| Stelle | Person | Grund |
| --- | --- | --- |
| Freigabe jeder Schadenzahlung | zweite Person | Entscheidung E8 des Unternehmens, entfällt nur bei Zusagen der [Regel für kleine Schäden](../schaden/kleine-schaeden.md) |
| Zurückweisung eines Einspruchs | unbeteiligte Person | Art. 22 Abs. 3 DSGVO |
| Freigabe eines Mahnbescheids oder einer Klage | Rolle `legal` | [Gutachten B14](../recht/automatisierungsgutachten.md), Art. 22 DSGVO |
| Längerer oder wiederholter Aufschub | Mitarbeitende | keine Vorschrift, Entscheidung E44 |
| Abgebrochener Löschlauf | Admin | keine Vorschrift, eigene Kontrolle (E39) |

## Grenzen

- Mit Schritt 50 neu hinzukommende Abläufe entscheiden in einer bestehenden Installation erst, wenn die Rolle `legal` die Gutachten freigegeben hat und jemand die Regel freigibt.
- Klagen schlägt weiter nur eine Person vor, die Regel schlägt ausschließlich Mahnbescheide über Beiträge vor.
- Die Verjährung berechnet die App nach der Demo-Regel und ohne Hemmung durch Verhandlungen.
