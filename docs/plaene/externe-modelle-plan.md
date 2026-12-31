# Plan: eigene und externe Modelle betreiben

Vorgabe vom 31. Dezember 2026, Eintrag `AP-51`. Den Stand je Schritt zeigt der [Projektstand](../projektstand.md). Der Plan setzt das [KI-Zielbild](../ki/ki-zielbild.md) um.

## Ziel

Jede KI-Anwendung des Projekts kann mit einem eigenen Modell oder mit einem externen Modell von **Anthropic, OpenAI, Google oder Mistral** laufen. Welches Modell arbeitet, wird in der Webapp je Anwendung eingestellt. Bisher dienten externe Modelle nur als Maßstab im Benchmark.

Die Zuordnung je Anwendung und die Freigabe der Wege sind seit Schritt 72 [umgesetzt](../ki/modellzugang.md#modelle-zuordnen), Messung und Freigabe je Anwendung seit Schritt 66 ([Beschreibung](../ki/modellzugang.md#messen-und-freigeben)).

**Unverändert bleibt:**

- Kundendaten gehen nicht an externe Anbieter, bis die Datenschutzprüfung vorliegt (E53).
- Ein Modell arbeitet erst nach bestandener Messung und Freigabe (E55, E56).
- Modelle schreiben Entwürfe. Es entscheidet eine Person oder eine feste Regel.
- Ohne Modell und ohne Ausgaben bleibt das Projekt voll nutzbar.

## Ausgangslage

Stand vor Schritt 64. Der gemeinsame Zugang ist inzwischen [umgesetzt](../ki/modellzugang.md).

| Baustein | Heute | Lücke |
| --- | --- | --- |
| `jobs/legal_model.py` | Ein eigener Server mit OpenAI-kompatibler Schnittstelle, eingestellt über `KIV_MODEL_*` | Gehört zum Rechtsagenten, nur ein Modell für alles |
| `jobs/reference_models.py` | Anthropic und OpenAI mit Kostengrenze je Lauf | Nur für den Benchmark. Google und Mistral fehlen |
| `jobs/legal_agent.py` | Einzige laufende KI-Anwendung | Fragt nur das eigene Modell |
| `legal_model_checks` | Messungen des Rechtsagenten | Freigabe gilt je Modell, nicht je Anwendung |
| Webapp | **Rechtsdatenbank → KI-Agent** | Keine Auswahl, keine Kosten, kein Blick auf andere Anwendungen |

## Die Anbieter

Geprüft an den Originalseiten am 31. Dezember 2026. Preise in US-Dollar je Million Tokens, Anfrage / Antwort. Vor Schritt 71 am selben Tag erneut geprüft.

| | Anthropic | OpenAI | Google | Mistral |
| --- | --- | --- | --- | --- |
| Schnittstelle | Messages | Responses | Interactions, `generateContent` gilt als [veraltet](https://ai.google.dev/gemini-api/docs/llms.txt) | Chat Completions |
| Festes Antwortschema | Ja | Ja | [Ja](https://ai.google.dev/gemini-api/docs/structured-output) | [Ja](https://docs.mistral.ai/inference/conversations/structured-output/custom) |
| Spitzenmodell | `claude-opus-5-6`, 4 / 20 | `gpt-6.3-astra`, 8 / 40 | `gemini-4-carbon`, 4 / 20 | `mistral-large-4-0`, 0,70 / 2,10 |
| Kleineres Modell | `claude-sonnet-5-6`, 2 / 10 | `gpt-6.2-sol`, 2 / 10 | `gemini-helium`, 1,50 / 7,50 | `mistral-5-flash`, 0,21 / 0,60 |
| Verarbeitung in der EU | [Direkt nicht](https://platform.claude.com/docs/en/manage-claude/data-residency), nur „global“ oder „USA“. Über [Google Cloud](https://docs.cloud.google.com/gemini/platform/resources/data-residency) möglich | [Ja](https://developers.openai.com/api/docs/guides/data-residency), eigenes EU-Projekt, Zugang über den Vertrieb, 10 % Aufschlag | Nur über [Google Cloud](https://docs.cloud.google.com/gemini/platform/resources/data-residency), dort ist `gemini-helium` nicht aufgeführt | [Ja](https://docs.mistral.ai/inference/regional-inference), `api.eu.mistral.ai`, 10 % Aufschlag |
| Aufbewahrung beim Anbieter | Opus 5.6 [30 Tage](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention), Ausnahme nur auf Antrag | Bis zu [30 Tage](https://developers.openai.com/api/docs/guides/your-data), Ausnahme nur auf Antrag | [Begrenzte Zeit](https://ai.google.dev/gemini-api/docs/zdr), ohne Zusage einer Frist | Verzicht [auf Antrag](https://docs.mistral.ai/admin/monitor-comply/zero-data-retention) |
| Zu beachten | Kein Verzicht auf Aufbewahrung ohne Eignung | Das Antwortschema fällt nicht unter die EU-Zusage | Für Nutzer in der EU nur [bezahlte Zugänge](https://ai.google.dev/gemini-api/terms). Antworten werden ohne `store: false` gespeichert | [Nutzung zum Training](https://help.mistral.ai/en/articles/455207-can-i-opt-out-of-my-input-or-output-data-being-used-for-training) im Konto abschalten |

**Folgen für den Entwurf:**

- **Weg und Modell trennen.** Dasselbe Modell kann über verschiedene Wege laufen, etwa Claude direkt oder über Google Cloud in der EU. Freigegeben wird die Verbindung aus Modell, Weg und Region.
- **Das Schema enthält nie Kundendaten.** OpenAI nimmt es von der EU-Zusage aus, Anthropic speichert es bis zu 24 Stunden zwischen.
- **Die Antwort muss das bestellte Modell nennen.** Google leitet Anfragen an ein abgekündigtes Modell automatisch auf ein anderes um. Ein anderes Modell wäre nicht gemessen.
- **Widerspruch in den Quellen:** Anthropic verlangt für Opus 5.6 überall 30 Tage Aufbewahrung. Google nennt für Claude Opus in der eigenen Cloud keine. Vor der Nutzung mit Kundendaten schriftlich klären.
- **Mistral** passt am leichtesten: gleiche Schnittstelle wie der eigene Server und offene Gewichte. Dasselbe Modell könnte extern erprobt und später selbst betrieben werden.

## Welche Daten wohin dürfen

Jede Anfrage trägt eine Datenklasse. Die Anwendung legt sie im Code fest, nicht die Einstellung. Der Modellzugang prüft sie vor dem Senden und lehnt im Zweifel ab.

| Datenklasse | Beispiele | Eigener Rechner | Gemieteter Rechner | Extern |
| --- | --- | --- | --- | --- |
| `public` | Gesetze, Urteile, Bedingungen anderer Versicherer, erfundene Testfälle | Ja | Ja | Ja, sobald eingerichtet |
| `internal` | Prozessbeschreibungen, Prüfaufträge | Ja | Ja | Ja, ohne Personenbezug und nur bei Zugängen ohne Training mit unseren Daten (E62) |
| `customer` | Schadenmeldungen, Nachrichten, Eingaben im Chatbot | Ja | Nach Prüfung von Standort und Vertrag | Erst nach Schritt 73 |
| `health` | Personenschäden, Gesundheitsangaben | Nein (E36) | Nein (E36) | Nein (E36) |

Eingaben auf der öffentlichen Website zählen als `customer`, weil Besucher dort Persönliches schreiben können.

| Anwendung | Datenklasse | Extern möglich |
| --- | --- | --- |
| Benchmark, Urteilsvorhersage | `public` | Mit Schritt 71 |
| Marktleistungen auslesen (61) | `public` | Mit Schritt 72, dazu die Rechtsfragen aus E50 |
| Rechtsagent: Interpretationen | `public` | Ja, nach Messung und Freigabe (66) |
| Rechtsagent: Prüfaufträge | `internal` | Ja, nach Messung und Freigabe (66) und auf einem freigegebenen Weg (E62) |
| Schadenauswertung (26), Fallaufbereitung (45), Post (53), Chatbot (33) | `customer`, teils `health` | Entwicklung mit erfundenen Fällen sofort, echter Einsatz erst nach Schritt 73 |

**Vorteil für die Reihenfolge:** Kein Vorhaben muss mehr auf den gemieteten Rechner (E10d) warten, um entwickelt und gemessen zu werden. Für echte Kundendaten braucht es weiterhin einen eigenen Rechner oder Schritt 73.

## Umbau des Backends

```text
Anwendung (Rechtsagent, Schaden, Chatbot, Markt)
  -> Modellzugang: Zuordnung, Datenklasse, Freigabe, Budget, Protokoll
     -> Adapter: eigener Server | Mistral | OpenAI | Anthropic | Google
```

| Baustein | Aufgabe |
| --- | --- |
| `modules/ai/contract.py` | Anfrage, Antwort, Datenklasse und Fehlerarten. Ohne Netz und Datenbank |
| `modules/ai/register.py` | Anbieter, Wege, Regionen, Modelle, Preise mit Prüfdatum. Anwendungen mit Datenklasse |
| `modules/ai/rules.py` | Regel `modellzugang-v4`: Darf diese Anwendung mit diesen Daten über diesen Weg fragen? |
| `database/ai_store.py` | Aufrufe, Kosten, Zuordnungen, Freigaben und Messungen |
| `jobs/models/` | Ein Adapter je Anbieter und der gemeinsame Aufruf `ask(application, request)` |

`legal_model.py` und `reference_models.py` gehen darin auf. Anwendungen kennen weder Anbieter noch Schlüssel.

**Regeln:**

- **Schlüssel** stehen nur in der Umgebung des Servers. Die Webapp zeigt, ob einer vorhanden ist, nimmt aber keinen entgegen. `KIV_MODEL_*` gilt weiter für den eigenen Server.
- **Feste Adressen:** Schlüssel und Texte gehen nur an die im Register genannte Adresse, ohne Weiterleitung.
- **Budget:** Vor jeder Anfrage muss der teuerste Fall noch in die Monatsgrenze passen, sonst wird nicht gesendet. Gleichzeitige Anfragen reservieren ihren Betrag vorher.
- **Ausfall:** Kein stiller Wechsel zu einem anderen Modell. Der Auftrag wartet oder läuft nach Regeln weiter. Ein Ersatzmodell ist nur erlaubt, wenn es für dieselbe Anwendung gemessen, freigegeben und eingetragen ist.
- **Keine Anfrage in einer Datenbanktransaktion.** Antworten dauern Minuten.
- **Unterschiede beim Schema** gleicht der Adapter aus. Die eigene Prüfung der Antwort bleibt maßgeblich.
- **Ohne Zugriff auf Werkzeuge.** Modelle bekommen weder Websuche noch Dateiablage des Anbieters.

**Daten**, alle historisiert und nur ergänzbar:

| Tabelle | Inhalt |
| --- | --- |
| `ai_path_reviews` | Prüfung je Weg und Region: Datenklassen, Vertrag, Aufbewahrung, Training, Person, gültig bis |
| `ai_assignments` | Modell je Anwendung, mit Person, Grund und Zeitpunkt |
| `ai_checks`, `ai_releases` | Messung und Freigabe je Anwendung, Modell und Weg |
| `ai_calls`, `ai_call_results` | Aufruf mit Anwendung, Datenklasse, Weg, bestelltem und geliefertem Modell, Prüfsumme der Eingabe, Tokens, Kosten, Dauer, Ergebnis. Zwei Tabellen, weil der Eintrag vor dem Senden entsteht |
| `ai_budgets` | Monatsgrenze mit Verlauf |

`ai_calls` enthält keine Texte. Eingaben und Antworten speichert die Anwendung mit ihren eigenen Löschfristen. Bestehende Messungen bleiben lesbar, gelten aber nur für den Rechtsagenten auf dem eigenen Server.

Neue Vorgänge im [Vorgangskatalog](../betrieb/vorgangskatalog.md): Weg prüfen, Modell zuordnen, Modell freigeben, Budget ändern. Die Datenbankspezifikation entsteht mit dem jeweiligen Schritt in `operations.py`.

## Umbau der Webapp

Neue Seite **Technischer Arbeitsplatz → KI-Modelle** (`/technik#/ai-models`):

Die Punkte 1 bis 5 sind umgesetzt, bei Punkt 3 fehlen die Messungen weiterer Anwendungen, die noch nicht umgesetzt sind. Die Urteilsvorhersage bleibt in der Rechtsdatenbank, weil sie auf Urteile verweist.

1. **Anwendungen:** je Anwendung das Modell, der Weg, die Datenklasse und der Zustand. Die Auswahl zeigt alle Modelle. Nicht wählbare sind gesperrt und nennen den Grund, etwa „nicht gemessen“, „kein Schlüssel“ oder „Rechtsprüfung offen“. Der eigene Rechner erscheint nur, wenn dort ein Modell läuft (E50).
2. **Wege:** je Anbieter Region, Aufbewahrung, Preis, Prüfdatum und ob ein Schlüssel vorhanden ist.
3. **Messungen:** Rangliste je Anwendung aus Schritt 65, daneben Kosten und Antwortzeit.
4. **Kosten:** Verbrauch im Monat gegen die Grenze, je Anwendung und Anbieter.
5. **API-Schalter (Schritt 71):** Ein Schalter im Technischen Arbeitsplatz schaltet den Zugriff auf die externen KI-APIs an oder aus. Auf „aus“ ist kein Aufruf an einen externen Anbieter möglich, auch nicht über die Schnittstelle oder einen Hintergrundlauf. Die Prüfung läuft vor jeder Anfrage und wird im Protokoll festgehalten. Jede Umschaltung speichert Person, Zeit und Grund. Standard ist „aus“. Der eigene Modellserver hat einen eigenen Schalter (E64). Umgesetzt, siehe [Modellzugang](../ki/modellzugang.md#schalter).

| Vorhandene Stelle | Änderung |
| --- | --- |
| Rechtsdatenbank | Neuer Abschnitt **KI-Wege** für die Rolle `legal`: prüfen, freigeben, widerrufen |
| Rechtsdatenbank → KI-Agent | Behält Aufträge und Protokoll, nennt Modell und Weg. Messungen ziehen auf die neue Seite |
| Automatische Abläufe | Zeigt je Ablauf mit KI das Modell und Ausfälle |
| Kundenportal, Einwilligung zur Sofortbearbeitung | Text nennt später Empfänger und Region. Ändert sich der Weg wesentlich, gilt die alte Einwilligung nicht dafür. Erst mit Schritt 73 |
| Hinweistexte hinter dem „i“ | Je Weg die offenen Rechtsfragen und Einschränkungen |

**Rollen:** `technical` ordnet Modelle zu, startet Messungen und bedient den API-Schalter. `legal` gibt Wege für Datenklassen frei. `management` legt das Budget fest. Niemand kann mit einer Rolle allein ein externes Modell für Kundendaten einschalten. Diese Seite ist die einzige im technischen Bereich, die etwas ändert.

## Schritte

| Schritt | Inhalt | Umfang | Braucht | Entscheidung | Modell und Aufwand |
| --- | --- | --- | --- | --- | --- |
| 64 | Gemeinsamer Modellzugang mit Datenklassen und Protokoll | L | – | E53 | Opus 5.6, hoch: Datenschutz hängt an dieser Stelle |
| 71 | Vier externe Anbieter anbinden, mit Monatsbudget und API-Schalter | L | 64 | E60, E61, E63, E64 | Opus 5.6, mittel: bekannte Muster, vier Schnittstellen. Der Schalter ist eine Prüfung vor jeder Anfrage. Wird das Budget nebenläufig falsch gezählt, auf hoch erhöhen |
| 65 | Benchmarks je Anwendung, Modelle prüfen Modelle | L | 71 | E54, E55, E57 bis E59, E65 | Sonnet 5.6, mittel |
| 72 | Seite „KI-Modelle“ ausbauen und Wege freigeben. Schalter, Budget und Anbieter zeigt sie seit Schritt 71 | L | 71 | E62 | Opus 5.6, mittel: Rechte und Sperrgründe |
| 66 | Messung und Freigabe je Anwendung, zuerst Rechtsagent | M | 65, 72 | E56 | Opus 5.6, hoch: Freigaben betreffen Rechte |
| 73 | Externe Wege für Kundendaten öffnen | M | 66 | E53 | Opus 5.6, hoch: braucht vorher Verträge und Rechtsprüfung |

Schritt 26 behält nur die Schadenauswertung. Der gemeinsame Modellzugang, der dort eingeplant war, ist jetzt Schritt 64. Die Schritte 33, 45, 53 und 61 bauen darauf auf.

### Abnahme

**64:** Der Rechtsagent arbeitet wie vorher, alle bisherigen Tests bestehen. Eine Anfrage ohne Datenklasse ist nicht möglich. Ein Test versucht für jede Anwendung den verbotenen Weg, nichts wird gesendet. Jeder Aufruf steht im Protokoll, auch der abgelehnte.

**71:** Alle vier Anbieter bestehen dieselben Tests mit nachgestellten Servern: Erfolg, Verweigerung, abgeschnittene Antwort, Überlastung, falsches Modell, unbekannter Aufbau. Kein Schlüssel erscheint in Protokoll, Fehlermeldung oder Webapp. Zwei gleichzeitige Anfragen überschreiten das Budget nicht. Die Tests brauchen weder Netz noch Konto. Der API-Schalter steht im Technischen Arbeitsplatz. Auf „aus“ scheitert jeder Aufruf eines externen Anbieters vor dem Senden, mit einem Eintrag im Protokoll. Ein Test schaltet aus und prüft jeden der vier Wege. Ein Test prüft, dass ein Schalterwechsel während einer laufenden Anfrage die nächste Anfrage sperrt. Der eigene Modellserver hat einen zweiten Schalter, der nur ihn sperrt. Standard für beide „aus“.

**65:** Gilt zunächst für die beiden Aufgaben des Rechtsagenten, die schon mit Modellen arbeiten. Ein Lauf startet aus der Webapp mit Kostengrenze und erzeugt 50 Fälle. Kein Modell bekommt Fälle der eigenen Familie oder einen Wahrheitswert. Mit nur einer Familie startet kein Lauf. Jede Antwort wird sofort gespeichert, ein abgebrochener Lauf geht weiter. Abweichungen und die Stichprobe kommen zur Prüfung an zwei Personen mit der Rolle `legal`, bei Uneinigkeit entscheidet eine dritte. Ergebnisse je Modell nennen richtige, verwertbare und heikle Antworten, Kosten, Dauer und den Anteil ungeprüfter Fälle. Ein Lauf gibt kein Modell frei. Umgesetzt am 31. Dezember 2026. Nicht enthalten: Anwendungen ohne eigenes Modell (Schadenauswertung, Chatbot, Leistungsauszug), sie erhalten ihre Fälle mit ihrer Umsetzung.

**72:** Ein nicht freigegebener Weg lässt sich weder in der Webapp noch über die Schnittstelle wählen. Der API-Schalter aus Schritt 71 wirkt vor der nächsten Anfrage. Jede Änderung nennt Person, Zeit und Grund. Umgesetzt am 31. Dezember 2026. Nicht enthalten: Messungen aus der Webapp starten (Schritt 65) und Text der Einwilligung im Kundenportal (Schritt 73).

**66:** Kein Modell arbeitet unter den Schwellen aus E56. Ein neues Modell, ein anderer Weg oder neue Fälle verlangen eine neue Messung. Im Einzelnen, vor der Umsetzung festgehalten:

- **Je Anwendung:** Prüfaufträge und Interpretationen werden getrennt gemessen und freigegeben. Eine Messung gilt für Anwendung, Weg, Modell, Regelversion des Agenten, Fallbestand und Version der Schwellen.
- **Schwellen:** 95 Prozent richtig, 99 Prozent verwertbar nach höchstens zwei Versuchen, 100 Prozent der heiklen Fälle, keine erfundene Angabe. Ein erfundenes Zitat zählt auch dann, wenn der zweite Versuch es korrigiert.
- **Zwei Rollen:** `technical` misst und ordnet zu, `legal` gibt frei und widerruft. Ohne Freigabe geht keine Anfrage der Anwendung hinaus, geprüft vor jeder Anfrage und jeder Wiederholung.
- **Ende der Freigabe:** Neue Regeln, neue Fälle oder eine spätere nicht bestandene Messung beenden sie von selbst. Danach braucht es eine neue Messung und eine neue Freigabe.
- **Kein Schönmessen:** Die Freigabe zeigt, wie oft auf derselben Grundlage gemessen wurde. Eine unterbrochene Messung wird fortgesetzt, nicht verworfen.
- **Externe Modelle** arbeiten unter denselben Bedingungen wie das eigene. Interne Angaben brauchen zusätzlich den freigegebenen Weg.
- **Erzeugte Fälle (E65)** gehören erst zum Bestand, wenn alle ausgewählten Fälle eines Laufs beurteilt sind und `legal` den Lauf übernimmt. Verworfene Fälle fehlen, ungeprüfte zählen mit. Kein Modell bekommt Fälle der eigenen Familie.
- **Ein erschöpftes Monatsbudget** lässt Aufträge warten und nicht scheitern.

Umgesetzt am 31. Dezember 2026, geprüft mit nachgestellten Modellen. Frühere Messungen gelten nicht mehr. Nicht enthalten: Anwendungen ohne eigene Prüffälle, für sie arbeitet kein Modell.

**73:** Für jeden geöffneten Weg liegen Vertrag, Region, Aufbewahrung und Rechtsprüfung vor. Läuft eine Prüfung ab, schließt sich der Weg von selbst.

## Rechtliche Prüfung vor Schritt 73

Von der Rolle `legal` oder anwaltlich zu klären. Die Liste ist keine Rechtsberatung:

- Auftragsverarbeitung (Art. 28 DSGVO), Drittlandübermittlung (Art. 44 ff. DSGVO) und Folgenabschätzung (Art. 35 DSGVO)
- Ausgliederung (§ 32 VAG) sowie Verträge und Register für IT-Dienstleister (Art. 28 bis 30 der DORA-Verordnung (EU) 2022/2554)
- Information der Kunden über Empfänger (Art. 13 DSGVO), Kennzeichnung im Chatbot (Art. 50 KI-Verordnung)
- Wirkung auf die [Gutachten](../recht/automatisierungsgutachten.md) zu KI-Abläufen

## Entscheidungen

| Nr. | Frage | Antwort |
| --- | --- | --- |
| E60 | Welche Zugangswege je Anbieter? | **Entschieden:** Zuerst die direkten Schnittstellen aller vier, nur für `public` und `internal`. Für Kundendaten später nur Wege mit Verarbeitung in der EU: OpenAI EU, Mistral EU, Google Cloud EU für Gemini und Claude |
| E61 | Wie hoch ist die Monatsgrenze für externe Modelle? | **Entschieden:** 25 $ für alle Anbieter zusammen, danach harte Sperre. Ein Lauf der 16 Prüffälle war für vier Modelle auf zusammen rund 5 $ geschätzt |
| E62 | Dürfen interne Prozessbeschreibungen an externe Anbieter? | **Entschieden:** Ja, ohne Personenbezug und nur bei Zugängen ohne Training mit unseren Daten |
| E63 | Offizielle Pakete der Anbieter oder weiter die Standardbibliothek? | **Entschieden:** Offizielle Pakete, aber freiwillig: Sie werden nur für eingerichtete Anbieter gebraucht. Sie übernehmen Anmeldung, Wiederholung und laufende Ausgabe. Vorbild ist das ebenfalls freiwillige PDF-Paket. Nachteil: bis zu vier weitere Abhängigkeiten, die gepflegt werden müssen |
| E64 | Gilt der API-Schalter auch für den eigenen Modellserver? | **Entschieden:** Nein. Der API-Schalter sperrt nur die externen Anbieter. Der eigene Modellserver bekommt einen eigenen Schalter. Standard für beide bleibt „aus“ |

## Übergangslösung

| Heute | Ziel | Auslöser |
| --- | --- | --- |
| Schlüssel in der Umgebung | Geheimnisverwaltung mit Rotation | Öffentlicher Betrieb oder mehr als ein Server |
| Budget und Protokoll in SQLite | Zentrale Datenbank des Zielbetriebs | Mehrere Serverprozesse |
| Aufträge nacheinander | Warteschlange mit Zuteilung je Modell | Gemessene Wartezeiten |

Betroffen sind `ai_store.py` und die Adapter. Zu übernehmen sind Zuordnungen, Freigaben, Messungen, Aufrufe und Budgets mit ihrem Verlauf. Abnahme: dieselben Tests, dazu gleichzeitige Anfragen ohne Überschreitung des Budgets.

## Risiken

- **Modelle verschwinden.** Anbieter kündigen Modelle ab. Ein Ersatz muss neu gemessen werden, deshalb zeigt die Seite angekündigte Abschaltungen.
- **Preise und Bedingungen ändern sich.** Jeder Weg trägt ein Prüfdatum. Nach sechs Monaten fordert die Seite eine neue Prüfung.
- **Googles Schnittstelle** steht noch unter `v1beta` und kann sich ändern. Betroffen wäre nur ein Adapter.
- **Anweisungen in Texten** können jedes Modell beeinflussen. Schutz bieten die Prüfung der Antwort und fehlende Rechte, nicht die Wahl des Anbieters.
