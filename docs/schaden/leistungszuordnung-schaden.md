# Zuordnung von Schäden zu Leistungen, Schadendialog und Transkript

Stand 26. Dezember 2026. **Status:** Zuordnung, Dialog und Transkript sind [umgesetzt](schadendialog.md). Simulation und Preise je Leistung gibt es mit [erzeugten Daten](../vertrag/produktentwicklung.md). Die Extraktion ist Entwurf. Eintrag `AP-29` im [Projektstand](../projektstand.md).

## Ausgangslage vor der Umsetzung

- Ein Produkt besteht aus **Leistungen** (`Coverage` in `backend/modules/products/models.py`). Jede Leistung hat eine Grenze, aber keinen Preis.
- Eine Schadenart ordnet heute genau **eine** Leistung zu (`ClaimKind.coverage_id` in `backend/modules/products/claim_rules.py`). Die Deckungsprüfung speichert je Teilschaden genau ein `coverage_id` (`backend/database/migrations/v018_claims.py`, Tabelle der Prüfungen).
- Mehrere Leistungen, die denselben Schaden decken, lassen sich damit nicht abbilden.
- Die Schadenmeldung nimmt einen Freitext und Schadenarten auf ([Schadenmeldung](schadenmeldung.md)). Einen geführten Dialog mit dem Kunden gibt es nicht.
- Ein Transkript des Hergangs wird nicht gespeichert.

## Ziel

1. **Zuordnung:** Jeder Teilschaden ist mindestens einer Leistung zugeordnet oder ausdrücklich als nicht gedeckt begründet. Deckt ihn mehr als eine Leistung, bekommt jede die Zuordnung.
2. **Maschinelle Unterstützung:** Die Zuordnung entsteht aus Regeln und Auswertung der Angaben. Mitarbeitende prüfen nur, was unklar ist. Eine Zuordnung ohne Mensch ist vorgesehen, wenn die Lage eindeutig ist (offene Entscheidung 2).
3. **Hergang im Dialog:** Im Schadenfall führt das Portal den Kunden durch einen Dialog. Er fragt so tief nach, wie es die Deckungsmerkmale der möglichen Leistungen verlangen.
4. **Transkript:** Der Dialog wird vollständig und unverändert archiviert. Aus ihm entstehen strukturierte Angaben, die auf die Stelle im Transkript verweisen. Informationsverlust ist zu vermeiden.
5. **As-if-Auswertung:** Aus den archivierten Schäden lässt sich vorhersagen, wie eine geplante Leistung gewirkt hätte: welche Schäden sie gedeckt hätte und mit welchem Betrag.
6. **Preise je Leistung:** Perspektivisch. Die Zuordnung ist die Datengrundlage dafür, aber dieser Plan legt keine Preise fest.

## Begriffe

| Begriff | Bedeutung |
| --- | --- |
| Leistung | Baustein eines Produkts mit Grenze und Deckungsmerkmalen, wie bisher `Coverage` |
| Zuordnung | Verbindung zwischen Teilschaden und Leistung, mit Grund, Version und Zeitpunkt. Ein Teilschaden hat beliebig viele |
| Deckungsmerkmal | Angabe, die eine Leistung für den Schutz braucht, etwa Ort, Zeitpunkt, Gegenstand, Ursache |
| Dialog | Geführte Befragung im Schadenfall, Fragen je Schadenart aus einem versionierten Fragenbaum |
| Transkript | Vollständige Aufzeichnung der Antworten und Nachfragen, Zeitstempel, Version des Fragenbaums. Nicht änderbar |
| Extraktion | Strukturierte Angaben aus dem Transkript mit Verweis auf die Textstelle. Vorschlag, kein Fakt |
| Simulation | Lauf der Deckungsregeln einer geplanten Leistung über archivierte Schäden. Schreibt nichts in den Bestand |

## Anforderungen

### Zuordnung

