# KI-Zielbild: lokale und externe Modelle im Vergleich

Stand 29. Dezember 2026. **Status: Zielbild zur Kritik, nicht freigegeben.** Eintrag `AP-49` der [Änderungsplanung](aenderungsplanung.md). Ergänzt den [KI-Agenten der Rechtsdatenbank](ki-agent.md), die [KI-Beratung](ki-beratung-chatbot.md), die [Schadenauswertung](schadenauswertung.md) und die [Leistungen aller Marktprodukte](marktleistungen-plan.md).

## Zielbild

1. Wo ein lokales Modell vorgesehen ist, kann auch ein externes Modell laufen, etwa von Anthropic oder OpenAI. Welches Modell eine Anwendung nutzt, legt die Konfiguration fest, nicht der Programmcode.
2. Modelle werden nur gegeneinander verglichen, wenn ein Benchmark für das jeweilige Anwendungsgebiet vorliegt.
3. Benchmarks mit Ground Truth (geprüfte richtige Antworten) haben Vorrang. Wo es keine gibt oder sie nicht ausreichen, dienen die aktuellen Frontier-Modelle von OpenAI und Anthropic als Referenz.
4. Ein Modell übernimmt eine Aufgabe erst, wenn es die Messung besteht und die zuständige Stelle freigibt. Wie bisher schreibt es nur Entwürfe. Entscheidungen trifft eine Person oder eine Regel mit Protokoll.

## Anwendungsgebiete

| Gebiet | Vorhandene Grundlage | Ground Truth | Benchmark |
| --- | --- | --- | --- |
| Interpretation im Rechtsagenten | `pruefaelle-v1`: 13 Prüfpunkte, 3 Aufgaben, erfundenes Gesetz | Für Texttreue und Umgang mit Lücken ja, für juristisches Wissen nein | `pruefaelle-v1` ausbauen und Frontier-Referenz ergänzen |
| Urteilsvorhersage | Echte Urteile aus dem Bestand mit bekanntem Ausgang | Ausgang ja, Begründung nein | Ausgang als Ground Truth, Frontier-Referenz für Begründungen |
| Merkmale aus Schadentranskripten (Schritt 26) | Feste Schadenfälle | Nur mit fachlicher Prüfung | Fachprüfung, Frontier-Referenz |
| Leistungen aus Bedingungen (AP-48, Schritt 61) | Musterantworten aus Schritt 60 | Ja, geprüfte Angaben | Musterantworten als Ground Truth |
| Auskunft im Chatbot (E26) | Fragen mit Quelle | Nein | Frontier-Referenz, Bewertung des Quellenbezugs durch Menschen |
| Aufbereitung für den Begründungskatalog (Schritt 45) | Begründungskatalog | Teilweise | Fachperson bewertet, Frontier-Referenz |

**Messgrößen** je Gebiet: richtige Angaben, übersehene Angaben, erfundene Angaben, Verwertbarkeit, Kosten, Antwortzeit, Datenweg. Eine erfundene Angabe oder ein erfundenes Zitat schließt ein Modell aus, unabhängig vom Rest.

## Grenzen der Frontier-Referenz

- Frontier-Ausgaben sind keine Wahrheit. Sie sind eine Vergleichsbasis. Abweicht ein lokales Modell, heißt das nicht automatisch, dass es falsch liegt, und umgekehrt.
- Gleiche Eingaben und gleiche Anweisungen für alle Modelle. Modellkennung und Datum werden festgehalten. Wegen der Zufallsschwankung laufen Fälle mehrfach.
- Modelle ändern sich. Jede Messung gilt nur für den gemessenen Stand und wird bei einem neuen Stand wiederholt.
- Kosten und Antwortzeiten sind Ergebnisse der Messung und keine Annahmen.

## Datenschutz und Recht (Voraussetzung)

- Keine Kundendaten an externe Anbieter, solange die Prüfung nicht abgeschlossen ist. Benchmarks arbeiten nur mit öffentlichen Texten, erfundenen oder pseudonymisierten Fällen.
- Vor jeder Nutzung mit echten Daten zu klären: Auftragsverarbeitung (Art. 28 DSGVO), Übermittlung in Drittländer (Art. 44 ff. DSGVO), Nutzungsbedingungen der Anbieter (werden Eingaben zum Training verwendet?) und Aufbewahrung beim Anbieter.
- Art. 22 DSGVO und die Pflicht zur Mitwirkung einer Person bleiben unverändert. Ein externes Modell ersetzt keine Person, wo das Gesetz sie verlangt.
- Schlüssel und Zugangsdaten gehören nicht ins Repository (`AGENTS.md`). Externe Nutzung kostet Geld und braucht ein Konto des Unternehmens.

## Testkonzept: Modelle prüfen Modelle (Vorschlag)

Steuerbar in der Webapp für alle KI-Funktionen, die ein Modell ausführen, etwa Rechtsagent, Schadenauswertung, Chatbot und Leistungsauszug.

