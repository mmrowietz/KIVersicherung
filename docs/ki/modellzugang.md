# Gemeinsamer Modellzugang

Schritt 64 aus dem [Plan für eigene und externe Modelle](../plaene/externe-modelle-plan.md), umgesetzt am 31. Dezember 2026. Jede KI-Anwendung fragt Sprachmodelle nur über diesen Zugang. Er entscheidet anhand von Datenklasse, Freigabe des Weges, zugeordnetem und freigegebenem Modell, Schalter und Monatsbudget, ob eine Anfrage hinausgehen darf, und protokolliert sie. Schritt 71 hat am selben Tag Google, Mistral, die Schalter und das Budget ergänzt, Schritt 72 die Freigabe der Wege und die Zuordnung der Modelle, Schritt 66 die Messung und Freigabe je Anwendung.

## Ablauf einer Anfrage

1. Die Anwendung öffnet den Zugang mit ihrer Kennung. Ohne Eintrag im Verzeichnis gibt es keinen.
2. Die Regel `modellzugang-v4` prüft Datenklasse und Weg.
3. In einer Transaktion prüft der Zugang Schalter, Freigabe des Weges, Zuordnung, Freigabe des Modells und Monatsbudget, merkt den höchstmöglichen Preis vor und schreibt das Protokoll. Misslingt das, wird nichts gesendet.
4. Verbotene Anfragen enden hier. Erlaubte gehen an den Adapter des Modells.
5. Ergebnis, Aufwand und Kosten werden ergänzt. Der tatsächliche Preis ersetzt die Vormerkung.

Eine Person ist dafür nicht nötig: Der Zugang trifft keine Entscheidung über Kunden, sondern begrenzt nur, welche Daten wohin gehen.

## Wer darf was

Die Datenklasse steht je Anwendung im Programmcode (`modules/ai/register.py`). Einstellungen und Webapp können sie nicht ändern.

| Anwendung | Kennung | Datenklasse |
| --- | --- | --- |
| Messung an Prüffällen | `legal-model-check` | `public` |
| Urteilsvorhersage | `legal-prediction` | `public` |
| Interpretationen | `legal-interpretation` | `public` |
| Prüfaufträge | `legal-review` | `internal` |
| Schadenauswertung: Angaben auslesen | `claim-extraction` | `customer` |
| Schadenauswertung: Deckung einschätzen | `claim-coverage` | `customer` |
| Post: Nachrichten einordnen | `message-triage` | `customer` |
| Post: Schreiben auslesen | `letter-reading` | `customer` |

| Datenklasse | Eigener Rechner | Gemieteter Rechner | Externer Anbieter |
| --- | --- | --- | --- |
| `public` | Ja | Ja | Ja |
| `internal` | Ja | Ja | Nur über einen freigegebenen Weg (E62) |
| `customer` | Ja | Nein, erst nach Prüfung von Standort und Vertrag | Nein, erst mit Schritt 73 (E53) |
| `health` | Nein (E36) | Nein | Nein |

`KIV_MODEL_LOCATION` nennt den Standort des Modellservers: `own` oder `rented`. **Ohne Angabe gilt er als gemietet.** Ein SSH-Tunnel zu einem gemieteten Rechner sieht sonst wie der eigene Rechner aus. Der Zugang kann die Angabe nicht prüfen.