1. Je Teilschaden gibt es mindestens eine Zuordnung oder den begründeten Befund „nicht gedeckt“. Die Datenbank erzwingt das.
2. Jede Zuordnung hat Leistung, Grenze der Leistung, Version der Deckungsregel und Zeitpunkt. Geänderte Zuordnungen bleiben als Historie erhalten.
3. **Deckende** und **belastete** Leistung sind getrennt. Alle deckenden Leistungen werden zugeordnet. Gezahlt wird jeder Betrag nur einmal und belastet genau eine führende Leistung, nach einer Rangfolge des Produkts. So bleiben Entscheidung, Zahlung und Leistungsgrenze unverändert, und kein Schaden zählt in Auswertungen doppelt. Reicht die Grenze der führenden Leistung nicht, entscheidet eine Person.
4. Ist die Lage eindeutig, wird zugeordnet. Die Eindeutigkeit ist eine versionierte Regel mit festen Kriterien, etwa vollständige Deckungsmerkmale und kein Widerspruch zwischen Angaben. Bei Unklarheit entscheidet eine Person. Jede automatische Zuordnung und jede manuelle Entscheidung wird mit Regelversion und Begründung protokolliert.
5. Die Zuordnung entscheidet keine Leistung und keine Zahlung. Zahlungen bleiben bei zwei Personen (E8).

### Dialog

6. Der Dialog kommt aus dem Fragenbaum der Schadenart, versioniert. Fragen stellen nur, was die möglichen Leistungen als Deckungsmerkmal verlangen. Freitext ist immer möglich.
7. Der Kunde kann den Dialog unterbrechen und später fortsetzen. Der Stand bleibt erhalten.
8. Der Kunde sieht vorher, wozu die Angaben dienen, welche Antworten er geben muss und was passiert, wenn er eine Frage nicht beantwortet. Die Belehrung über Folgen fehlender Angaben ist rechtlich zu klären (§ 31 und § 28 VVG).
9. Ein Dialog ersetzt weder Schadenmeldung noch Eingangsbestätigung. Er ist eine Ergänzung desselben Schadens (vgl. [Schadenmeldung](schadenmeldung.md), Abnahmekriterium 2).

### Transkript und Informationsverlust

10. Jede Antwort, jede Nachfrage und jede Änderung wird als neuer Eintrag gespeichert. Korrekturen überschreiben nichts.
11. Der Originaltext des Kunden bleibt vollständig erhalten, ohne Kürzung oder Normalisierung. Die Extraktion arbeitet auf einer Kopie.
12. Jeder extrahierte Wert verweist auf den Eintrag und die Stelle im Transkript. Ein Wert ohne Verweis ist nicht gültig.
13. Version des Fragenbaums, des Extraktionsschemas und des Modells stehen am Transkript.
14. Ein Informationsverlust gilt als Fehler, wenn ein Deckungsmerkmal im Transkript steht, die Extraktion es aber nicht erfasst. Die Prüfung dafür läuft mit festen Testfällen.

### As-if-Auswertung

15. Eine Simulation liest archivierte Transkripte und Extraktionen, wendet die Regeln einer geplanten Leistung an und speichert das Ergebnis historisiert. Sie schreibt nichts in den Vertragsbestand.
16. Eine neue Leistungsidee braucht oft Einzelheiten, die bisher niemand extrahiert hat. Die Extraktion liest deshalb das Original im geschützten Schadenbereich. In die Auswertung gelangen nur strukturierte Merkmale ohne Personenbezug. Nach Ablauf der Löschfrist ist der Freitext überschrieben, dann bleiben nur die bis dahin erfassten Merkmale.
17. Jede Simulation nennt Leistungsidee, Regelversion, Datenstand und Zahl der Fälle.
18. Gesundheitsangaben in Transkripten sind besondere Kategorien (Art. 9 DSGVO). Die Nutzung für Produktentwicklung und Preisbildung ist ein anderer Zweck und braucht eine eigene rechtliche Grundlage oder Aggregation.

## Architektur