1. **Testfälle erzeugen:** Jedes Modell erzeugt Testfälle zu einem Anwendungsgebiet. Zu jedem Fall liefert es den Wahrheitswert, also die erwartete Antwort, mit Begründung und Quelle.
2. **Wahrheitswerte verbergen:** Die Wahrheitswerte eines Modells bekommen die anderen Modelle nie zu sehen. Ein Modell bewertet den Fall, nicht den Wahrheitswert. Der Lauf speichert, welches Modell den Fall erzeugt hat.
3. **Prüfen:** Die zu testenden Modelle bekommen nur den Fall und beantworten ihn. Die App vergleicht die Antwort mit dem verborgenen Wahrheitswert.
4. **Fehler begutachten:** Weicht eine Antwort ab, bewertet eine Fachperson zwei Dinge: den Testfall selbst (ist er richtig und eindeutig?) und die Antwort (ist sie falsch?). Erst danach zählt der Fehler für die Freigabe (E56).

**Regeln:**
- Ein Modell prüft nie seine eigenen Fälle. Die Fälle eines Modells gehen nur an die anderen.
- Die Fachperson sieht Fall, Wahrheitswert und Antwort gemeinsam. Eine Bewertung ohne diese drei ist keine.
- Testfälle enthalten keine echten Kundendaten (E53). Die Ausgangstexte sind öffentlich oder erfunden.
- Fehlerhafte Testfälle werden markiert und zählen nicht in der Messung.
- Jeder Lauf protokolliert Modell, Fassung, Testfall-Erzeuger, Datum und Ergebnis.

**Offen, mit Empfehlung:**
- *Wer erzeugt Fälle, wenn nur zwei Modelle verfügbar sind?* Empfehlung: die Fälle des einen prüft das andere, und umgekehrt. Ein Modell, das sich selbst prüft, bleibt ausgeschlossen.
- *Gleiche Modellfamilie?* Empfehlung: Erzeuger und Prüfer aus verschiedenen Familien, weil Modelle derselben Familie gleiche Fehler machen können.
- *Wie viele Fälle je Lauf?* Empfehlung: zunächst 50 Fälle je Anwendungsgebiet, danach nach Messbarkeit.

## Umsetzung (Vorschlag)

1. **Modellschnittstelle:** Eine Schnittstelle für lokale und externe Modelle, Auswahl je Anwendung über Konfiguration. Protokoll mit Modell, Version, Eingaben-Prüfsumme, Ergebnis und Kosten. Modell: Opus 5.6, hoher Aufwand, weil Datenschutz und Fehlerfolgen betroffen sind.
2. **Benchmark-Rahmen:** Je Gebiet Fälle, Bewertungsregeln, Ground Truth oder Frontier-Referenz und Ergebnisse je Modell. Modell: Sonnet 5.6, mittlerer Aufwand, weil die Struktur bekannt ist.
3. **Messung und Freigabe je Anwendung:** Erst nach Messung und Freigabe durch die zuständige Stelle läuft ein Modell im Betrieb. Modell: Opus 5.6, hoher Aufwand, weil Freigaben Rechte betreffen.

## Entscheidungen (offen, mit Empfehlung)

| Nr. | Frage | Empfehlung |
| --- | --- | --- |
| E53 | Dürfen echte Kundendaten an externe Modelle? | **Entschieden: Option A.** Nein, bis die Datenschutzprüfung vorliegt. Kundendaten bleiben bei lokalen oder gemieteten Modellen, die wir betreiben. Benchmarks nur mit öffentlichen oder erfundenen Fällen |
| E54 | Welche Frontier-Modelle dienen als Referenz? | **Entschieden:** Je Anbieter das aktuelle Spitzenmodell und ein kleineres Modell zum Kostenvergleich. Anthropic: `claude-opus-5-6` und `claude-sonnet-5-6`. OpenAI: aktuelles Spitzenmodell und ein kleineres, Kennung im Messprotokoll festhalten, weil die Liste bei der Messung geprüft wird. Modellkennung und Datum je Lauf festhalten |
| E55 | Wer bestätigt die Ground Truth? | **Entschieden:** Fachperson, bei Rechtsfragen die Rolle `legal`. Jeder Fall wird von zwei Personen geprüft, bei Abweichung entscheidet eine dritte |
| E56 | Welche Schwellen gelten für die Freigabe? | **Entschieden:** Richtige Ergebnisse mindestens 95 Prozent, verwertbare Antworten nach höchstens zwei Versuchen 99 Prozent, heikle Fälle 100 Prozent. Erfundene Angaben 0 Prozent. Der Frontier-Vergleich aus E54 ergänzt die Schwellen, ersetzt sie aber nicht. Umsetzung im Code als neue Regelversion, bis dahin gelten die bisherigen Werte 80, 90, 100 |
