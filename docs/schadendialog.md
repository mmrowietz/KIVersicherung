# Schadendialog und Zuordnung zu Leistungen

Stand 26. Dezember 2026. **Umgesetzt** als Schritt 30, ohne KI-Modell. Ziele und spätere Teile (Extraktion, Simulation) stehen im [Entwurf](leistungszuordnung-schaden.md).

## Akzeptanzkriterien

1. Jede neue Deckungsprüfung hat einen Befund. Er nennt mindestens eine Leistung, davon genau eine führende, oder begründet „nicht gedeckt“. Die Datenbank erzwingt das.
2. Eindeutig versicherte Fälle ordnet eine Regel zu. Alles Unklare oder Nachteilige geht mit Gründen an eine Person.
3. Alle deckenden Leistungen sind gespeichert. Entscheidung, Leistungsgrenze, Reserve und Zahlung rechnen nur mit der führenden, kein Betrag zählt doppelt.
4. Fragen, Antworten und Freitext bleiben im Wortlaut erhalten. Korrekturen sind weitere Einträge.
5. Der Dialog ist freiwillig, lässt sich unterbrechen und nach einem Abschluss erneut öffnen, solange nicht entschieden ist.
6. Ein möglicher Verlust des Schutzes wegen Zahlungsverzugs führt nie zu einer automatischen Ablehnung.
7. Auskunft und Löschung erfassen Transkripte und Befunde. Bestehende Schäden bleiben lesbar.

## Fachliche Regeln

| Thema | Regel |
| --- | --- |
| Tarife | Den Dialog gibt es für Versionen mit Merkmalen, derzeit `demo-4`. Ältere Tarife ordnen weiter nach der Schadenart zu. |
| Fragen | `schadendialog-v1`: höchstens eine Frage je Merkmal, nur solange es für eine noch mögliche Leistung zählt. „Das weiß ich nicht“ ist immer möglich. |
| Zuordnung | `schadenzuordnung-v1`: Eine Leistung deckt, wenn alle Voraussetzungen erfüllt sind und kein Ausschluss greift. |
| Führende Leistung (E23, nach Vorschlag umgesetzt) | Die speziellere führt, also die mit dem kleineren Anteil zulässiger Fälle. Bei Gleichstand entscheidet eine Person. |
| Schadenart | Folgt der führenden Leistung, wenn sie die gemeldete Art verfeinert. Sonst liegt ein Widerspruch vor. Die Meldung bleibt unverändert. |
| Prüfung durch eine Person | Ohne abgeschlossenen Dialog, bei unbekannten Angaben, Widerspruch, greifendem Ausschluss, geschätzter Höhe über der Grenze oder möglichem Verzug am Schadentag |
| Festlegung | Nur die prüfende Person, mit Begründung. Vorher ist keine Leistung und keine Teilleistung möglich, eine Ablehnung schon. |
| Folgeverzug (§ 38 VVG) | Die letzte Mahnfrist war am Schadentag abgelaufen und der Beitrag offen. |
| Erster Beitrag (§ 37 VVG) | Nur ein interner Hinweis. Der Schutz entfiele nur nach einem gesonderten Hinweis an den Kunden, den die Unterlagen nicht enthalten. |

Verneint der Vertrag den Schutz, etwa vor Beginn, bleibt das wie bisher eine automatische Feststellung.

## Speicherung

Migration v041 legt vier Tabellen an: `claim_item_findings` (Befund, Grundlage, Gründe, Regelversion), `claim_item_coverages` (alle Leistungen), `claim_dialogues` und `claim_dialogue_entries` (Transkript mit Version der Fragen, des Merkmalskatalogs und des Tarifs). Einträge sind unveränderlich, nur die Löschung überschreibt Freitext und Begründung. `claim_item_assessments.coverage_id` nennt weiter die führende Leistung. Frühere Prüfungen erhielten einen Befund mit ihrem damaligen Ergebnis.

## API

| Methode | Pfad | Angaben |
| --- | --- | --- |
| POST | `/api/customer/claims/{id}/dialogue`, auch `internal` | `position`, `question`, `answer`, optional `text` |
| POST | `/api/customer/claims/{id}/dialogue/completion`, auch `internal` | `position`, optional `text` |
| POST | `/api/internal/claims/{id}/coverages` | `position`, `assessment_id`, `coverages` (führende zuerst, leer für „nicht gedeckt“), `reason` |

Kunden sehen das Transkript, zugeordnete Leistungen und ob eine Person prüft. Interne Gründe sehen sie nicht.

## Offen

- Rechtliche Prüfung von Hinweistext, Folgen fehlender Angaben (§§ 28, 31 VVG) und Art. 22 DSGVO.
- Speicherdauer der Transkripte. Bis dahin gilt die Frist des Schadens.
