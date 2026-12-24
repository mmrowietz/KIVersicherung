# Ereignisbasierte Automatisierung

Fachliche Daten und Ereignisse werden unabhängig von Folgeaktionen vollständig und historisiert gespeichert. Versionierte Regeln entscheiden über Folgeaktionen. Entscheidungen und Ergebnisse bleiben nachvollziehbar.

## Lokaler Stand

`record_policy_event` speichert einen Vertragsstand, ein Ereignis und einen Outbox-Eintrag gemeinsam in `data/automation.db`. Wiederholungen mit derselben Ereignis-ID und denselben Angaben erzeugen keinen weiteren Eintrag. Abweichende Angaben unter derselben ID werden abgelehnt.

Der lokale Worker wertet offene Einträge aus. Er speichert die Entscheidung mit Regelversion und Begründung. Reguläre Stornos und Rechnungsfälligkeiten werden zur Vorbereitung freigegeben. Importe, Korrekturen und unbekannte Ereignisse gehen zur Prüfung. Es erfolgt kein Versand.

## Nutzung

Der Vertragsservice kann nach einer fachlichen Änderung `backend.automation.store.record_policy_event` aufrufen. Die lokale Neuantragsstrecke speichert Vertragsversionen und Outbox bereits gemeinsam in einer Transaktion. Details stehen in [neuantragsstrecke.md](neuantragsstrecke.md).

```bash
python3 -m backend.automation
```

Der Befehl wertet offene Ereignisse aus. Unter **Automatisierung** zeigt die Webapp die letzten 100 Ereignisse und Entscheidungen. Zeitgesteuerte Folgerechnungen übernimmt der [Tageslauf](tageslauf.md). Eine Versandintegration und eine Bearbeitung der Entscheidungen sind noch offen.
