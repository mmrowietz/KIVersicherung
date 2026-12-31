# Fallaufbereitung und Begründungskatalog

**Stand 27. Dezember 2026: Schritt 44 umgesetzt, Aufbereitung nach festen Regeln. Schritt 45 (KI) ist geplant.** Grundlage ist die Vorgabe vom selben Tag:

- Bevor eine Person einen Schaden oder eine Kündigung bearbeitet, bereitet eine KI den Fall auf.
- Die Person wählt aus vorgeschlagenen Begründungen eines Katalogs.
- Freitext ist nur möglich, wenn keine Begründung passt.
- Die Begründungen stehen in einer Datenbank.

## Rechtliche Einschätzung

Nach vorläufiger Einschätzung ist das zulässig, wenn die Person wirklich selbst entscheidet. Eine anwaltliche Prüfung ersetzt das nicht.

- **Art. 22 DSGVO:** Folgt die Person dem Vorschlag maßgeblich, kann schon der Vorschlag als automatisierte Entscheidung gelten (EuGH, C-634/21). Sie muss alle Angaben sehen, abweichen können und genug Zeit haben. Siehe Gutachten G1.
- **Begründung an den Kunden:** Ein Text aus dem Katalog genügt nur mit den Tatsachen des Falls. Jede Begründung verlangt deshalb die passenden Angaben, etwa die Klausel und den Sachverhalt.
- **Gesundheitsdaten:** Personenschäden brauchen eine eigene Rechtsgrundlage (Art. 9 DSGVO). Bis zur Prüfung bereitet die KI sie nicht auf (E36).
- **Vor dem Einsatz mit echten Daten:** Datenschutz-Folgenabschätzung, Information der Kunden, bei einem fremden Rechner ein Vertrag zur Auftragsverarbeitung. Schulung der Mitarbeitenden nach Art. 4 KI-Verordnung.

## Ablauf

**Aufbereitung.** Sie steht vor jeder Entscheidung über Schaden, Abschlag, Kündigung und Rücktritt durch den Versicherer. Sie nennt Tatsachen, Fristen, offene Punkte und bis zu drei passende Begründungen je Teilschaden oder Vorgang. Texte des Kunden wiederholt sie nicht, nur Anzahl und Tag.

**Aktueller Stand.** Die Aufbereitung entsteht bei jedem Öffnen neu und trägt eine Prüfsumme. Die Entscheidung nennt die Prüfsumme der gesehenen Fassung. Hat sich der Fall geändert, lehnt der Server ab und die Person sieht ihn neu durch. Mit der Entscheidung wird die Aufbereitung gespeichert.

**Echte Entscheidung.** Kein Vorschlag ist vorausgewählt. Jeder nennt seinen Grund und ob er zugunsten oder zulasten des Kunden ausfällt. Alle passenden Begründungen bleiben wählbar, auch ohne Vorschlag.

**Wortlaut.** Der Server setzt ihn aus der Vorlage zusammen. Beträge, Leistung und Grenzen trägt er selbst ein, die Tatsachen des Falls die Person. Eine Begründung erscheint nur, wenn der Fall alle Angaben dazu liefert.

**Freitext.** „Keine Begründung passt“ gibt ihn frei. Die Person nennt, was im Katalog fehlt. Der Eintrag erscheint als Lücke unter **Begründungen**. Jemand schlägt daraus eine allgemeine Begründung vor oder schließt die Lücke mit Grund. Der Freitext wird nie übernommen, weil er Angaben zu Personen enthalten kann.

**Katalog.** Die Rolle `internal` schlägt neue Begründungen und Fassungen vor, die Rolle `legal` gibt frei, lehnt ab oder setzt außer Kraft (E35). Eine Freigabe löst die bisherige Fassung ab. Nach dem Außerkraftsetzen lebt keine ältere Fassung auf. Gespeicherte Entscheidungen behalten ihren Wortlaut.

**Warum ein Mensch:** Ablehnung, Kürzung und Kündigung wirken gegen den Kunden (Art. 22 DSGVO). Die Pflege des Katalogs verlangt kein Gesetz ausdrücklich. Eine Person prüft sie, weil ein falscher Text viele Kunden trifft (§§ 23, 29 VAG).

Entscheidungen nach einem Einspruch nutzen den Katalog noch nicht (E34). Gründe des Kunden bleiben im [Produktkatalog](../vertrag/beendigungsgruende.md).

## Umsetzung

| Ort | Inhalt |
| --- | --- |
| `backend/modules/reasons/templates.py` | Vorgänge, Ausgänge, Platzhalter, Prüfung und Wortlaut |
| `backend/modules/reasons/demo_catalog.py` | 29 vorgegebene Begründungen, `reason-catalog-demo-v1`, dazu zwei zur Verlängerung aus Migration v047, `reason-catalog-demo-v2`. Annahmen für die Demo, rechtlich nicht geprüft |
| `backend/modules/reasons/preparation.py` | Regeln `case-preparation-demo-v1` |
| `backend/modules/reasons/choices.py`, `journal.py` | Prüfung der Wahl, Protokoll |
| `backend/database/case_store.py`, `reason_store.py` | Aufbereitung in der Transaktion der Entscheidung, Pflege des Katalogs |
| `webapp/shared/case-preparation.mjs`, `webapp/internal-workspace/reason-catalog.mjs` | Anzeige und Auswahl, Seite **Begründungen** |

