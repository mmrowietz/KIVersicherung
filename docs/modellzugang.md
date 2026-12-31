# Gemeinsamer Modellzugang

Schritt 64 aus dem [Plan für eigene und externe Modelle](externe-modelle-plan.md), umgesetzt am 31. Dezember 2026. Jede KI-Anwendung fragt Sprachmodelle nur über diesen Zugang. Er entscheidet anhand von Datenklasse, Freigabe des Weges, zugeordnetem Modell, Schalter und Monatsbudget, ob eine Anfrage hinausgehen darf, und protokolliert sie. Schritt 71 hat am selben Tag Google, Mistral, die Schalter und das Budget ergänzt, Schritt 72 die Freigabe der Wege und die Zuordnung der Modelle.

## Ablauf einer Anfrage

1. Die Anwendung öffnet den Zugang mit ihrer Kennung. Ohne Eintrag im Verzeichnis gibt es keinen.
2. Die Regel `modellzugang-v3` prüft Datenklasse und Weg.
3. In einer Transaktion prüft der Zugang Schalter, Freigabe des Weges, Zuordnung und Monatsbudget, merkt den höchstmöglichen Preis vor und schreibt das Protokoll. Misslingt das, wird nichts gesendet.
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

| Datenklasse | Eigener Rechner | Gemieteter Rechner | Externer Anbieter |
| --- | --- | --- | --- |
| `public` | Ja | Ja | Nur für Messungen, Arbeit erst mit Schritt 66 |
| `internal` | Ja | Ja | Nur über einen freigegebenen Weg (E62), Arbeit erst mit Schritt 66 |
| `customer` | Ja | Nein, erst nach Prüfung von Standort und Vertrag | Nein, erst mit Schritt 73 (E53) |
| `health` | Nein (E36) | Nein | Nein |

`KIV_MODEL_LOCATION` nennt den Standort des Modellservers: `own` oder `rented`. **Ohne Angabe gilt er als gemietet.** Ein SSH-Tunnel zu einem gemieteten Rechner sieht sonst wie der eigene Rechner aus. Der Zugang kann die Angabe nicht prüfen.

Heute verarbeitet keine Anwendung Kundendaten mit einem Modell.

## Wege freigeben

**Rechtsdatenbank → KI-Wege** (`/intern#/legal/ki-wege`) zeigt je externem Anbieter Region, Aufbewahrung und offene Rechtsfragen. Die Rolle `legal` gibt einen Weg für **interne Angaben ohne Personenbezug** frei (E62).

- Nötig sind Vertrag, Aufbewahrung, Begründung, ein Enddatum und die Bestätigung, dass der Anbieter nicht mit unseren Daten trainiert.
- Eine Freigabe gilt höchstens 183 Tage und endet von selbst. Sie endet auch, wenn sich die Region des Weges im Register ändert. Der letzte Tag zählt bis Mitternacht deutscher Zeit.
- Ein Widerruf wirkt vor der nächsten Anfrage und vor jeder Wiederholung.
- Veröffentlichte Texte brauchen keine Freigabe. Kunden- und Gesundheitsdaten lassen sich nicht freigeben, das folgt erst mit Schritt 73.
- **Heute ändert eine Freigabe noch keinen Ablauf.** Die einzige Anwendung mit internen Angaben sind die Prüfaufträge, und externe Modelle arbeiten erst nach Schritt 66.

## Modelle zuordnen

Eine Anwendung fragt nur das Modell, das ihr unter **Technischer Arbeitsplatz → KI-Modelle** zugeordnet ist. **Ohne Zuordnung ruht sie**, auch in einem bestehenden Bestand. Messungen brauchen keine Zuordnung.

| Gesperrt ist ein Modell, wenn | Grund |
| --- | --- |
| die Datenklasse den Weg nicht erlaubt | Regel im Programmcode |
| der Weg nicht freigegeben ist | „Rechtsprüfung offen“ |
| Schlüssel oder Paket fehlen | „Zugang fehlt“, „Paket fehlt“ |
| es die Messung der Anwendung nicht bestanden hat | „noch nicht bestanden“ |
| es extern ist | erst mit Schritt 66 |
| der Schalter des eigenen Servers aus ist oder das Modell dort nicht läuft | E50, geprüft beim Zuordnen, ohne Inhalte zu senden |

