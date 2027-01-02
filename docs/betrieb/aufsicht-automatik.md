# Aufsicht über automatische Abläufe

Schritt 47 im [Umbauplan](../plaene/automatisierungsumbau.md#47-aufsicht-über-automatische-abläufe). Die App entscheidet vieles ohne Menschen. Diese Seite beschreibt, wer dafür einsteht, wie sich ein Ablauf anhalten lässt und wie seine Qualität geprüft wird. Rechtlicher Hintergrund: Gutachten G2 und B33, § 23 VAG und das BaFin-Rundschreiben 09/2025, Randnummern 79 bis 81.

## Abnahmekriterien

1. Jeder Vorgang, den eine Regel ohne Person auslöst, gehört zu einem Ablauf im Verzeichnis. Sonst schlägt ein Test fehl.
2. Ein angehaltener Ablauf entscheidet nichts mehr, auch nicht der Rest eines schon begonnenen Laufs. Kein Fall geht verloren, nach der Fortsetzung wird alles nachgeholt.
3. Eine neue Regelversion arbeitet erst nach dokumentiertem Test und Freigabe. Entscheidet der Ablauf über Kunden, gehört eine Folgenabschätzung dazu.
4. Stichproben wählt eine Regel aus, nicht eine Person. Jeder Fall wird höchstens einmal gezogen, das Ergebnis bleibt gespeichert.
5. Kennzahlen und Berichte gelten je Ablauf und nennen nie Mitarbeitende.
6. Eine einzelne Person kann keine [Beitragsanpassung](../vertrag/beitragsanpassung.md) beschließen, auch nicht an der Oberfläche vorbei.

7. Ein Ablauf kann zusätzlich einen Nachweis verlangen. Fehlt er, ist keine Freigabe möglich. Das gilt für [kleine Schäden](../schaden/kleine-schaeden.md). Sie und der [Rückgriff](../schaden/rueckgriff.md) handeln auch in einem neuen Bestand erst nach einer Freigabe.

## Verzeichnis

| Ablauf | Aufgabe | Entscheidet über Kunden | Grundlage | Wenn angehalten |
| --- | --- | --- | --- | --- |
| `application-conclusion` | Anträge abschließen | ja | Art. 22 DSGVO; § 1 VVG | Anträge bleiben gespeichert. Neue Anträge werden nicht geprüft. Mitarbeitende können Anträge einzeln prüfen und abschließen. |
| `portal-invitations` | Zum Portal einladen | nein | Art. 32 DSGVO | Einladungen bleiben offen und gehen nach der Fortsetzung hinaus. |
| `contract-renewals` | Verträge verlängern | ja | § 11 VVG | Verträge werden nicht verlängert. Vor ihrem Ende muss der Ablauf weiterlaufen, sonst fehlt die Verlängerung. |
| `premium-adjustments` | Beiträge anpassen | ja | § 40 VVG; § 23 VAG | Kein Beitrag ändert sich. Mitteilungen gehen nicht hinaus. |
| `follow-up-invoices` | Folgerechnungen erstellen | ja | § 33 VVG | Fällige Rechnungen entstehen nach der Fortsetzung. |
| `dunning` | Mahnen | ja | § 38 VVG | Es entsteht keine Mahnung. Zahlungen werden weiter gebucht. |
| `termination-proposals` | Kündigungen vorschlagen | nein | §§ 11, 38 VVG; Art. 22 DSGVO | Es entstehen keine Vorschläge. Mitarbeitende können Voraussetzungen je Vertrag selbst prüfen. |
| `withdrawal-check` | Widerrufe prüfen | ja | §§ 8, 9 VVG; § 355 BGB | Der Eingang wird weiter sofort bestätigt und zählt für die Frist. Mitarbeitende können je Antrag entscheiden. |
| `bank-statements` | [Kontoauszüge zuordnen](../zahlung/zahlungsverkehr.md) | nein | § 38 VVG; § 29 VAG | Eingelesene Umsätze warten. Solange wird niemand gemahnt. Mitarbeitende können Zahlungen von Hand buchen und Umsätze zuordnen. |
| `sanctions-screening` | [Namen mit Sanktionslisten vergleichen](../zahlung/zahlungsverkehr.md#sanktionsprüfung) | nein | § 18 AWG; § 23 VAG; Art. 22 DSGVO | Keine Zahlung verlässt das System. |
| `withdrawal-refunds` | Guthaben auszahlen | ja | §§ 8, 9, 39 VVG; § 357a BGB | Es wird nichts ausgezahlt. Die gesetzliche Frist für die Erstattung nach einem Widerruf läuft weiter. |
| `event-decisions` | Vertragsereignisse auswerten | nein | § 23 VAG | Ereignisse bleiben in der Warteschlange. |
| `document-delivery` | Dokumente versenden | nein | § 126b BGB; § 38 VVG | Schreiben bleiben im Versand offen. Fristen, die mit dem Zugang beginnen, beginnen später. |
| `mail-hints` | Auf neue Post hinweisen | nein | Art. 6 DSGVO | Es gehen keine Hinweise hinaus. Nachrichten stehen weiter im Portal. |
| `mailbox` | Postfach überwachen | nein | § 23 VAG; Art. 32 DSGVO | Zuständigkeiten und Fristen prüft die Person im Postfach selbst. |
| `disputes` | Einsprüche und Verfahren überwachen | nein | § 23 VAG | Fristen laufen weiter. Ohne Erinnerung muss die zuständige Person sie selbst verfolgen. |
| `experiments` | Experimente beenden und auswerten | nein | Art. 5, 6 DSGVO | Auswertung und Löschung verzögern sich. Ein laufendes Experiment lässt sich weiter abschalten. |
| `automation-oversight` | Automatische Abläufe beobachten | nein | §§ 23, 29 VAG | Es entstehen weder Stichproben noch Berichte. |
| `quarterly-reports` | [Quartalsbericht](../recht/quartalsbericht.md) entwerfen | nein | §§ 23, 43 VAG | Es entstehen keine Entwürfe. Mitarbeitende können sie selbst erstellen. |
| `worklist-reminders` | An Fristen erinnern | nein | § 23 VAG | Es entstehen keine Erinnerungen. Fristen stehen weiter im Arbeitskorb. |
| `legal-updates` | Rechtsquellen abgleichen | nein | § 29 VAG | Der Bestand altert. Mitarbeitende können einen Abruf selbst starten. |
| `legal-opinions` | Gutachten übernehmen | nein | § 29 VAG | Neue Fassungen werden nicht übernommen. |
| `small-claims` | [Kleine Schäden zusagen](../schaden/kleine-schaeden.md) | ja | Art. 22 DSGVO; § 37 BDSG | Die Regel rechnet nur mit. Jeden Schaden entscheidet eine Person. |
| `experiment-start` | [Experimente einer freigegebenen Art starten](experimente.md#testarten-schritt-54-e42) | nein | Art. 5, 6, 21 DSGVO | Entwürfe warten auf zwei Freigaben. Laufende Experimente lassen sich abschalten. |
| `tariff-adoption` | [Erkannte Tarife übernehmen](../vertrag/tarifvorschlaege.md#übernahme-ohne-bestätigung-schritt-54-e43) | nein | § 23 VAG | Jeden Vorschlag entscheidet eine Person. |
| `staff-accounts` | [Konten aus der Personaldatei führen](konten-personaldatei.md) | nein | Art. 32 DSGVO; § 26 BDSG | Konten legt und sperrt ein Admin von Hand. |
| `product-ideas` | [Leistungsideen neu berechnen](../vertrag/produktentwicklung.md#neu-rechnen-von-selbst-schritt-54) | nein | § 23 VAG | Mitarbeitende starten Auswertungen selbst. |
| `claim-analysis` | Schadenauswertung | nein | Art. 9, 22 DSGVO; Art. 4 KI-Verordnung | Auswertungen warten. Schäden werden ohne sie bearbeitet. |
| `message-triage` | [Nachrichten einordnen](post-mit-ki.md) | nein | § 130 BGB; Art. 4 KI-Verordnung | Läufe warten. Die feste Regel markiert eilige Nachrichten weiter beim Eingang. |
| `message-answers` | [Einfache Fragen beantworten](post-mit-ki.md) | ja | Art. 50 KI-Verordnung; § 6 VVG | Es entstehen nur Entwürfe. Jede Nachricht beantwortet eine Person. |
| `letter-reading` | [Schreiben auslesen](post-mit-ki.md) | nein | § 233 ZPO; Art. 4 KI-Verordnung | Läufe warten. Die feste Regel zeigt mögliche Fristen weiter. |
| `legal-agent` | KI-Agent für Rechtsfragen | nein | Art. 4 KI-Verordnung; § 29 VAG | Aufträge warten. |
| `market-updates` | Marktquellen abrufen | nein | § 23 VAG | Der Marktkatalog altert. Mitarbeitende können einzelne Seiten selbst abrufen. |
| `payment-deferrals` | Zahlungsaufschub zusagen | ja | § 38 VVG; Art. 22 DSGVO | Jeder Antrag geht als Anliegen an eine Person. |
| `dispute-remedies` | Eindeutige Einsprüche anerkennen | ja | Art. 22 DSGVO | Jeden Einspruch entscheidet eine unbeteiligte Person. |
| `judgment-payments` | Urteile zur Zahlung vorschlagen | ja | § 106 VVG | Die zuständige Person setzt jedes Urteil selbst um. |
| `recovery-proposals` | Mahnbescheide vorschlagen | ja | §§ 195, 199, 204 BGB; § 2 RDG | Es entstehen keine Vorschläge. Der Arbeitskorb nennt drohende Verjährungen weiter. |
| `delivery-retries` | Versand wiederholen | nein | § 126b BGB | Gescheiterte Schreiben warten auf eine Person. |
| `event-review-closure` | Prüfliste nachhalten | nein | § 23 VAG | Einträge bleiben für eine Person stehen. |
| `erasure-runs` | Löschlauf | nein | Art. 17 DSGVO; § 35 BDSG | Es wird nichts von selbst gelöscht. Ein Admin kann Läufe weiter ansehen und freigeben. |
| `death-report-protection` | [Bei einer Online-Meldung eines Todesfalls schützen](../kunden/todesfall.md#online-meldung) | nein | Art. 5, 22 DSGVO | Meldungen gehen ein und warten auf eine Person. Mahnungen und Lastschriften ruhen nicht von selbst. |
| `contract-transfers` | [Verträge auf eine andere Person übertragen](../kunden/versicherungsnehmerwechsel.md#übertragung-im-portal) | ja | §§ 311, 415 BGB; § 7 VVG; Art. 22 DSGVO | Zustimmungen gehen an eine Person, zugesagte Wechsel warten. |
| `own-data-requests` | [Datenschutzersuchen im Portal](../kunden/kundenportal-daten.md) | ja | Art. 12, 15, 17, 18, 22 DSGVO | Jedes Ersuchen geht als Anliegen an eine Person. Die gesetzliche Frist von einem Monat läuft weiter. |
| `birth-date-corrections` | [Geburtsdatum berichtigen](../kunden/kundenportal-daten.md) | ja | Art. 16, 22 DSGVO; § 19 VVG | Jede Berichtigung geht als Anliegen an eine Person. |
| `duplicate-offers` | [Dubletten zur Bestätigung anbieten](../kunden/kundenportal-daten.md) | nein | Art. 5, 32 DSGVO | Die Bitte des Kunden geht als Anliegen an eine Person. |
| `incident-watch` | [Vorfälle erkennen und an Meldefristen erinnern](vorfaelle.md) | nein | Art. 17, 19 DORA; Art. 33 DSGVO | Vorfälle meldet nur noch eine Person. Gesetzliche Fristen laufen weiter und stehen im Arbeitskorb. |
| `it-operations` | [Daten sichern und Systeme erfassen](it-betrieb.md) | nein | Art. 8, 12 DORA; Art. 32 DSGVO | Es entstehen keine neuen Sicherungen. Von Hand geht es mit `python3 -m backend.jobs.backups create`. |
| `product-monitoring` | [Produkte überwachen](../vertrag/produktfreigabe.md) | nein | § 23 VAG | Es entstehen keine neuen Kennzahlen. Der Verkauf läuft weiter. |
| `annuity-payments` | [Fällige Renten zahlen](../schaden/personenschaeden-renten.md#renten) | nein | § 843 BGB; § 14 VVG | Fällige Raten bleiben offen. Nach dem Anhalten holt der nächste Lauf sie nach. Bis dahin droht Verzug. |
| `recourse-demands` | [Rückgriff bei Dritten fordern](../schaden/rueckgriff.md) | ja | § 86 VVG; Art. 22 DSGVO; § 23 VAG | Die Prüfung läuft weiter, jeden Fall entscheidet eine Person mit der Rolle legal. Die Regel stellt keine Forderung. |
| `disclosure-deadlines` | [Rechte aus falschen Angaben verfallen lassen](../vertrag/anzeigepflicht.md) | nein | §§ 21, 24 VVG; § 124 BGB | Abgelaufene Fälle bleiben im Arbeitskorb stehen. Eine verspätete Erklärung verhindert das Programm trotzdem. |

Die Angaben stehen in `backend/modules/oversight/register.py`, die geltenden Regelversionen in `backend/jobs/rulesets.py`.

## Schalter und Freigabe

| Stand | Bedeutung |
| --- | --- |
| Läuft | Die geltende Regelversion ist freigegeben. |
| Angehalten | Eine berechtigte Person hat den Ablauf mit Begründung angehalten. Das hat Vorrang vor allem anderen. |
| Regel nicht freigegeben | Eine Programmänderung brachte eine neue Regelversion. Bis zur Freigabe ruht der Ablauf. |

- **Prüfung vor jeder Entscheidung:** Zu Beginn eines Laufs und noch einmal je Fall in derselben Transaktion. Abläufe, die nur überwachen oder fremde Quellen abrufen, prüfen zu Beginn eines Laufs oder Auftrags.
- **Angehaltener Lauf:** Er gilt als nicht erledigt. Der Server versucht ihn stündlich erneut, nach der Fortsetzung also spätestens nach einer Stunde.
- **Wartende Fälle** zählt die Seite je Ablauf und führt in den Arbeitsbereich, in dem eine Person sie bearbeiten kann. Gesetzliche Fristen laufen weiter, zum Beispiel für Erstattungen.
- **Anträge** werden bei angehaltenem Abschluss nur gespeichert, Zustand `submitted`. Zuordnung und Annahmeprüfung folgen mit dem Vorgang `application_assessment`, nach der Fortsetzung oder wenn Mitarbeitende den Antrag einzeln prüfen.
- **Widerrufe** bestätigt die App auch dann sofort. Der Eingang zählt für die Frist.
- **Einrichtung:** Migration v048 übernimmt die mitgelieferten Regeln einmalig als Bestand. Ein später hinzukommender Ablauf startet erst, wenn auch seine Gutachten durch die Rolle `legal` freigegeben sind.
- **Folge für die Entwicklung:** Wer eine Regelversion ändert, hält damit den Ablauf in bestehenden Installationen an, bis jemand sie freigibt. Neue Datenbanken, etwa in Tests, starten mit den geltenden Versionen.

## Rechte

| Handlung | Wer |
| --- | --- |
| Verzeichnis, Kennzahlen und Berichte lesen, Stichproben prüfen | Rolle `internal` |
| Verantwortliche Person und Vertretung benennen | Rolle `management` |
| Anhalten, fortsetzen, Regeln freigeben | Verantwortliche Person, Vertretung oder Rolle `management` |
| Beitragsanpassung beschließen | zwei verschiedene Personen mit der Rolle `management` |

`management` setzt `internal` voraus. Ein Admin vergibt sie in der [Kontenverwaltung](../kunden/zugriff-und-konten.md).

## Kennzahlen, Stichproben und Bericht

- **Kennzahlen** (`automatik-kennzahlen-v1`): Läufe, mittlere Dauer, Fehler, Fälle, Anteil ohne Menschen, Unterbrechungen und Ergebnisse der Stichproben, dazu abgelehnte Kündigungsvorschläge und nicht vorgeschlagene Begründungen. Die Seite zeigt 90 Tage.
- **Anteil ohne Menschen** heißt: Beim Antrag musste niemand die Identität klären, beim Widerruf fand sich der Vertrag, bei der Verlängerung lag niemandem ein Grund dagegen vor. Kündigungsvorschläge haben keinen Anteil, weil dort immer eine Person entscheidet.
- **Stichproben** (`stichprobe-demo-v1`): 5 Prozent der Entscheidungen und mindestens eine je Ablauf und Monat, für alle Abläufe, die über Kunden entscheiden, und für Kündigungsvorschläge. Eine feste Prüfsumme wählt aus, eine Wiederholung zieht dieselben Fälle. Ausgefallene Läufe holt die Regel bis zu 35 Tage nach.
- Eine Abweichung braucht eine Beschreibung. Sie ändert die Entscheidung über den Kunden nicht, dafür gibt es die üblichen Vorgänge.
- **Monatsbericht:** Der erste Tageslauf eines Monats speichert die Kennzahlen des Vormonats und nennt Abläufe ohne verantwortliche Person.

## Umsetzung

| Datei | Aufgabe |
| --- | --- |
| `backend/modules/oversight/register.py` | Verzeichnis |
| `backend/modules/oversight/journal.py` | Protokoll und Stand eines Ablaufs, `may_run` |
| `backend/modules/oversight/sampling.py`, `figures.py` | Auswahl der Stichproben, Kennzahlen |
| `backend/database/oversight_store.py` | Transaktionen und Rechte der Zuständigen |
| `backend/jobs/rulesets.py`, `waiting.py` | geltende Regelversionen, wartende Fälle |
| `webapp/internal-workspace/oversight.mjs` | Seite **Interne Steuerung → Automatische Abläufe** |

Tabellen aus Migration v048: `automation_owners`, `automation_switches`, `automation_releases`, `automation_samples`, `automation_sample_results`, `automation_reports` und `premium_adjustment_approvals`. Einträge lassen sich weder ändern noch löschen. Ausnahme ist die Anmerkung zu einer Stichprobe, die ein [Löschlauf](../recht/auskunft-loeschung.md) ersetzen darf. Stichproben verweisen auf die Entscheidung und kopieren ihren Text nicht.

| Methode | Pfad unter `/api/internal` | Inhalt |
| --- | --- | --- |
| GET | `/oversight` | Verzeichnis, Stand, Kennzahlen, Stichproben, Berichte |
| POST | `/oversight/processes/{code}/owner` | `owner`, `deputy` |
| POST | `/oversight/processes/{code}/pause`, `/resume` | `reason` |
| POST | `/oversight/processes/{code}/release` | `ruleset`, `test`, bei Entscheidungen über Kunden `impact` |
| POST | `/oversight/samples/{id}/review` | `outcome` (`correct` oder `deviation`), `note` |

## Architekturentscheidung

Der Stand liegt im Vertragsbestand (`contracts.db`), damit die Prüfung und die Entscheidung in derselben Transaktion laufen. Sonst könnte ein Ablauf zwischen beidem angehalten werden und trotzdem entscheiden. Abläufe mit eigener Datenbank, etwa der Abruf von Rechtsquellen, lesen den Stand vorher. Fehlt der Vertragsbestand noch, laufen sie und legen ihn nicht an.

Kennzahlen entstehen bei jedem Aufruf aus den Protokollen. Zielsystem bei großem Bestand ist eine vorberechnete Auswertung. Auslöser ist eine spürbar langsame Seite, Schnittstelle bleibt `figures.measure`, eine Datenmigration ist nicht nötig. Abnahme: dieselben Werte wie in `tests/test_aufsicht_automatik.py`.

## Grenzen

- Die App weist auf Abläufe ohne verantwortliche Person hin, hält sie aber nicht an.
- Der Anteil von 5 Prozent ist eine Annahme. Die ausgewerteten Quellen nennen keine Zahl.
- Test und Folgenabschätzung sind Freitexte. Ob sie eine Folgenabschätzung nach Art. 35 DSGVO ersetzen, ist nicht geprüft.
- Wer eine Stichprobe prüft, darf den Ablauf auch selbst verantworten. Eine unabhängige Bewertung fehlt noch.
- Abrufe von Rechts- und Marktquellen, die eine Person selbst startet, bleiben bei angehaltenem Ablauf möglich.
- Ob jemand den Bericht gelesen hat, hält die App nicht fest.