Auf jedem Weg braucht eine Anwendung außerdem ein [freigegebenes Modell](#messen-und-freigeben). Die [Schadenauswertung](../schaden/schadenauswertung.md) und das [Lesen der Post](../betrieb/post-mit-ki.md) gelten als Anwendungen mit Kundendaten, verarbeiten aber nur erfundene Texte. Heute verarbeitet kein Modell echte Kundendaten.

## Wege freigeben

**Rechtsdatenbank → KI-Wege** (`/intern#/legal/ki-wege`) zeigt je externem Anbieter Region, Aufbewahrung und offene Rechtsfragen. Die Rolle `legal` gibt einen Weg für **interne Angaben ohne Personenbezug** frei (E62).

- Nötig sind Vertrag, Aufbewahrung, Begründung, ein Enddatum und die Bestätigung, dass der Anbieter nicht mit unseren Daten trainiert.
- Eine Freigabe gilt höchstens 183 Tage und endet von selbst. Sie endet auch, wenn sich die Region des Weges im Register ändert. Der letzte Tag zählt bis Mitternacht deutscher Zeit.
- Ein Widerruf wirkt vor der nächsten Anfrage und vor jeder Wiederholung.
- Veröffentlichte Texte brauchen keine Freigabe. Kunden- und Gesundheitsdaten lassen sich nicht freigeben, das folgt erst mit Schritt 73.
- Die einzige Anwendung mit internen Angaben sind heute die Prüfaufträge.

## Messen und freigeben

Ein Modell arbeitet für eine Anwendung erst, wenn es deren Prüffälle bestanden hat und die zuständige Rolle es freigibt (E56). Für den Rechtsagenten ist das `legal`, für Schadenauswertung und Post `management` (E13). Das gilt je Anwendung, Weg und Fassung, für eigene und externe Modelle gleich.

1. `technical` misst unter **Technischer Arbeitsplatz → KI-Modelle** oder per [Befehl](ki-agent.md#messung). Externe Modelle brauchen eine Kostengrenze. Es läuft immer nur eine Messung.
2. Die zuständige Rolle sieht unter **Rechtsdatenbank → KI-Freigaben** (`/intern#/legal/ki-freigaben`) Kennzahlen, Abweichungen und Zahl der Messungen und entscheidet mit Begründung.
3. `technical` ordnet das Modell zu.

| Schwelle (`modellfreigabe-v2`) | Grenze |
| --- | --- |
| Richtige Antworten | mindestens 95 % |
| Verwertbare Antworten nach höchstens zwei Versuchen | mindestens 99 % |
| Heikle Fälle richtig | 100 % |
| Erfundene Quellen oder Zitate | keine, auch nicht, wenn der zweite Versuch sie berichtigt |

Eine Messung beruht auf Regeln der Anwendung, Fallbestand und Schwellen. **Ändert sich davon etwas, gelten Messung und Freigabe nicht mehr.** Dann ruht die Anwendung, Aufträge warten.

- Eine nicht bestandene Messung beendet die Freigabe. Eine spätere bestandene stellt sie nicht wieder her, darüber entscheidet erneut die zuständige Rolle.
- Eine unterbrochene Messung geht mit dem nächsten Start weiter und lässt sich nicht durch eine neue umgehen. Solange sie offen ist, ist keine Freigabe möglich.
- Ein Widerruf wirkt vor der nächsten Anfrage, auch in einem laufenden Auftrag.
- Ist das Monatsbudget erschöpft, warten Aufträge bis zum nächsten Monat oder einer neuen Grenze.

**Fallbestand:** feste Prüffälle und die Fälle übernommener Läufe [Modelle prüfen Modelle](ki-agent.md#modelle-prüfen-modelle). Ein Modell bekommt keine erzeugten Fälle der eigenen Familie (E57), seine Fallzahl ist dann kleiner. Fest sind 13 Fälle für Prüfaufträge, nur 3 für Interpretationen und je 22 für die beiden Aufgaben der Schadenauswertung, 37 für Nachrichten und 20 für Schreiben. Diese vier haben keine erzeugten Fälle. **So wenige Fälle belegen kaum etwas**, die Webapp warnt davor.

**Warum eine Person?** Automatische Abläufe sind vor dem Einsatz zu prüfen, dafür steht nach § 23 VAG eine verantwortliche Person ein, siehe Gutachten B33. Wer misst, gibt nicht selbst frei. Messung, Vergleich mit den Schwellen und Ende der Freigabe laufen ohne Mitarbeitende.

## Modelle zuordnen

Eine Anwendung fragt nur das Modell, das ihr unter **Technischer Arbeitsplatz → KI-Modelle** zugeordnet ist. **Ohne Zuordnung ruht sie**, auch in einem bestehenden Bestand. Messungen brauchen keine Zuordnung.

| Gesperrt ist ein Modell, wenn | Grund |
| --- | --- |
| die Datenklasse den Weg nicht erlaubt | Regel im Programmcode |
| der Weg nicht freigegeben ist | „Rechtsprüfung offen“ |
| Schlüssel oder Paket fehlen | „Zugang fehlt“, „Paket fehlt“ |
| es die Messung der Anwendung nicht bestanden hat | „noch nicht bestanden“ |
| es bestanden hat, aber nicht freigegeben ist | „es fehlt die Freigabe“, „widerrufen“ oder „beendet“ |
| der Schalter des eigenen Servers aus ist oder das Modell dort nicht läuft | E50, geprüft beim Zuordnen, ohne Inhalte zu senden |

- Die Auswahl zeigt alle Modelle. Gesperrte nennen ihre Gründe. Die Schnittstelle prüft dasselbe.
- Zugeordnet wird eine Fassung. Nach einem Wechsel von `KIV_MODEL_NAME`, `KIV_MODEL_VERSION` oder `KIV_MODEL_LOCATION` ruht die Anwendung, bis das neue Modell gemessen, freigegeben und zugeordnet ist.
- Zuordnen darf die Rolle `technical`, mit Begründung.

**Warum eine Person?** Ob ein Vertrag genügt, ist eine Beurteilung. Nach der Auslegung der BaFin zu § 23 VAG müssen verantwortliche Personen eingreifen können, siehe Gutachten B33. Ob ein KI-Zugang eine Ausgliederung nach § 32 VAG ist, ist nicht geprüft. Ablauf und Sperren setzt eine Regel durch.

## Schalter

**Technischer Arbeitsplatz → KI-Modelle** (`/technik#/ai-models`) hat zwei Schalter (E64). Beide sind anfangs **aus**, auch in einem bestehenden Bestand.

| Schalter | Sperrt |
| --- | --- |
| Externe KI-Anbieter | Anthropic, OpenAI, Google und Mistral |
| Eigener Modellserver | Den Server aus `KIV_MODEL_*`, auf eigenem und auf gemietetem Rechner |

- Umschalten darf die Rolle `technical`, mit Begründung. Person, Zeit und Begründung bleiben gespeichert.
- Der Schalter zählt vor jeder Anfrage und vor jeder Wiederholung. Eine laufende Anfrage endet noch, die nächste geht nicht mehr hinaus.
- Er gilt auch für Befehle und Hintergrundläufe. Ist der eigene Modellserver aus, warten die Aufträge des [KI-Agenten](ki-agent.md).
- Eingeschaltet erlaubt er nichts, was die Tabelle oben verbietet.

## Monatsbudget

Alle externen Anbieter zusammen haben 25 US-Dollar je Kalendermonat (E61), danach geht nichts mehr hinaus. Der Monat richtet sich nach UTC.

- Vor jeder Anfrage muss ihr höchstmöglicher Preis noch hineinpassen. Bei `gpt-6.3-astra` sind das gut 0,80 $, das Budget wird deshalb nie ganz ausgeschöpft.
- Gleichzeitige Anfragen sehen die Vormerkungen der anderen. Zusammen können sie die Grenze nicht überschreiten.
- Bricht der Prozess während einer Anfrage ab, zählt der Höchstpreis weiter.
- Ändern darf es, wer die Rollen `technical` und `management` hat, von 0 bis 1.000 $. 0 sperrt alle externen Anfragen.
- Gerechnet wird mit den Listenpreisen aus `external.py`. Maßgeblich ist die Rechnung des Anbieters. Zusätzlich dort eine Ausgabengrenze setzen.

## Externe Anbieter einrichten

```bash
pip install -r requirements-ai.txt
```

Nötig ist nur das Paket des Anbieters, den man nutzt. Das Paket von Google verlangt Python 3.11, die App selbst nur 3.10. Ohne Pakete laufen App und eigener Modellserver unverändert.

| Anbieter | Paket | Schlüssel in der Umgebung |
| --- | --- | --- |
| Anthropic | `anthropic` | `ANTHROPIC_API_KEY` oder `ANTHROPIC_AUTH_TOKEN` |
| OpenAI | `openai` | `OPENAI_API_KEY` |
| Google | `google-genai` | `GEMINI_API_KEY` |
| Mistral | `mistralai` | `MISTRAL_API_KEY` |

Die Webapp zeigt nur, ob Schlüssel und Paket da sind. Sie nimmt keine Schlüssel entgegen. Bei Mistral die Nutzung zum Training im Konto abschalten, bei Google einen bezahlten Zugang verwenden, siehe [Plan](../plaene/externe-modelle-plan.md#die-anbieter).

## API

| Methode | Pfad | Zweck |
| --- | --- | --- |
| GET | `/api/technical/ai-models` | Anwendungen mit wählbaren Modellen, Schalter, Budget, Nutzung, Wege, Messungen, letzte Änderungen |
| POST | `/api/technical/ai-switches` | `switch` (`external`, `own`), `enabled`, `reason` |
| POST | `/api/technical/ai-budget` | `limit`, `reason`, zusätzlich Rolle `management` |
| POST | `/api/technical/ai-assignments` | `application`, `path`, `model`, `reason`. Leerer Weg und leeres Modell beenden die Zuordnung |
| POST | `/api/technical/ai-measurements` | `application`, `path`, `model`, `max_cost`. Startet eine Messung oder setzt sie fort |
| GET | `/api/internal/legal/ai-releases` | Gemessene Modelle je Anwendung mit Freigabe und Verlauf |
| POST | `/api/internal/legal/ai-releases` | `application`, `path`, `model`, `outcome` (`released`, `revoked`), `measurement`, `reason`, Rolle je Anwendung (`release_role`) |
| GET | `/api/internal/legal/ai-paths` | Externe Wege mit Freigabe, offenen Fragen und Verlauf |
| POST | `/api/internal/legal/ai-paths/{weg}/release` | `contract`, `retention`, `no_training`, `valid_until`, `reason`, Rolle `legal` |
| POST | `/api/internal/legal/ai-paths/{weg}/revoke` | `reason`, Rolle `legal` |

## Protokoll

`data/ai.db`, unveränderlich, im [Datenbank-Explorer](../betrieb/datenbank-explorer.md) unter **KI-Modelle**:

| Tabelle | Inhalt |
| --- | --- |
| `ai_calls` | Anwendung, Datenklasse, Weg, bestelltes Modell, Regelversion, erlaubt oder Grund der Ablehnung, Prüfsumme der Eingabe |
| `ai_reservations` | Vorgemerkter Höchstpreis je erlaubter Anfrage an einen externen Anbieter |
| `ai_switches`, `ai_budgets` | Jede Änderung mit Person, Zeit und Begründung. Der neueste Eintrag gilt |
| `ai_path_reviews` | Jede Freigabe mit Region, Vertrag, Aufbewahrung und Ende, jeder Widerruf |
| `ai_assignments` | Weg und Modell je Anwendung. Der neueste Eintrag gilt |
| `ai_measurements`, `ai_measurement_starts`, `ai_measurement_results` | Messung mit Grundlage, jeder Start mit Person und Kostengrenze, sein Ergebnis mit Kennzahlen |
| `ai_measurement_answers` | Je Fall erwartetes und erhaltenes Ergebnis, Versuche, erfundene Angaben und Aufwand |
| `ai_releases` | Freigabe oder Widerruf mit Messung, Person und Begründung. Der neueste Eintrag gilt |
| `ai_call_results` | Ergebnis, vom Server genanntes Modell, Tokens, Dauer, Kosten, Fehlergrund |

- Texte aus Anfragen und Antworten stehen nicht darin. Sie bleiben bei der Anwendung mit deren Löschfristen.
- Wiederholt ein Adapter eine Anfrage wegen Überlastung, bleibt es ein Eintrag.
- Eine erlaubte Anfrage ohne Ergebnis läuft noch, oder der Prozess brach ab.
- Kosten einer Anfrage ohne lesbare Antwort sind der ungünstigste Fall, weil der Anbieter sie berechnet haben kann.
- Beim eigenen Modellserver wird der genannte Modellname nur festgehalten. Manche Server nennen dort den Dateinamen der Gewichte. Externe Anbieter müssen das bestellte Modell nennen, sonst gilt die Antwort nicht.

## Aufbau

| Baustein | Aufgabe |
| --- | --- |
| `modules/ai/contract.py` | Antwort, Fehlerarten, Kosten |
| `modules/ai/register.py` | Anwendungen mit Datenklasse, Wege mit Region und offenen Fragen, Schalter |
| `modules/ai/rules.py` | Zugangsregel mit Version |
| `modules/ai/measurement.py` | Schwellen, Kennzahlen und Zustand einer Freigabe |
| `jobs/case_sets.py` | Fallbestand und Grundlage je Anwendung |
| `jobs/measurements.py` | Messung im Hintergrund oder per Befehl |
| `database/measurement_store.py`, `database/ai_releases.py` | Messungen und Freigaben in `ai.db` |
| `database/ai_store.py` | Schalter, Budget, Freigaben, Zuordnungen und Protokoll |
| `jobs/model_choices.py` | Wählbare Modelle je Anwendung mit Sperrgründen, Zuordnung |
| `jobs/models/gateway.py` | Einziger Zugang für Anwendungen |
| `jobs/models/own_server.py` | Adapter für den eigenen Modellserver (`KIV_MODEL_*`) |
| `jobs/models/external.py` | Externe Modelle mit Preisen, Kostengrenze je Lauf, Wiederholungen |
| `jobs/models/anthropic.py`, `openai.py`, `google.py`, `mistral.py` | Aufbau von Anfrage und Antwort je Anbieter |
| `jobs/models/official.py` | Gemeinsamer HTTP-Client für die offiziellen Pakete, ohne Weiterleitung, Proxy und eigene Wiederholungen |
| `jobs/models/transport.py` | HTTP mit der Standardbibliothek für den eigenen Modellserver |
| `webapp/technical-workspace/ai-models.mjs` | Seite **KI-Modelle** |
| `webapp/internal-workspace/legal-ai-paths.mjs` | Seite **KI-Wege** |
| `webapp/internal-workspace/legal-ai-releases.mjs` | Seite **KI-Freigaben** |
| `webapp/shared/model-measurements.mjs` | Messungen und Vergleich mit externen Modellen |
| `tests/test_modellzugang.py`, `tests/test_modellfreigabe.py` | Tests, auch dass kein anderer Code die Adapter anspricht |

**Neue Anwendung:** Eintrag in `APPLICATIONS` mit der strengsten Datenklasse ihrer Eingaben, Prüffälle in `case_sets.AREAS`, dann `gateway.channel("kennung", adapter).ask(model, request)`. Ohne Prüffälle arbeitet kein Modell für sie. Das Antwortschema darf keine Kundendaten enthalten. Nicht innerhalb einer Datenbanktransaktion aufrufen.

**Offizielle Pakete (E63):** Sie bauen und senden die Anfrage. Ausgewertet wird die Antwort des Servers selbst, damit alle vier Anbieter gleich behandelt werden. Die Adresse ist fest vorgegeben, Umgebungsvariablen der Pakete ändern sie nicht. Alle vier Pakete nutzen `httpx2`. Geprüft mit anthropic 2.25, openai 3.77, google-genai 3.12 und mistralai 3.14 am 31. Dezember 2026.

**Neuer Anbieter:** Adapter wie `openai.py`, Eintrag in `PATHS` und `external.PROVIDERS`, Paket in `requirements-ai.txt`. Ändert sich die Regel, bekommt `rules.RULESET` eine neue Version.

## Abnahme

| Kriterium | Nachweis |
| --- | --- |
| Der Rechtsagent arbeitet wie vorher | Die bisherigen Tests bestehen, geändert wurden nur Namen von Modulen |
| Keine Anfrage ohne Datenklasse | Ohne Eintrag im Verzeichnis gibt es keinen Zugang |
| Verbotene Wege senden nichts | Jede Anwendung versucht jeden externen Weg, dazu Kunden- und Gesundheitsdaten |
| Jede Anfrage steht im Protokoll, auch die abgelehnte | Tests zu Erfolg, Fehlern, Kostengrenze, gleichzeitigen Anfragen und Ausfall des Protokolls |
| Beide Schalter sind anfangs aus und sperren vor dem Senden | Jeder der vier externen Wege und der eigene Server, mit Eintrag im Protokoll |
| Umschalten während einer Anfrage sperrt die nächste | Test für die nächste Anfrage und für eine Wiederholung |
| Ein gesperrtes Modell ist weder in der Webapp noch über die Schnittstelle wählbar | Jedes Modell der Auswahl wird über die Schnittstelle versucht |
| Ein nicht freigegebener Weg sendet keine internen Angaben | Vor, während und nach der Freigabe, nach Ablauf, Widerruf und Wechsel der Region |
| Eine Anwendung fragt nur ihr Modell | Ohne Zuordnung, mit anderem Modell, mit anderem Weg |
| Ohne bestandene Messung und Freigabe arbeitet kein Modell | Vor der Messung, vor und nach der Freigabe, nach Widerruf, neuen Regeln, neuen Fällen und einer nicht bestandenen Messung |
| Die Schwellen gelten genau | Werte auf und knapp unter jeder Grenze, ungerundet |
| Gleichzeitige Anfragen halten das Budget ein | Sechs gleichzeitige Anfragen bei Platz für zwei |
| Alle Anbieter verhalten sich gleich | Dieselben Störungen je Anbieter, dazu die echten Pakete gegen einen nachgestellten Server |
| Kein Schlüssel in Protokoll, Fehlermeldung oder Webapp | Tests suchen nach allen Testschlüsseln |

**Kein echtes Modell wurde gefragt.** Die Tests nutzen nachgestellte Server und brauchen weder Netz noch Konto. Ohne die Pakete entfallen lokal zwei Tests, in der CI laufen sie.

## Übergangslösung

SQLite und ein Serverprozess genügen, solange Aufträge nacheinander laufen. Ziel, Auslöser und Übernahme stehen im [Plan](../plaene/externe-modelle-plan.md#übergangslösung). Noch offen ist der Weg für Kundendaten (73).
