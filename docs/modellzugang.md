# Gemeinsamer Modellzugang

Schritt 64 aus dem [Plan für eigene und externe Modelle](externe-modelle-plan.md), umgesetzt am 31. Dezember 2026. Jede KI-Anwendung fragt Sprachmodelle nur über diesen Zugang. Er entscheidet anhand der Datenklasse, ob eine Anfrage hinausgehen darf, und protokolliert sie.

## Ablauf einer Anfrage

1. Die Anwendung öffnet den Zugang mit ihrer Kennung. Ohne Eintrag im Verzeichnis gibt es keinen.
2. Die Regel `modellzugang-v1` prüft Datenklasse und Weg.
3. Die Anfrage kommt ins Protokoll. Misslingt das, wird nichts gesendet.
4. Verbotene Anfragen enden hier. Erlaubte gehen an den Adapter des Modells.
5. Ergebnis, Aufwand und Kosten werden ergänzt.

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
| `internal` | Ja | Ja | Nein, erst mit freigegebenem Weg (Schritt 72, E62) |
| `customer` | Ja | Nein, erst nach Prüfung von Standort und Vertrag | Nein, erst mit Schritt 73 (E53) |
| `health` | Nein (E36) | Nein | Nein |

`KIV_MODEL_LOCATION` nennt den Standort des Modellservers: `own` oder `rented`. **Ohne Angabe gilt er als gemietet.** Ein SSH-Tunnel zu einem gemieteten Rechner sieht sonst wie der eigene Rechner aus. Der Zugang kann die Angabe nicht prüfen.

Heute verarbeitet keine Anwendung Kundendaten mit einem Modell.

## Protokoll

`data/ai.db`, unveränderlich, im [Datenbank-Explorer](datenbank-explorer.md) unter **KI-Modelle**:

| Tabelle | Inhalt |
| --- | --- |
| `ai_calls` | Anwendung, Datenklasse, Weg, bestelltes Modell, Regelversion, erlaubt oder Grund der Ablehnung, Prüfsumme der Eingabe |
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
| `modules/ai/register.py` | Anwendungen mit Datenklasse, Wege |
| `modules/ai/rules.py` | Zugangsregel mit Version |
| `database/ai_store.py` | Protokoll |
| `jobs/models/gateway.py` | Einziger Zugang für Anwendungen |
| `jobs/models/own_server.py` | Adapter für den eigenen Modellserver (`KIV_MODEL_*`) |
| `jobs/models/external.py`, `anthropic.py`, `openai.py` | Adapter für externe Anbieter mit Kostengrenze je Lauf |
| `jobs/models/transport.py` | HTTP ohne Weiterleitung und Proxy |
| `tests/test_modellzugang.py` | Tests, auch dass kein anderer Code die Adapter anspricht |

**Neue Anwendung:** Eintrag in `APPLICATIONS` mit der strengsten Datenklasse ihrer Eingaben, dann `gateway.channel("kennung", adapter).ask(model, request)`. Das Antwortschema darf keine Kundendaten enthalten. Nicht innerhalb einer Datenbanktransaktion aufrufen.

**Neuer Anbieter:** Adapter wie `openai.py`, Eintrag in `PATHS`. Ändert sich die Regel, bekommt `rules.RULESET` eine neue Version.

## Abnahme

| Kriterium | Nachweis |
| --- | --- |
| Der Rechtsagent arbeitet wie vorher | Die bisherigen Tests bestehen, geändert wurden nur Namen von Modulen |
| Keine Anfrage ohne Datenklasse | Ohne Eintrag im Verzeichnis gibt es keinen Zugang |
| Verbotene Wege senden nichts | Jede Anwendung versucht jeden externen Weg, dazu Kunden- und Gesundheitsdaten |
| Jede Anfrage steht im Protokoll, auch die abgelehnte | Tests zu Erfolg, Fehlern, Kostengrenze, gleichzeitigen Anfragen und Ausfall des Protokolls |

Kein echtes Modell wurde gefragt. Die Tests nutzen nachgestellte Server.

## Übergangslösung

SQLite und ein Serverprozess genügen, solange Aufträge nacheinander laufen. Ziel, Auslöser und Übernahme stehen im [Plan](externe-modelle-plan.md#übergangslösung). Noch offen sind Google, Mistral und das Monatsbudget (71), Webapp und Freigabe der Wege (72), Zuordnung und Freigabe je Anwendung (66).