- Die Auswahl zeigt alle Modelle. Gesperrte nennen ihre Gründe. Die Schnittstelle prüft dasselbe.
- Zugeordnet wird eine Fassung. Nach einem Wechsel von `KIV_MODEL_NAME`, `KIV_MODEL_VERSION` oder `KIV_MODEL_LOCATION` ruht die Anwendung, bis das neue Modell gemessen und zugeordnet ist.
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

Die Webapp zeigt nur, ob Schlüssel und Paket da sind. Sie nimmt keine Schlüssel entgegen. Bei Mistral die Nutzung zum Training im Konto abschalten, bei Google einen bezahlten Zugang verwenden, siehe [Plan](externe-modelle-plan.md#die-anbieter).

## API

| Methode | Pfad | Zweck |
| --- | --- | --- |
| GET | `/api/technical/ai-models` | Anwendungen mit wählbaren Modellen, Schalter, Budget, Nutzung, Wege, Messungen, letzte Änderungen |
| POST | `/api/technical/ai-switches` | `switch` (`external`, `own`), `enabled`, `reason` |
| POST | `/api/technical/ai-budget` | `limit`, `reason`, zusätzlich Rolle `management` |
| POST | `/api/technical/ai-assignments` | `application`, `path`, `model`, `reason`. Leerer Weg und leeres Modell beenden die Zuordnung |
| GET | `/api/internal/legal/ai-paths` | Externe Wege mit Freigabe, offenen Fragen und Verlauf |
| POST | `/api/internal/legal/ai-paths/{weg}/release` | `contract`, `retention`, `no_training`, `valid_until`, `reason`, Rolle `legal` |
| POST | `/api/internal/legal/ai-paths/{weg}/revoke` | `reason`, Rolle `legal` |

## Protokoll

`data/ai.db`, unveränderlich, im [Datenbank-Explorer](datenbank-explorer.md) unter **KI-Modelle**:

| Tabelle | Inhalt |
| --- | --- |
| `ai_calls` | Anwendung, Datenklasse, Weg, bestelltes Modell, Regelversion, erlaubt oder Grund der Ablehnung, Prüfsumme der Eingabe |
| `ai_reservations` | Vorgemerkter Höchstpreis je erlaubter Anfrage an einen externen Anbieter |
| `ai_switches`, `ai_budgets` | Jede Änderung mit Person, Zeit und Begründung. Der neueste Eintrag gilt |
| `ai_path_reviews` | Jede Freigabe mit Region, Vertrag, Aufbewahrung und Ende, jeder Widerruf |
| `ai_assignments` | Weg und Modell je Anwendung. Der neueste Eintrag gilt |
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
| `webapp/shared/model-measurements.mjs` | Prüffälle und Vergleich mit Frontier-Modellen |
| `tests/test_modellzugang.py` | Tests, auch dass kein anderer Code die Adapter anspricht |

**Neue Anwendung:** Eintrag in `APPLICATIONS` mit der strengsten Datenklasse ihrer Eingaben, ihre Messung in `model_choices.MEASURED`, dann `gateway.channel("kennung", adapter).ask(model, request)`. Das Antwortschema darf keine Kundendaten enthalten. Nicht innerhalb einer Datenbanktransaktion aufrufen.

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
| Gleichzeitige Anfragen halten das Budget ein | Sechs gleichzeitige Anfragen bei Platz für zwei |
| Alle Anbieter verhalten sich gleich | Dieselben Störungen je Anbieter, dazu die echten Pakete gegen einen nachgestellten Server |
| Kein Schlüssel in Protokoll, Fehlermeldung oder Webapp | Tests suchen nach allen Testschlüsseln |

**Kein echtes Modell wurde gefragt.** Die Tests nutzen nachgestellte Server und brauchen weder Netz noch Konto. Ohne die Pakete entfallen lokal zwei Tests, in der CI laufen sie.

## Übergangslösung

SQLite und ein Serverprozess genügen, solange Aufträge nacheinander laufen. Ziel, Auslöser und Übernahme stehen im [Plan](externe-modelle-plan.md#übergangslösung). Noch offen sind Freigabe der Wege und Kosten je Anwendung (72), Zuordnung und Freigabe je Anwendung (66).