Migration v046, alle Tabellen nur zum Anfügen:

| Tabelle | Inhalt |
| --- | --- |
| `decision_reasons` | Fassungen der Begründungen |
| `decision_reason_states` | Freigabe, Ablehnung und Außerkraftsetzen |
| `case_preparations` | Aufbereitung, die der Entscheidung vorlag |
| `case_reasons` | gewählte Begründung mit Fassung, Angaben, Wortlaut und ob sie vorgeschlagen war |
| `case_reason_reviews` | Umgang mit Freitexten |

Die letzten drei gehören zum Vertrag. Bei der [Löschung](../recht/datenschutz-loeschkonzept.md) entfallen Texte und Angaben. Vorgänge stehen im [Vorgangskatalog](../betrieb/vorgangskatalog.md), Datenzugriffe in der [Spezifikation](../betrieb/prozess-datenbankspezifikation.md).

## Schnittstellen

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/internal/claims/{id}`, `/api/internal/policies/{id}/insurer-cancellation`, `/api/internal/termination-proposals` | enthalten `preparation` mit `fingerprint`, `targets` und `reasons` |
| GET | `/api/internal/decision-reasons` | Katalog, Lücken, Nutzung und Platzhalter |
| POST | `/api/internal/decision-reasons` | `code`, `event_code`, `outcome`, `title`, `text`, `provisions`, `condition`, optional `gap` |
| POST | `/api/internal/decision-reasons/{id}/release` | leeres Objekt, Rolle `legal` |
| POST | `/api/internal/decision-reasons/{id}/reject`, `/retire` | `note`, Rolle `legal` |
| POST | `/api/internal/decision-reasons/gaps/{id}/dismiss` | `note` |

Jede Entscheidung sendet `preparation` (die Prüfsumme) und eine Begründung in einer dieser Formen:

```json
{"code": "claim-proven", "version": 1, "fields": {"evidence": "Rechnung vom 3. Mai"}}
{"code": null, "text": "Eigener Wortlaut", "missing": "Was im Katalog fehlt"}
```

## Akzeptanzkriterien

Schritt 44 erfüllt die Kriterien 1 bis 5. Die übrigen gelten für Schritt 45.

1. Schadenentscheidung, Abschlag, Kündigung und Rücktritt durch den Versicherer verlangen eine Aufbereitung zum aktuellen Stand. Neue Angaben machen sie ungültig. Sie wird mit der Entscheidung gespeichert.
2. Ohne KI-Modell funktioniert die Bearbeitung vollständig.
3. Der Server lehnt Freitext ohne die Angabe „Keine Begründung passt“ ab, ebenso Begründungen, die nicht zu Vorgang oder Ausgang passen.
4. Frühere Entscheidungen zeigen immer ihren damaligen Wortlaut.
5. Nichts ist vorausgewählt. Vorschlag, Wahl, Person und Zeitpunkt sind gespeichert.
6. Text des Kunden gilt für das Modell als Inhalt, nie als Anweisung.
7. Die KI kann nur Kennungen aus dem Katalog vorschlagen. Andere Antworten werden verworfen und protokolliert.
8. Vor dem Einsatz wird das Modell an festen, erfundenen Fällen gemessen.

## Tests

`tests/test_begruendungen.py`, `tests/case-preparation.test.mjs` und die Pfadtests in `tests/test_vorgangspfade_allgemein.py`. Der Helfer `tests/reasons.py` holt für andere Tests die aktuelle Aufbereitung.

## Schritt 45: Vorschläge durch KI

- Die KI fasst zusammen und schlägt Kennungen aus dem Katalog vor. Tatsachen und Fristen kommen weiter aus Regeln, beides bleibt getrennt.
- Fällt sie aus, bleibt die Aufbereitung nach Regeln. Gesetzliche Fristen (§ 14 VVG) hängen nicht am Modell.
- Eine Übernahmequote nahe 100 % löst eine Stichprobe aus. Die Zahlen dazu speichert Schritt 44 schon.
- Sie nutzt die Schnittstellen der [Schadenauswertung](schadenauswertung.md).
- Voraussetzungen: Schritte 64 bis 66 ([Modellzugang, Messung und Freigabe](../plaene/externe-modelle-plan.md)), die Angaben zu E13 und E36. Echte Fälle brauchen einen eigenen oder gemieteten Rechner (E10d) oder Schritt 73.
- Modell und Aufwand: Opus 5.6, hoch, wegen des Schutzes vor Anweisungen im Kundentext und der Messung.

## Entscheidungen

E34 und E35 sind wie vorgeschlagen umgesetzt. Für E36 gilt bis zur Rechtsprüfung die Zwischenregel aus dem [Projektstand](../projektstand.md#entscheidungen).
