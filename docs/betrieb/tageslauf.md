# Tageslauf und Folgerechnung

## Abnahmekriterien

1. Für jeden Vertrag mit Erstrechnung entsteht je Versicherungsjahr genau eine Beitragsrechnung, auch bei wiederholtem oder parallelem Lauf.
2. Die Rechnung entsteht 30 Tage vor Beginn des Versicherungsjahres. Verpasste Jahre werden lückenlos nachgeholt.
3. Der Beitrag folgt dem Vertragsstand des Zeitraums. Spätere Änderungen werden je Zeitraum ausgeglichen, siehe [Abrechnung bei Vertragsänderungen](../vertrag/aenderungsabrechnung.md).
4. Nach dem Vertragsende entsteht keine Rechnung. Endet der Vertrag im Versicherungsjahr, wird taggenau anteilig berechnet. Befristete Verträge werden vorher [verlängert](../vertrag/vertragsverlaengerung.md), sofern niemand kündigt.
5. Jeder Lauf ist mit Zeitpunkt, Regelversion, Anzahl und Fehlern protokolliert. Ein Fehler bei einem Vertrag stoppt die übrigen nicht.
6. Ein [angehaltener Ablauf](aufsicht-automatik.md) entscheidet nichts. Nach der Fortsetzung holt der Server ihn am selben Tag nach.

## Ausführung

Der Server prüft beim Start und danach stündlich, ob der Lauf des Tages ([deutsche Zeit](fachlicher-tag.md)) schon abgeschlossen ist, und holt ihn sonst nach. Von Hand startet ihn

```bash
python3 -m backend.jobs
```

Der Befehl läuft immer und endet mit Fehlercode 1, wenn ein Vertrag nicht bearbeitet werden konnte. Fehlgeschlagene Verträge versucht der nächste Lauf erneut.

## Umsetzung

- `incident-watch` ([Vorfälle](vorfaelle.md)) läuft zusätzlich jede Stunde, weil Meldefristen in Stunden zählen.
- `product-monitoring` folgt auf den Quartalsbericht und misst jedes [Produkt](../vertrag/produktfreigabe.md) einmal im Monat.
- `disclosure-deadlines` folgt danach und schließt Fälle zu [falschen Angaben](../vertrag/anzeigepflicht.md), deren Frist abgelaufen ist.
- `annuity-payments` zahlt danach fällige Raten von [Renten nach Personenschäden](../schaden/personenschaeden-renten.md#renten).
- `recourse-demands` prüft danach jeden Schaden mit neuer Zahlung auf einen [Rückgriff bei Dritten](../schaden/rueckgriff.md). `small-claims` sucht vorher in allen offenen Schäden nach Auffälligkeiten.
- Der Tageslauf beginnt mit `it-operations` ([Sicherung und Systemverzeichnis](it-betrieb.md)). Danach folgen die Läufe `application-conclusion` ([Abschluss](../vertrag/automatischer-abschluss.md)), `portal-invitations` ([Portalzugang](../kunden/portalzugang.md), räumt auch verbrauchte Briefe zum [zweiten Faktor](../kunden/kundenportal-daten.md) auf), `contract-renewals` ([Verlängerung](../vertrag/vertragsverlaengerung.md)), `premium-adjustments` ([Beitragsanpassung](../vertrag/beitragsanpassung.md)), `contract-transfers` ([Übertragung](../kunden/versicherungsnehmerwechsel.md#übertragung-im-portal)), `follow-up-invoices`, `bank-statements` und `sanctions-screening` ([Zahlungsverkehr](../zahlung/zahlungsverkehr.md)), `small-claims` ([kleine Schäden](../schaden/kleine-schaeden.md)), `dunning` ([Mahnung](../zahlung/mahnung.md)), `termination-proposals` ([Kündigungsvorschläge](../vertrag/versichererkuendigung.md)), `withdrawal-refunds` ([Widerruf](../zahlung/widerruf-fristen.md) und [Guthaben](../zahlung/zahlungsverkehr.md#guthaben)), `event-decisions` ([Ereignisse und Prüfliste](automatisierung.md)), `event-review-closure` und `delivery-retries` ([Folgearbeiten](folgearbeiten.md)), `document-delivery` ([Versand](dokumentenversand.md)), `mail-hints` ([E-Mail-Hinweise](email-hinweise.md)), `mailbox` ([Postfach](postfach.md) und Prüfung offener [Dateien](dateianhaenge.md)), `dispute-remedies` ([Folgearbeiten](folgearbeiten.md)), `disputes` ([Einsprüche](../schaden/einsprueche.md) Fristen in [Verfahren](../schaden/verfahren.md) und Verfall ausgeglichener [Klagevorschläge](../schaden/eigene-klagen.md)), `recovery-proposals` ([Folgearbeiten](folgearbeiten.md)), `experiments` (Ende, Auswertung und Löschfrist der [Experimente](experimente.md)), `erasure-runs` ([Löschlauf](folgearbeiten.md), einmal im Monat), `quarterly-reports` ([Quartalsbericht](../recht/quartalsbericht.md)), `experiment-start` ([Testarten](experimente.md#testarten-schritt-54-e42)), `tariff-adoption` ([Tarifübernahme](../vertrag/tarifvorschlaege.md#übernahme-ohne-bestätigung-schritt-54-e43)), `staff-accounts` ([Personaldatei](konten-personaldatei.md)), `product-ideas` ([Leistungsideen](../vertrag/produktentwicklung.md#neu-rechnen-von-selbst-schritt-54)), `worklist-reminders` ([Arbeitskorb](arbeitskorb.md)) und zuletzt `automation-oversight` ([Stichproben und Monatsbericht](aufsicht-automatik.md)). Alle werden getrennt protokolliert und nachgeholt.
- `backend/jobs/daily.py` steuert die Läufe, `backend/modules/billing/service.py` bestimmt fällige Verträge und Beträge. Jeder Vertrag hat eine eigene Transaktion mit Rechnung, Zeitabschnitten, Dokument und Protokolleintrag.
- `job_runs` enthält je Lauf Regelversion, Beginn, Ende und Anzahlen. `job_run_items` enthält je Rechnung oder Fehler eine Zeile.
- Ein eindeutiger Index auf Vertrag und Zeitraumbeginn verhindert doppelte Beitragsrechnungen auch auf Datenbankebene.
- Folgerechnungen sind 14 Tage nach Erstellung fällig, frühestens zu Beginn des Zeitraums. Ein Geburtstag allein ändert den Beitrag weiterhin nicht.

## Übergangslösung

Der Zeitgeber ist ein Thread im lokalen Server. Zielbild ist ein eigener Zeitplandienst, der denselben Befehl aufruft. Auslöser ist der Betrieb mit mehreren Serverinstanzen. Schnittstelle bleibt `run_all()`, eine Datenmigration ist nicht nötig. Die Tests in `tests/test_folgerechnung.py` müssen weiter gelten, insbesondere der Paralleltest.

## Grenzen

- [Rechtsquellen](../recht/rechtsdatenbank.md#tägliche-aktualisierung) aktualisiert ein eigener Lauf, damit langsame Anbieter die Vertragsläufe nicht aufhalten.
- Policen ohne Erstrechnung werden nicht berechnet.
- Fehler stehen im Protokoll und in der Serverausgabe. Eine Ansicht dafür gibt es nur im Datenbank-Explorer.
