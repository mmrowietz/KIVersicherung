# KI-Zielbild: lokale und externe Modelle im Vergleich

Zielbild zur Kritik, Eintrag `AP-49`. Den Stand je Schritt zeigt der [Projektstand](../projektstand.md). Ergänzt den [KI-Agenten der Rechtsdatenbank](ki-agent.md), die [KI-Beratung](ki-beratung-chatbot.md), die [Schadenauswertung](../schaden/schadenauswertung.md) und die [Leistungen aller Marktprodukte](../plaene/marktleistungen-plan.md).

## Zielbild

1. Wo ein lokales Modell vorgesehen ist, kann auch ein externes Modell von Anthropic, OpenAI, Google oder Mistral laufen, siehe [Plan für eigene und externe Modelle](../plaene/externe-modelle-plan.md). Welches Modell eine Anwendung nutzt, legt die Konfiguration fest, nicht der Programmcode.
2. Modelle werden nur gegeneinander verglichen, wenn ein Benchmark für das jeweilige Anwendungsgebiet vorliegt.
3. Benchmarks mit Ground Truth (geprüfte richtige Antworten) haben Vorrang. Wo es keine gibt oder sie nicht ausreichen, dienen die aktuellen Frontier-Modelle von OpenAI und Anthropic als Referenz.
4. Ein Modell übernimmt eine Aufgabe erst, wenn es die Messung besteht und die zuständige Stelle freigibt. Wie bisher schreibt es nur Entwürfe. Entscheidungen trifft eine Person oder eine Regel mit Protokoll.

## Anwendungsgebiete

| Gebiet | Vorhandene Grundlage | Ground Truth | Benchmark |
| --- | --- | --- | --- |
| Interpretation im Rechtsagenten | `pruefaelle-v1`: 13 Prüfpunkte, 3 Aufgaben, erfundenes Gesetz | Für Texttreue und Umgang mit Lücken ja, für juristisches Wissen nein | `pruefaelle-v1` ausbauen und Frontier-Referenz ergänzen |
| Urteilsvorhersage | Echte Urteile aus dem Bestand mit bekanntem Ausgang | Ausgang ja, Begründung nein | Ausgang als Ground Truth, Frontier-Referenz für Begründungen |
| Merkmale und Deckung aus Schadentexten (Schritt 26) | 44 feste Schadenfälle, fachlich noch ungeprüft | Nur mit fachlicher Prüfung | Fachprüfung, Frontier-Referenz |
| Nachrichten und Schreiben (Schritt 53) | 37 Nachrichten und 20 Schreiben, fachlich noch ungeprüft | Nur mit fachlicher Prüfung | Fachprüfung, Frontier-Referenz |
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
4. **Begutachten (E55, E65):** Jeden Fall mit abweichender Antwort prüfen zwei Personen, dazu eine Stichprobe der bestandenen Fälle. Sie sehen Fall, Wahrheitswert und alle Antworten und nennen die richtige Antwort oder verwerfen den Fall.
5. **Ungeprüfte Fälle zählen mit:** Bis eine Prüfung anders entscheidet, gilt der Wahrheitswert des Erzeugers.

**Regeln:**
- Ein Modell prüft nie seine eigenen Fälle. Die Fälle eines Modells gehen nur an die anderen.
- Die Fachperson sieht Fall, Wahrheitswert und Antwort gemeinsam. Eine Bewertung ohne diese drei ist keine. Die Bewertung der anderen Person sieht sie nicht.
- Testfälle enthalten keine echten Kundendaten (E53). Die Ausgangstexte sind öffentlich oder erfunden.
- Fehlerhafte Testfälle werden markiert und zählen nicht in der Messung.
- Jeder Lauf protokolliert Modell, Fassung, Testfall-Erzeuger, Datum und Ergebnis.

**Entschieden am 31. Dezember 2026:**
- **E57** *Wer erzeugt Fälle, wenn nur zwei Modelle verfügbar sind?* Jedes Modell prüft nur fremde Fälle. Mit nur einer Modellfamilie werden keine Fälle erzeugt.
- **E58** *Gleiche Modellfamilie?* Nein, weil Modelle derselben Familie gleiche Fehler machen können. Familie ist der Anbieter, bei eigenen Modellen die Herkunft der Gewichte.
- **E59** *Wie viele Fälle je Lauf?* Zunächst 50 Fälle je Anwendungsgebiet, danach nach Messbarkeit.

## Umsetzung

Schritte, Umbau und Abnahme stehen im [Plan für eigene und externe Modelle](../plaene/externe-modelle-plan.md#schritte). Der Benchmark aus Schritt 65 umfasst alle vier Anbieter, je mit Spitzenmodell und einem kleineren Modell nach E54. Schritt 65 legt je Gebiet Fälle, Bewertungsregeln und Ground Truth oder Frontier-Referenz fest.

## Entscheidungen

| Nr. | Frage | Antwort |
| --- | --- | --- |
| E53 | Dürfen echte Kundendaten an externe Modelle? | **Entschieden: Option A.** Nein, bis die Datenschutzprüfung vorliegt. Kundendaten bleiben bei lokalen oder gemieteten Modellen, die wir betreiben. Benchmarks nur mit öffentlichen oder erfundenen Fällen |
| E54 | Welche Frontier-Modelle dienen als Referenz? | **Entschieden:** Je Anbieter das aktuelle Spitzenmodell und ein kleineres Modell zum Kostenvergleich. Anthropic: `claude-opus-5-6` und `claude-sonnet-5-6`. OpenAI: aktuelles Spitzenmodell und ein kleineres, Kennung im Messprotokoll festhalten, weil die Liste bei der Messung geprüft wird. Modellkennung und Datum je Lauf festhalten |
| E55 | Wer bestätigt die Ground Truth? | **Entschieden:** Fachperson, bei Rechtsfragen die Rolle `legal`. Jeder Fall wird von zwei Personen geprüft, bei Abweichung entscheidet eine dritte |
| E65 | Welche Fälle werden geprüft, und was gilt ungeprüft? | **Entschieden:** Abweichungen und eine Stichprobe der bestandenen Fälle, angesetzt mit 10 % und mindestens 5 je Lauf. Ungeprüfte Fälle zählen mit. Ergänzt E55 |
| E56 | Welche Schwellen gelten für die Freigabe? | **Entschieden:** Richtige Ergebnisse mindestens 95 Prozent, verwertbare Antworten nach höchstens zwei Versuchen 99 Prozent, heikle Fälle 100 Prozent. Erfundene Angaben 0 Prozent. Der Frontier-Vergleich aus E54 ergänzt die Schwellen, ersetzt sie aber nicht. Seit Schritt 66 im Code als `modellfreigabe-v2`, siehe [Modellzugang](modellzugang.md#messen-und-freigeben) |
