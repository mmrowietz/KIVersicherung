# Lokale Neuantragsstrecke

## Ziel und Abnahme

- Ein Demo-Antrag enthält Tarifversion, Eingaben, berechneten Beitrag und gewünschten Versicherungsbeginn.
- Ein zulässiger Antrag erzeugt nach Regeln genau eine lokale Police, siehe [automatischer Abschluss](automatischer-abschluss.md).
- Erfassungszeitpunkt wird serverseitig in UTC gespeichert. Das fachliche Wirksamkeitsdatum ist ein separates Kalenderdatum.
- Vertragsstände bleiben erhalten. Die Sicht auf einen Vertrag lässt sich für ein Wirksamkeitsdatum und einen damaligen Kenntnisstand abrufen.
- Eine spätere Stornierung darf rückwirkend oder zukünftig erfasst werden. Ereignis und Folgeaktionsauftrag werden gemeinsam mit dem Vertragsstand gespeichert.
- Tests prüfen insbesondere Zeitachsen, doppelte Annahme und die lokale Persistenz.

Die Strecke dient ausschließlich der fiktiven lokalen Entwicklung. Sie erzeugt keinen rechtsverbindlichen Versicherungsschutz und versendet keine Unterlagen.

## Bedienung

Backend mit `python3 -m backend` starten und **Neuanträge** in der Seitenleiste öffnen. Eingaben und gewünschten Beginn erfassen. Der [öffentliche Antrag](../betrieb/oeffentlicher-auftritt.md) führt in fünf Schritten von den Angaben zum Ergebnis und zeigt vor dem Absenden die [Unterlagen](vorvertragliche-unterlagen.md). Der Antrag speichert den fiktiven Beitrag und die Leistungsinhalte der Tarifversion. Regeln prüfen ihn sofort und erstellen die lokale Police. Die produktbasierte Prüfung erfolgt bei Einreichung und erneut vor Policierung. Eine erneute Annahme wird abgewiesen. Details stehen in [antragspruefung.md](antragspruefung.md). Ein Antrag kann auch aus einem [Angebot](angebote.md) entstehen.

Bei einer Police kann ein Storno mit Wirksamkeitsdatum erfasst und zurückgenommen werden. Die expliziten Zeitintervalle sind in [gueltigkeitsintervalle.md](gueltigkeitsintervalle.md) beschrieben. Eine weitere Erfassung korrigiert den Stornotermin. Die Historie zeigt alle gespeicherten Stände. Unter **Vertragsstand anzeigen** lässt sich zusätzlich ein Kenntniszeitpunkt mit Zeitzone angeben. Ohne Angabe gilt der aktuelle Kenntnisstand.

## Zeitmodell

Die Erfassungszeit wird vom Server als UTC-Zeitstempel gespeichert. Die Wirksamkeit ist ein Kalenderdatum. Bei einer Abfrage werden zunächst die je Änderung zum Kenntniszeitpunkt neuesten Versionen bestimmt. Anschließend wird der zum Wirksamkeitsdatum gültige Stand ausgewählt. Vor Versicherungsbeginn gibt es keinen wirksamen Stand. Eine Korrektur überschreibt keine früheren Einträge.

Beispiel: Ein am 1. März erfasstes Storno wirkt ab 1. Februar. Eine Abfrage mit Kenntnisstand 20. Februar zeigt den aktiven Vertrag. Wird der Termin am 2. März auf 1. April korrigiert, zeigt eine heutige Abfrage für den 15. Februar den aktiven Vertrag. Mit Kenntnisstand 1. März bleibt das Storno sichtbar.

## Speicherung und Ereignisse

Die lokale SQLite-Datei `data/automation.db` enthält Anträge, Policen, Vertragsversionen und die vorhandene Ereignis-Outbox. Annahme und Storno speichern Vertragsstand, Ereignis und Outbox-Auftrag jeweils in einer Transaktion. Stornokorrekturen erhalten den Ursprung `correction`, die Erststornierung `regular`. Die Auswertung beschreibt [Ereignisse und Prüfliste](../betrieb/automatisierung.md).

Die separate Beitragsrechner-Ansicht nutzt weiterhin `data/calculations.db`. Die Antragsstrecke speichert Berechnungen mit eigenen Spalten in `application_calculations` und verknüpft sie mit dem Antrag. Die Kundenzuordnung und Prüfung der Vertragsgrenze sind eingebunden. Dokumente, Beitragsplan und Versand sind noch offen. Bestandsänderungen und produktabhängige Preisentscheidungen sind in [bestandsaenderungen.md](bestandsaenderungen.md) beschrieben.

## API

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/internal/applications/{id}/calculations` | Berechnungshistorie |
| GET | `/api/internal/applications/{id}/decisions` | Status- und Prüfhistorie |
| GET | `/api/internal/applications` | Anträge mit optionaler Policen-ID |
| POST | `/api/internal/applications` | `inputs` mit `postal_code`, `birth_date`, `family`, `children` sowie `effective_at`, optional `payment_frequency` |
| POST | `/api/internal/applications/{id}/issue` | Leeres JSON-Objekt. Holt einen technisch gescheiterten Abschluss nach oder schließt einen geprüften Altantrag ab |
| POST | `/api/internal/policies/{id}/cancel` | `effective_at` als Kalenderdatum |
| GET | `/api/internal/policies/{id}/intervals` | Technische und fachliche Intervalle |
| POST | `/api/internal/policies/{id}/withdraw-cancellation` | Stornoänderung zurücknehmen |
| GET | `/api/internal/policies/{id}/history` | Alle Vertragsversionen |
| GET | `/api/internal/policies/{id}/at` | `effective_at` und optional `known_at` als Queryparameter |

Die lokale Demo akzeptiert keine realen Vertragsabschlüsse. Die fachliche Freigabe und rechtlichen Voraussetzungen für einen produktiven Einsatz sind gesondert zu klären.

Kundendaten, Ablehnungen und Altzuordnung sind in [kunden-vertragsgrenzen.md](../kunden/kunden-vertragsgrenzen.md) beschrieben.

Antragswiderruf und produktabhängige Stornofristen sind in [widerruf-fristen.md](../zahlung/widerruf-fristen.md) beschrieben.
