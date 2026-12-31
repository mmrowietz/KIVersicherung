# KI-Agent der Rechtsdatenbank

Der Agent schlägt [Interpretationen](../recht/rechtsdatenbank.md#interpretationen) und Befunde zu [Prüfaufträgen](../recht/rechtsdatenbank.md#prüfaufträge) vor. Er nutzt je Aufgabe das Modell, das dafür gemessen, freigegeben und zugeordnet ist: ein selbst betriebenes offenes oder eines der externen Anbieter. Jeder Vorschlag ist ein Entwurf, freigeben können nur Menschen mit der Rolle `legal`. Das ist Teil 7 des [Entwicklungsplans](../plaene/compliance-entwicklungsplan.md).

**Stand 31. Dezember 2026:** Geprüft ist der Ablauf mit einem nachgestellten Modellserver. Ein echtes Sprachmodell ist weder installiert noch gemessen. Die Qualität für Rechtstexte ist deshalb unbekannt.

## Abnahme

- Vorschläge durchlaufen dieselbe Belegprüfung wie die von Menschen. Ein erfundenes Zitat wird abgelehnt und einmal nachgefragt, danach bleibt der Punkt bei Menschen.
- Jeder Vorschlag nennt Modell, Fassung der Gewichte und Regelversion. Jede Antwort ist mit Ergebnis und Aufwand protokolliert, auch abgelehnte.
- Ein Modell arbeitet erst, wenn es die Prüffälle der Aufgabe bestanden hat und `legal` es freigibt. Ein anderes Modell, eine andere Komprimierung, neue Regeln oder neue Prüffälle verlangen beides neu.
- Befunde auf nicht freigegebenen Interpretationen tragen einen Vorbehalt.
- Arbeit von Menschen und freigegebene Befunde bleiben unberührt. Ein neues Modell ersetzt nur Entwürfe des Agenten.
- Das Modell erhält keine Kundendaten und keine Namen von Konten.
- Ein Ausfall des Modells verliert keinen Auftrag und stört den übrigen Bereich nicht. Hat die andere Aufgabe ein anderes Modell, läuft sie weiter.

## Einrichten

Nötig ist ein Modellserver mit OpenAI-kompatibler Schnittstelle, der Antworten auf ein JSON-Schema festlegen kann, etwa [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) auf einem einzelnen Rechner oder [vLLM](https://docs.vllm.ai/en/latest/features/structured_outputs/) mit Grafikkarte. Vorher die Lizenz des Modells prüfen.

Beispiel mit llama.cpp. `--alias` muss `KIV_MODEL_NAME` entsprechen:

```bash
llama-server -m modell.gguf --alias mein-modell --ctx-size 32768 --host 127.0.0.1 --port 8080
```

| Variable | Inhalt |
| --- | --- |
| `KIV_MODEL_URL` | Adresse mit `/v1`, etwa `http://127.0.0.1:8080/v1`. Ohne sie gibt es kein eigenes Modell |
| `KIV_MODEL_NAME` | Name, unter dem der Server das Modell anbietet |
| `KIV_MODEL_VERSION` | Fassung der Gewichte mit Komprimierung, etwa `Q4_K_M` mit Prüfsumme. Der Server kann diese Angabe nicht nachprüfen |
| `KIV_MODEL_KEY` | Zugangsschlüssel, falls der Server einen verlangt. Nicht ins Repository schreiben |
| `KIV_MODEL_LOCATION` | `own` für einen eigenen, `rented` für einen gemieteten Rechner. Ohne Angabe gilt er als gemietet, siehe [Modellzugang](modellzugang.md#wer-darf-was) |

Danach messen. Der Befehl braucht dieselben Variablen:

```bash
python3 -m backend.jobs.legal_agent --measure
```

Der Befehl misst beide Aufgaben. Einzeln geht es in der Webapp. Danach gibt die Rolle `legal` das Modell unter **Rechtsdatenbank → KI-Freigaben** [frei](modellzugang.md#messen-und-freigeben), und `technical` [ordnet](modellzugang.md#modelle-zuordnen) es unter **Technischer Arbeitsplatz → KI-Modelle** zu. Der Server der Anwendung braucht dieselben Variablen. Ohne Zuordnung warten die Aufträge. Er arbeitet Aufträge im Hintergrund ab. Ohne laufenden Server geht das einmalig mit `python3 -m backend.jobs.legal_agent`.

**Gemieteter Rechner:** Unverschlüsselt ist nur der eigene Rechner erlaubt. Sonst ist `https` nötig oder ein SSH-Tunnel, etwa `ssh -N -L 8080:127.0.0.1:8080 mein-server`. Weiterleitungen und Proxys werden nicht benutzt. Vor der Miete sind Standort, Vertrag und Löschung zu klären.

**Größe der Anfragen:** Auf einer Kopie des Bestands waren Anfragen zu fünf Vorschriften und drei Prüfaufträgen zwischen 6.000 und 31.000 Zeichen lang. 32.768 Tokens Kontext sollten dafür reichen, gemessen ist das mit keinem Modell. Lehnt der Server die Anfrage zu einem Prüfpunkt ab, etwa weil sie zu lang ist, lässt der zweite Versuch die Leitsätze weg.

## Benutzen

- An einem Prüfauftrag oder einer Vorschrift unter `/intern` → **Rechtsdatenbank** auf **KI-Agent beauftragen** klicken. Ein wartender Auftrag wird nicht doppelt angelegt.
- **Rechtsdatenbank → KI-Agent** (`#/legal/ki-agent`) zeigt die zugeordneten Modelle, Aufträge und Urteilsvorhersagen. Messungen stehen unter **Technischer Arbeitsplatz → KI-Modelle**.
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

Beide Aufgaben werden getrennt gemessen. Schwellen (E56), Freigabe und ihr Ende stehen unter [Modellzugang](modellzugang.md#messen-und-freigeben). Messungen vor Schritt 66 beruhen auf niedrigeren Schwellen und gelten nicht mehr.

Die Fälle messen Texttreue und den Umgang mit Lücken, **kein juristisches Fachwissen**. Sie erkennen grobe Schwächen, mehr nicht: Bei 13 Fällen ist schon ein Fehler zu viel, bei 3 Fällen sagt Bestehen fast nichts. Mehr Fälle entstehen durch [Modelle prüfen Modelle](#modelle-prüfen-modelle).

## Urteilsvorhersage

Der zweite Test nutzt echte Urteile aus dem Bestand. Das Modell erhält Sachverhalt und Vorschriften und sagt voraus, ob die Klage abgewiesen wurde, teilweise oder ganz Erfolg hatte. Der Test gibt kein Modell frei, er liefert Zahlen für die Auswahl.

Zuerst eine Fallsammlung anlegen. Das braucht kein Modell, aber abgerufene Urteile aus Nordrhein-Westfalen:

```bash
python3 -m backend.jobs.legal_prediction --cases 90
```

Dann mit den Variablen von oben vorhersagen lassen. `--knowledge` nennt den Trainingsstand des Modells:

```bash
python3 -m backend.jobs.legal_prediction --knowledge 2025-06-30
```

Mit `--without-law` fehlen die Vorschriften. Der Vergleich zeigt, ob das Modell sie überhaupt nutzt. Ein abgebrochener Lauf geht mit demselben Befehl weiter. Ergebnisse stehen unter **Rechtsdatenbank → KI-Agent**.

### Abnahme

- Tenor, Leitsätze, Gründe, Titelzeile, Gericht, Datum und Aktenzeichen gelangen nicht in die Anfrage. Ein Test prüft jede Anfrage, auch die Rückfrage.
- Trefferquote, Unsicherheitsbereich und Vergleichswerte stehen nebeneinander.
- Urteile nach dem Trainingsstand zählen getrennt. Ist er angegeben, entscheiden nur sie.
- Gleicher Bestand ergibt gleiche Fälle. Jede Antwort ist gespeichert, eine Unterbrechung verliert nichts.

### Auswahl der Fälle

Regeln `urteilsvorhersage-v1`. Auf einer Kopie des Bestands vom 25. Dezember 2026 waren 605 Urteile geeignet: 363 abgewiesen, 178 teilweise, 64 ganz erfolgreich.

- Nur Endurteile von Landgerichten mit Tenor, Tatbestand und Gründen. Rechtsmittelurteile fehlen, weil ihr Sachverhalt das Ergebnis der Vorinstanz nennt.
- Der Ausgang folgt festen Regeln aus dem Tenor. Versäumnisurteile, Widerklagen, Anerkenntnisse und Ähnliches scheiden aus. Ebenso Erfolge, bei denen die Klägerseite trotzdem Kosten trägt. 39 zufällige Tenöre hat Claude gegengelesen, alle Zuordnungen stimmten. Eine fachliche Prüfung durch Menschen steht aus.
- Sachverhalte mit einem Hinweis oder einer Würdigung des Gerichts scheiden aus, ebenso sehr kurze und sehr lange.
- Je Ausgang gleich viele Fälle, die neuesten zuerst. Serienverfahren werden möglichst auf ein Zehntel je Hauptvorschrift begrenzt.
- Meist zehn Vorschriften je Fall, bis zu sieben davon nennt das Gericht. Die übrigen sind häufige andere Vorschriften, damit das Modell auswählen muss.

**Vorschriften können den Ausgang verraten.** Über Verzugszinsen schreibt ein Gericht fast nur bei Erfolg der Klage. Allein aus den genannten Vorschriften ließ sich der Ausgang in 49 % der Fälle erraten, der Zufall trifft 33 %. Ohne Vorschriften zu Zinsen und Schadensumfang und mit gleicher Anzahl je Fall sind es noch 39 %.

### Vergleichswerte

| Wert | Bedeutung | Sammlung mit 90 Fällen |
| --- | --- | --- |
| Häufigster Ausgang | Immer dieselbe Antwort | 33 % |
| Wortzähler | Einfache Wortstatistik über Sachverhalt und Vorschriften, ohne Rechtsverständnis | 51 % |

„Besser als die Vergleichswerte“ heißt: mindestens 30 Fälle, und auch der untere Rand des Unsicherheitsbereichs (Wilson, 95 %) liegt über beiden Werten. Bei 90 Fällen braucht ein Modell dafür etwa 62 % Treffer. Diese Schwelle ist ein Vorschlag und fachlich nicht freigegeben.

### Grenzen

- Ein richtiger Ausgang belegt keine richtige Begründung. Die Begründungen des Modells sind in der Ansicht lesbar, aber ungeprüft.
- „Teilweise stattgegeben“ reicht vom fast vollen Erfolg bis zur fast vollen Niederlage. Die Kostenquote könnte das später feiner trennen.
- Der Sachverhalt ist vom Gericht geschrieben, das den Ausgang kannte. Er kann ihn durch Auswahl und Gewichtung andeuten.
- Neue Urteile, denen die Klage ganz stattgibt, sind selten: seit Anfang 2025 nur vier. Für ein aktuelles Modell ist die Gruppe nach dem Trainingsstand deshalb klein und besteht überwiegend aus Abweisungen.
- Vorschriften haben den heutigen Wortlaut. Zitate mit erkanntem Zweifel am damaligen Wortlaut werden nicht als genannt gewertet.
- Vertragsbedingungen, auf die es oft ankommt, kennt das Modell nur, soweit der Sachverhalt sie wiedergibt.
- Veröffentlichte Urteile sind eine Auswahl.
- Zieht ein Gericht ein Urteil zurück, verschwinden mit dem Text auch die Begründungen des Modells dazu. Der Fall entfällt in neuen Läufen.

## Benchmark mit Frontier-Modellen

Vorgabe vom 25. Dezember 2026: Die stärksten Modelle von Anthropic und OpenAI sind der Maßstab für die KI-Anwendungen des Projekts. Seit Schritt 71 lassen sich auch Google und Mistral messen. Sie lösen dieselben Aufgaben mit denselben Anweisungen und derselben Auswertung wie ein selbst betriebenes Modell. So zeigt sich, ob eine Schwäche am Modell liegt oder an der Aufgabe.

**Stand 31. Dezember 2026:** Geprüft ist der Ablauf mit nachgestellten Anbietern. Ein echter Lauf steht aus, er braucht eigene Zugänge und kostet Geld.

| Aufgabe (`--task`) | Fälle | Was an die Anbieter geht |
| --- | --- | --- |
| `agent` | 13 Prüfpunkte und 3 Aufgaben mit Quellen, dazu übernommene Fälle | Nur erfundene Vorschriften, Urteile und Abläufe |
| `prediction` | Neueste Fallsammlung | Sachverhalte veröffentlichter Urteile ohne Gericht und Aktenzeichen, dazu Gesetzestexte |

Die [Schadenauswertung](../schaden/schadenauswertung.md) hat eigene erfundene Prüffälle. An diesen Fällen lassen sich auch externe Modelle zum Vergleich messen. Arbeiten darf nur ein Modell auf dem eigenen Rechner, weil die Datenklasse andere Wege ausschließt.

### Starten

Ohne Kostengrenze zeigt der Befehl nur Umfang, geschätzte Kosten und fehlende Zugänge. Er sendet nichts:

```bash
python3 -m backend.jobs.ai_benchmark --task all
```

Zum Messen die Pakete installieren (`pip install -r requirements-ai.txt`) und unter **Technischer Arbeitsplatz → KI-Modelle** die externen Anbieter [einschalten](modellzugang.md#schalter). Mit Kostengrenze in US-Dollar misst der Befehl alle Modelle oder eine Auswahl. Zusätzlich gilt das [Monatsbudget](modellzugang.md#monatsbudget):

```bash
python3 -m backend.jobs.ai_benchmark --task agent --models claude-opus-5-6,gpt-6.2-sol --max-cost 10
```

| Variable | Inhalt |
| --- | --- |
| `ANTHROPIC_API_KEY` | Schlüssel für Anthropic. Alternativ `ANTHROPIC_AUTH_TOKEN` mit einem kurzlebigen Token, etwa `ANTHROPIC_AUTH_TOKEN=$(ant auth print-credentials --access-token)` nach `ant auth login` |
| `OPENAI_API_KEY` | Schlüssel für OpenAI |
| `GEMINI_API_KEY` | Schlüssel für Google |
| `MISTRAL_API_KEY` | Schlüssel für Mistral |

Schlüssel gehören nur in die Umgebung, nie ins Repository. Das Programm speichert sie nicht und gibt sie nicht aus.

Abgebrochene Messungen setzt derselbe Befehl fort.

### Modelle

Je Anbieter ein Spitzenmodell und ein kleineres (E54). Bei Anthropic ist das `claude-opus-5-6`, das teurere `claude-fable-5-2` entfällt damit. Namen, Preise und Trainingsstand stammen aus den Übersichten der Anbieter, geprüft am 31. Dezember 2026, Quellen im [Plan](../plaene/externe-modelle-plan.md#die-anbieter). Neue Modelle in `jobs/models/external.py` eintragen.

| Modell | US-Dollar je Million Tokens, Anfrage / Antwort | Trainingsstand | Geschätzt für `agent` |
| --- | --- | --- | --- |
| `claude-opus-5-6` | 4 / 20 | Oktober 2026 | 0,87 $ |
| `claude-sonnet-5-6` | 2 / 10 | Oktober 2026 | 0,43 $ |
| `gpt-6.3-astra` | 8 / 40 | 18. Mai 2026 | 1,73 $ |
| `gpt-6.2-sol` | 2 / 10 | 1. Juni 2026 | 0,43 $ |
| `gemini-4-carbon` | 4 / 20 | nicht angegeben | 0,87 $ |
| `gemini-helium` | 1,50 / 7,50 | nicht angegeben | 0,33 $ |
| `mistral-large-4-0` | 0,70 / 2,10 | nicht angegeben | 0,10 $ |
| `mistral-5-flash` | 0,21 / 0,60 | nicht angegeben | 0,03 $ |

Die Schätzung nimmt 2.500 Tokens je Antwort an. Dieser Wert ist nicht gemessen. Verlässlich ist die Kostengrenze: Vor jeder Anfrage muss auch der teuerste Fall noch hineinpassen. Für `gpt-6.3-astra` sind das gut 0,80 $ je Anfrage, eine kleinere Grenze lässt keine zu.

### Abnahme

- Messen gibt kein Modell frei. Prüffälle aus dem Benchmark zählen aber als Messung, auf deren Grundlage `legal` entscheiden kann. Die Urteilsvorhersage zählt dafür nicht.
- Ohne Kostengrenze wird nichts gesendet. Server und Tageslauf starten den Benchmark nie.
- Störungen, abgewiesene Anfragen und Antworten eines anderen Modells zählen nicht als falsche Antwort, sie brechen den Lauf ab. Überlastung wird bis zu dreimal wiederholt.
- Verweigerte und abgeschnittene Antworten zählen als nicht verwertbar, ihr Aufwand zählt zu den Kosten.
- Verglichen werden nur Messungen mit denselben Fällen und Regeln, je Modell die neueste.

### Ergebnis lesen

**Technischer Arbeitsplatz → KI-Modelle** zeigt je Aufgabe eine Rangliste. Maßstab ist das beste Frontier-Modell. Der Abstand zählt nur Fälle, die genau eines der beiden Modelle richtig hat. „Belegbar“ heißt: Der Unterschied ist mit weniger als 5 % Wahrscheinlichkeit Zufall (Vorzeichentest). Dafür braucht es mindestens sechs solche Fälle, alle in dieselbe Richtung.

- So wenige Prüffälle trennen starke Modelle vermutlich kaum. Der Vergleich zeigt vor allem, was einem kleinen Modell fehlt.
- **Frontier-Modelle können Urteile auswendig kennen.** Fast alle gespeicherten Urteile liegen vor ihrem Trainingsstand. Ihre Trefferquote ist deshalb womöglich zu hoch. Getrennt ausgewiesen sind spätere Urteile, davon gibt es bisher sehr wenige.
- Die Modelle laufen mit dem Aufwand `high`, nur `mistral-5-flash` ohne Angabe, weil die Dokumentation dort keine nennt. Der Name ist gleich, der tatsächliche Aufwand nicht unbedingt.
- Antworten schwanken zwischen Läufen. Vor einer Entscheidung mehrmals messen.
- Bei Anthropic steht die Höchstzahl von Listeneinträgen nur als Hinweis im Schema, weil die Schnittstelle die Vorgabe ablehnt.

### Daten und Entscheidung

`claude-opus-5-6` setzt voraus, dass Anthropic Anfragen 30 Tage aufbewahrt. OpenAI speichert Protokolle zur Missbrauchserkennung bis zu 30 Tage. Das Speichern der Antwort ist dort und bei Google abgeschaltet (`store: false`). Der Benchmark sendet nur erfundene oder veröffentlichte Texte. Prüfaufträge mit internen Abläufen gehen nur an ein zugeordnetes Modell auf einem [freigegebenen Weg](modellzugang.md#wege-freigeben), Kundendaten nie.

Seit Schritt 71 nutzt die Anbindung die offiziellen Pakete der Anbieter, freiwillig und nur für externe Modelle (E63). Der eigene Modellserver braucht weiter kein Paket. Aufbau und Gründe stehen unter [Modellzugang](modellzugang.md#aufbau).

Bewusst fehlt bei Anthropic der automatische Wechsel auf ein anderes Modell nach einer Verweigerung. Er würde ein anderes Modell messen.

## Modelle prüfen Modelle

Seit Schritt 65 testen sich Modelle gegenseitig, Konzept und Entscheidungen (E57 bis E59, E65) stehen im [KI-Zielbild](ki-zielbild.md#testkonzept-modelle-prüfen-modelle-vorschlag). Ein Lauf gilt für eine der beiden Aufgaben des Agenten, Prüfaufträge oder Interpretationen.

**Starten:** **Technischer Arbeitsplatz → KI-Modelle**, Abschnitt **Modelle prüfen Modelle**. Aufgabe, Modelle aus mindestens zwei Familien und eine Kostengrenze wählen. Familie ist der Anbieter, bei eigenen Modellen die Herkunft der Gewichte. Schalter und Monatsbudget gelten wie immer.

1. Die Modelle erzeugen zusammen 50 erfundene Fälle mit Wahrheitswert, Begründung und Zitat. Fälle, deren Zitat nicht wörtlich im Text steht, werden verworfen und ersetzt.
2. Modelle anderer Familien beantworten sie mit denselben Anweisungen wie der Agent, ohne Wahrheitswert und Begründung.
3. Jede Antwort wird sofort gespeichert. Ein unterbrochener Lauf lässt sich fortsetzen. Es läuft immer nur ein Lauf.
4. Abweichende Antworten und eine Stichprobe von 10 %, mindestens 5 bestandene Fälle, kommen zur Prüfung.

**Beurteilen:** **Rechtsdatenbank → Testfälle** (`/intern#/legal/testfaelle`), nur die Rolle `legal`. Zwei übereinstimmende Urteile entscheiden, sonst ein drittes. Niemand sieht die Urteile anderer. Ungeprüfte Fälle zählen mit dem Wahrheitswert des Erzeugers, verworfene nicht.

Die Ergebnisse je Modell nennen richtige, verwertbare und heikle Antworten, den Anteil ungeprüfter Fälle, Kosten und Dauer. **Ein Lauf gibt kein Modell frei.**

**Übernehmen:** Sind alle ausgewählten Fälle beurteilt, kann `legal` den Lauf auf derselben Seite in den Fallbestand der Aufgabe übernehmen. Ungeprüfte Fälle kommen mit (E65), verworfene nicht. Übernehmen und Zurückziehen beenden alle Messungen und Freigaben der Aufgabe.

Die Kostengrenze gilt für den Lauf, beim Fortsetzen abzüglich der gespeicherten Antworten. Das Erzeugen der Fälle zählt beim Fortsetzen nicht mit, das Monatsbudget erfasst es.

| Teil | Aufgabe |
| --- | --- |
| `modules/ai/cross_test.py` | Regeln `fallpruefung-v1`: Familien, Verteilung, Stichprobe, Urteile, Kennzahlen |
| `modules/law_compliance_reporting/legal/generated_cases.py` | Anfrage an den Erzeuger, Prüfung der Fälle |
| `jobs/cross_test.py` | Lauf im Hintergrund |
| `database/cross_test_store.py` | `data/cases.db`, nur ergänzend |
| `webapp/shared/cross-tests.mjs`, `webapp/internal-workspace/legal-test-cases.mjs` | Seiten |
| `tests/test_modelle_pruefen.py` | Tests mit nachgestellten Modellen |

API: `GET`/`POST /api/technical/cross-tests`, `POST /api/technical/cross-tests/{id}/resume`, `GET /api/internal/legal/test-cases`, `POST /api/internal/legal/test-cases/{id}`, `POST /api/internal/legal/test-runs/{id}/adoption` (`adopt`, `reason`, Rolle `legal`).

## Aufbau

| Baustein | Aufgabe |
| --- | --- |
| `modules/law_compliance_reporting/legal/agent.py` | Anweisungen, Schemas, Auswertung der Antworten, Regelversion `RULESET` |
| `modules/law_compliance_reporting/legal/agent_repository.py` | SQL für Aufträge, Läufe und Antworten |
| `modules/law_compliance_reporting/legal/model_cases.py` | Feste Prüffälle |
| `modules/law_compliance_reporting/legal/prediction.py` | Urteilsvorhersage: Regeln, Anfrage, Vergleichswerte, Kennzahlen |
| `modules/law_compliance_reporting/legal/prediction_repository.py` | SQL für Fallsammlungen und Läufe |
| `jobs/models/gateway.py`, `jobs/models/own_server.py` | [Gemeinsamer Modellzugang](modellzugang.md) und Adapter für den Modellserver |
| `jobs/legal_agent.py` | Abarbeitung und Befehl |
| `jobs/measurements.py`, `jobs/case_sets.py` | [Messung](modellzugang.md#messen-und-freigeben) und Fallbestand |
| `jobs/legal_prediction.py` | Befehl der Urteilsvorhersage |
| `modules/law_compliance_reporting/legal/benchmark.py` | Rangliste, Abstand zum Maßstab, Kosten |
| `jobs/models/external.py` | Adapter für Anthropic und OpenAI mit Kostengrenze |
| `jobs/ai_benchmark.py` | Befehl des Benchmarks |
| `webapp/internal-workspace/legal-agent.mjs` | Ansicht |
| `tests/test_ki_agent.py`, `tests/test_urteilsvorhersage.py`, `tests/test_ki_benchmark.py`, `tests/model_server.py` | Tests mit nachgestelltem Modellserver |

Wer Anweisungen oder Schemas ändert, erhöht `agent.RULESET`. Wer Prüffälle ändert, erhöht `model_cases.VERSION`, bei anderen Schwellen `modules/ai/measurement.RULES`. Wer Auswahl, Anfrage oder Auswertung der Urteilsvorhersage ändert, erhöht `prediction.RULESET` und legt eine neue Fallsammlung an.

| Tabelle | Inhalt |
| --- | --- |
| `legal_agent_orders` | Auftrag zu einem Prüfauftrag oder einer Vorschrift |
| `legal_agent_runs`, `legal_agent_results` | Lauf mit Modell und Regelversion, sein Ergebnis |
| `legal_agent_answers` | Jede Antwort mit Versuch, Ergebnis, Grund, Tokens und Dauer |
| `legal_model_checks` | Messungen vor Schritt 66, nur noch lesbar. Neue stehen in `ai.db` |
| `legal_prediction_sets`, `legal_prediction_cases`, `legal_prediction_provisions` | Fallsammlung mit Verweisen auf Urteile und Vorschriften, erwartetem Ausgang und Antwort des Wortzählers |
| `legal_prediction_runs`, `legal_prediction_answers`, `legal_prediction_results` | Lauf mit Modell und Trainingsstand, Vorhersagen und Kennzahlen |
| `legal_prediction_reasonings` | Begründungen des Modells |

Alle Einträge sind unveränderlich. Nur Begründungen zu einem zurückgezogenen Urteil werden gelöscht. Der Zustand eines Auftrags wird daraus abgeleitet. Die Vorgänge `agent_order`, `agent_run`, `model_check`, `prediction_set_creation` und `model_prediction` stehen im [Vorgangskatalog](../betrieb/vorgangskatalog.md).

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/internal/legal/agent` | Zustand und Zuordnung der Modelle, letzte Aufträge, Fallsammlungen und Vorhersagen |
| GET | `/api/internal/legal/predictions/{nr}` | Lauf der Urteilsvorhersage mit allen Fällen |
| POST | `/api/internal/legal/reviews/{nr}/agent` | Agent mit den Prüfpunkten eines Prüfauftrags beauftragen |
| POST | `/api/internal/legal/acts/{id}/provisions/{key}/agent` | Agent mit Interpretationen zu einer Vorschrift beauftragen |

## Entscheidung und Zielsystem

Der Agent hängt nur an der HTTP-Schnittstelle des Modellservers. Lokal, gemietet oder ein anderes Modell ändert die Einstellungen, nicht die Fachlogik. Aufträge liegen in SQLite und werden nacheinander bearbeitet. Eine eigene Warteschlange ist erst nötig, wenn gemessene Laufzeiten mehrere Modellserver verlangen. Dann ersetzt eine Zuteilung je Auftrag die Sperrdatei. Abnahme sind dieselben Tests, dazu gleichzeitige Bearbeitung ohne doppelte Vorschläge.

## Offen

- Erster [Benchmark](#benchmark-mit-frontier-modellen) mit echten Zugängen; über die Schwellen hinaus ist noch offen, wie nah ein eigenes Modell an den Maßstab kommen soll.
- Erste [Urteilsvorhersage](#urteilsvorhersage) mit einem echten Modell. Danach die Schwelle fachlich freigeben und entscheiden, ob sie Voraussetzung für Aufträge wird.
- Modell nach Messung, Rechner und Budget (E10d), vor einer Miete auch Standort und Vertrag.
- **Vor dem Einsatz mit echtem Modell:** den Vorgang „Lauf des KI-Agenten“ selbst per Prüfauftrag an KI-Verordnung und DSGVO prüfen, durch Menschen.
- Vorschläge für Einordnungen von Aufsichtspositionen fehlen noch. Der Entwicklungsplan nennt sie für Teil 7.
- Bei mehr als zwölf Quellen zu einer Vorschrift sieht das Modell nur eine Auswahl.
- Die Aufträge starten Menschen. Neue Urteile öffnen betroffene Interpretationen, beauftragen den Agenten aber nicht von selbst.