- **Zuordnung:** Neue Tabelle für alle deckenden Leistungen je Deckungsprüfung. Die bestehende `coverage_id` bleibt und nennt die führende Leistung. `ClaimKind` in `claim_rules.py` erhält mehrere mögliche Leistungen mit Deckungsmerkmalen. Die Merkmale stammen aus den Leistungstexten (`AP-10`), die deshalb zuerst kommen.
- **Entscheidung und Zahlung:** Sie rechnen weiter mit der führenden Leistung. Eine Aufteilung eines Betrags auf mehrere Leistungen folgt erst, wenn ein Produkt sie braucht.
- **Dialog:** Neues Modul `backend/modules/claims/dialogue/` mit Fragenbaum, Antworten und Nachfragen. Im Portal eine Ansicht zum Schaden.
- **Transkript:** Eigene Tabellen, append-only, mit Verweis auf den Schaden. Löschung nur nach Löschkonzept.
- **Extraktion:** Nutzt die Schnittstellen der [Schadenauswertung](schadenauswertung.md). Sie schlägt Merkmale vor. Ob die Lage eindeutig ist, entscheidet immer die versionierte Regel und nie das Modell. Ohne Modell liefern die festen Antworten des Dialogs die Merkmale.
- **Simulation:** Eigenes Modul mit eigener Datenbank für Merkmale und Ergebnisse, getrennt vom Bestand.
- **Ereignisse:** Neue Vorfälle im [Vorgangskatalog](../betrieb/vorgangskatalog.md), etwa `claim_coverage_assignment`, `claim_dialogue_answer` und `claim_transcript_correction`.

## Abnahme

- Jeder Teilschaden hat mindestens eine Zuordnung oder einen begründeten Befund „nicht gedeckt“. Ein Test mit einem Schaden ohne Zuordnung scheitert.
- Eine eindeutige Lage wird ohne Mitarbeitende zugeordnet, eine unklare geht an eine Person. Beides ist durch Tests mit festen Fällen belegt.
- Ein Schaden, den zwei Leistungen decken, erhält beide Zuordnungen, belastet aber nur die führende Leistung.
- Ein Dialog speichert jede Antwort unverändert. Ein Test prüft Originaltext und Verweis.
- Die Extraktion erfasst die festen Testfälle vollständig. Fehlt ein Merkmal, scheitert der Test.
- Eine Simulation ändert keinen Bestand. Ein Test prüft das.
- Auskunft und Löschung erfassen Transkripte und Zuordnungen. Der Personenbezugskatalog ist aktualisiert.
- Die Datenbankspezifikation, der Vorgangskatalog und die Wissensdatei sind aktualisiert.

## Offene Entscheidungen

1. **Granularität:** Vorschlag: je Teilschaden. Eine weitere Ebene ist nicht nötig, weil sich ein Schaden schon in Teilschäden zerlegen lässt.
2. **Automatik: entschieden am 26. Dezember 2026.** Bei eindeutiger Lage erfolgt die Zuordnung ohne Mitarbeitende, wie bei Abschluss und Widerruf. Bei Unklarheit entscheidet eine Person. Offen bleibt die rechtliche Prüfung, ob Art. 22 DSGVO greift, und die Eindeutigkeitsregel selbst (siehe Anforderung 4).
3. **Dialogpflicht (nach Vorschlag umgesetzt):** Ist der Dialog verpflichtend, oder freiwillig mit Folgen für die Zuordnung? Vorschlag: freiwillig, mit klaren Hinweisen zu Folgen.
4. **Medium:** Text in v1. Sprache folgt mit [AP-28](../ki/ki-beratung-chatbot.md).
5. **Simulation:** Rechtsgrundlage und Zweck für Produktentwicklung und Preisbildung (Art. 6 Abs. 4 DSGVO, Art. 9).
6. **Preisbildung je Leistung:** Wann, und welche Grenzen gelten (Gleichbehandlung, Diskriminierungsverbot)? Rechtlich zu prüfen.
7. **Speicherdauer** der Transkripte.

## Nicht im Umfang

- Berechnung von Preisen je Leistung.
- Simulation im Produktivbetrieb.
- Automatische Zahlung allein aus der Zuordnung.
- Dialog per Sprache.
