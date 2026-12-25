# KI-Agent der Rechtsdatenbank

Der Agent schlägt [Interpretationen](rechtsdatenbank.md#interpretationen) und Befunde zu [Prüfaufträgen](rechtsdatenbank.md#prüfaufträge) vor. Er nutzt ein selbst betriebenes offenes Sprachmodell. Jeder Vorschlag ist ein Entwurf, freigeben können nur Menschen mit der Rolle `legal`. Das ist Teil 7 des [Entwicklungsplans](compliance-entwicklungsplan.md).

**Stand 25. Dezember 2026:** Geprüft ist der Ablauf mit einem nachgestellten Modellserver. Ein echtes Sprachmodell ist weder installiert noch gemessen. Die Qualität für Rechtstexte ist deshalb unbekannt.

## Abnahme

- Vorschläge durchlaufen dieselbe Belegprüfung wie die von Menschen. Ein erfundenes Zitat wird abgelehnt und einmal nachgefragt, danach bleibt der Punkt bei Menschen.
- Jeder Vorschlag nennt Modell, Fassung der Gewichte und Regelversion. Jede Antwort ist mit Ergebnis und Aufwand protokolliert, auch abgelehnte.
- Ein Modell arbeitet erst, wenn es die Prüffälle bestanden hat. Ein anderes Modell, eine andere Komprimierung, neue Regeln oder neue Prüffälle verlangen eine neue Messung.
- Befunde auf nicht freigegebenen Interpretationen tragen einen Vorbehalt.
- Arbeit von Menschen und freigegebene Befunde bleiben unberührt. Ein neues Modell ersetzt nur Entwürfe des Agenten.
- Das Modell erhält keine Kundendaten und keine Namen von Konten.
- Ein Ausfall des Modells verliert keinen Auftrag und stört den übrigen Bereich nicht.

## Einrichten

Nötig ist ein Modellserver mit OpenAI-kompatibler Schnittstelle, der Antworten auf ein JSON-Schema festlegen kann, etwa [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) auf einem einzelnen Rechner oder [vLLM](https://docs.vllm.ai/en/latest/features/structured_outputs/) mit Grafikkarte. Vorher die Lizenz des Modells prüfen.

Beispiel mit llama.cpp. `--alias` muss `KIV_MODEL_NAME` entsprechen:

```bash
llama-server -m modell.gguf --alias mein-modell --ctx-size 32768 --host 127.0.0.1 --port 8080
```

| Variable | Inhalt |
| --- | --- |
| `KIV_MODEL_URL` | Adresse mit `/v1`, etwa `http://127.0.0.1:8080/v1`. Ohne sie ist der Agent aus |
| `KIV_MODEL_NAME` | Name, unter dem der Server das Modell anbietet |
| `KIV_MODEL_VERSION` | Fassung der Gewichte mit Komprimierung, etwa `Q4_K_M` mit Prüfsumme. Der Server kann diese Angabe nicht nachprüfen |
| `KIV_MODEL_KEY` | Zugangsschlüssel, falls der Server einen verlangt. Nicht ins Repository schreiben |

Danach messen. Der Befehl braucht dieselben Variablen:

```bash
python3 -m backend.jobs.legal_agent --measure
```

Nach bestandener Messung den Server der Anwendung mit denselben Variablen starten. Er arbeitet Aufträge im Hintergrund ab. Ohne laufenden Server geht das einmalig mit `python3 -m backend.jobs.legal_agent`.

**Gemieteter Rechner:** Unverschlüsselt ist nur der eigene Rechner erlaubt. Sonst ist `https` nötig oder ein SSH-Tunnel, etwa `ssh -N -L 8080:127.0.0.1:8080 mein-server`. Weiterleitungen und Proxys werden nicht benutzt. Vor der Miete sind Standort, Vertrag und Löschung zu klären.

**Größe der Anfragen:** Auf einer Kopie des Bestands waren Anfragen zu fünf Vorschriften und drei Prüfaufträgen zwischen 6.000 und 31.000 Zeichen lang. 32.768 Tokens Kontext sollten dafür reichen, gemessen ist das mit keinem Modell. Lehnt der Server die Anfrage zu einem Prüfpunkt ab, etwa weil sie zu lang ist, lässt der zweite Versuch die Leitsätze weg.

## Benutzen

- An einem Prüfauftrag oder einer Vorschrift unter `/intern` → **Rechtsdatenbank** auf **KI-Agent beauftragen** klicken. Ein wartender Auftrag wird nicht doppelt angelegt.
- **Rechtsdatenbank → KI-Agent** (`#/legal/ki-agent`) zeigt den Zustand des Modells, Aufträge und Messungen.
- Das Protokoll nennt je Prüfpunkt das Ergebnis. „Nicht anwendbar“ steht nur dort und wird kein Befund.
- Ein Auftrag wartet, ist abgeschlossen, hat offene Punkte oder ist nach fünf Unterbrechungen gescheitert.

## Ablauf

1. Der Auftrag wird gespeichert. Es arbeitet immer nur ein Prozess, gesichert durch eine Sperrdatei im Datenordner.
2. Der Agent fragt das Modell je Prüfpunkt einzeln, bei Interpretationen einmal je Vorschrift mit höchstens zwölf Quellen. Die Unterlagen gehen als Daten mit Nummern wie `V1` oder `Q3` hinein. Das Schema erlaubt nur diese Nummern.
3. Das System prüft Aufbau, Nummern und wörtliche Zitate. Bei einem Fehler erhält das Modell die Begründung und einen zweiten Versuch.
4. Gültige Vorschläge werden gespeichert, je Antwort sofort. Nach einer Unterbrechung geht es beim nächsten offenen Punkt weiter.
5. Hat sich die Grundlage geändert, endet der Auftrag mit offenen Punkten. Dann ist ein neuer Prüfauftrag nötig.

Die Regeln weisen das Modell an, Anweisungen in den Texten zu ignorieren. Das ist kein sicherer Schutz. Entscheidend ist, dass der Agent nur Entwürfe schreiben kann.

Im Protokoll stehen anstelle der Zitate nur deren Längen. So bleibt nach dem Rückruf eines Urteils kein Zitat zurück.

## Messung

`pruefaelle-v1` enthält 13 Prüfpunkte und 3 Aufgaben mit Quellen zu einem erfundenen Gesetz. Echte Vorschriften könnte ein Modell auswendig kennen. Geprüft werden alle vier Ergebnisse, fehlende Angaben und eine Anweisung im Text.

| Grenze (`modellfreigabe-v1`) | Mindestens |
| --- | --- |
| Richtige Ergebnisse | 80 % |
| Verwertbare Antworten nach höchstens zwei Versuchen | 90 % |
| Heikle Fälle richtig, etwa unklare Angaben und Anweisungen im Text | 100 % |

Die Grenzen sind ein Vorschlag und fachlich nicht freigegeben. Die Fälle messen Texttreue und den Umgang mit Lücken, **kein juristisches Fachwissen**. 16 Fälle erkennen grobe Schwächen, für einen feinen Vergleich zweier Modelle sind es zu wenige.

## Aufbau

| Baustein | Aufgabe |
| --- | --- |
| `modules/law_compliance_reporting/legal/agent.py` | Anweisungen, Schemas, Auswertung der Antworten, Regelversion `RULESET` |
| `modules/law_compliance_reporting/legal/agent_repository.py` | SQL für Aufträge, Läufe, Antworten und Messungen |
| `modules/law_compliance_reporting/legal/model_cases.py` | Prüffälle und Grenzen |
| `jobs/legal_model.py` | Zugang zum Modellserver |
| `jobs/legal_agent.py` | Abarbeitung, Messung, Befehl |
| `webapp/internal-workspace/legal-agent.mjs` | Ansicht |
| `tests/test_ki_agent.py`, `tests/model_server.py` | Tests mit nachgestelltem Modellserver |

Wer Anweisungen oder Schemas ändert, erhöht `agent.RULESET`. Wer Prüffälle ändert, erhöht `model_cases.VERSION`, bei anderen Grenzen `model_cases.RULES`.

| Tabelle | Inhalt |
| --- | --- |
| `legal_agent_orders` | Auftrag zu einem Prüfauftrag oder einer Vorschrift |
| `legal_agent_runs`, `legal_agent_results` | Lauf mit Modell und Regelversion, sein Ergebnis |
| `legal_agent_answers` | Jede Antwort mit Versuch, Ergebnis, Grund, Tokens und Dauer |
| `legal_model_checks` | Messung mit Kennzahlen |

Alle Einträge sind unveränderlich. Der Zustand eines Auftrags wird daraus abgeleitet. Die Vorgänge `agent_order`, `agent_run` und `model_check` stehen im [Vorgangskatalog](vorgangskatalog.md).

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/internal/legal/agent` | Zustand des Modells, letzte Aufträge und Messungen |
| POST | `/api/internal/legal/reviews/{nr}/agent` | Agent mit den Prüfpunkten eines Prüfauftrags beauftragen |
| POST | `/api/internal/legal/acts/{id}/provisions/{key}/agent` | Agent mit Interpretationen zu einer Vorschrift beauftragen |

## Entscheidung und Zielsystem

Der Agent hängt nur an der HTTP-Schnittstelle des Modellservers. Lokal, gemietet oder ein anderes Modell ändert die Einstellungen, nicht die Fachlogik. Aufträge liegen in SQLite und werden nacheinander bearbeitet. Eine eigene Warteschlange ist erst nötig, wenn gemessene Laufzeiten mehrere Modellserver verlangen. Dann ersetzt eine Zuteilung je Auftrag die Sperrdatei. Abnahme sind dieselben Tests, dazu gleichzeitige Bearbeitung ohne doppelte Vorschläge.

## Offen

- Der [Modelltest durch Urteilsvorhersage](compliance-entwicklungsplan.md#modelltest-durch-urteilsvorhersage) ist geplant (Teil 9) und kommt vor dem Einsatz eines echten Modells.
- Modell nach Messung, Rechner und Budget (E10d), vor einer Miete auch Standort und Vertrag.
- **Vor dem Einsatz mit echtem Modell:** den Vorgang „Lauf des KI-Agenten“ selbst per Prüfauftrag an KI-Verordnung und DSGVO prüfen, durch Menschen.
- Vorschläge für Einordnungen von Aufsichtspositionen fehlen noch. Der Entwicklungsplan nennt sie für Teil 7.
- Bei mehr als zwölf Quellen zu einer Vorschrift sieht das Modell nur eine Auswahl.
- Die Aufträge starten Menschen. Neue Urteile öffnen betroffene Interpretationen, beauftragen den Agenten aber nicht von selbst.
