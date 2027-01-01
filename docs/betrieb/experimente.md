# Experimente im Kundenportal

Stand 26. Dezember 2026. **Technik umgesetzt** als Schritt 32. **Es läuft kein Experiment**, und ohne die Rechtsprüfung aus E25 soll keines starten. Ziele und Grundsätze stehen im [Entwurf](experimente-kundenverhalten.md).

## Akzeptanzkriterien

1. Ein Kunde erhält über Tage und Sitzungen dieselbe Variante. Die Gruppen sind bei vielen Kunden gleich groß.
2. Zu `fixed` lässt sich kein Experiment anlegen. Bei `rights` enthält jede Variante den heutigen Weg. Ohne Freigabe der Schutzstufen gilt alles als `fixed`.
3. Ein Start braucht zwei Personen, eine davon mit der Rolle `legal`. Auch die Datenbank prüft das.
4. Zuweisungen und Ereignisse nennen Experiment, Variante, Regelversion und Zeitpunkt.
5. Nach Abschaltung oder Ende zeigt das Portal ab dem nächsten Seitenaufruf den Standard. Beides steht im Protokoll.
6. Auskunft, Löschung und Widerspruch erfassen alle Tabellen mit Personenbezug.
7. Mit erzeugten Daten findet die Auswertung einen eingebauten Effekt. Ohne Effekt meldet sie in höchstens etwa 5 Prozent der Fälle einen.

## Regeln

| Thema | Regel |
| --- | --- |
| Schutzstufen (E25, nach Vorschlag umgesetzt) | Aus dem [Elementkatalog](../vertrag/elementkatalog.md). Freigabe durch `legal` für genau diesen Stand, eine geänderte Liste braucht eine neue. |
| Freigabe | Zwei verschiedene Personen. `legal` hält Rechtsgrundlage, Abwägung und Folgenabschätzung fest. |
| Zuweisung | `experiment-assignment-v1`: Prüfsumme über Experiment und zufälliges Pseudonym, gleiche Anteile. Festgehalten bei der ersten Anfrage des Portals. |
| Teilnahme | Nur angemeldete Kunden, ohne Widerspruch und ohne eingeschränkte Verarbeitung. Je Element läuft höchstens ein Experiment. |
| Ereignisse | Anzeige, Beginn, Klick, Abschicken, Abbruch. Keine Inhalte, IP-Adressen oder Gerätedaten. Höchstens 200 je Kunde, Experiment und Tag. |
| Seitenbesuch | Zufällige Kennung im Arbeitsspeicher der Seite. Im Gerät wird nichts gespeichert. |
| Gruppengröße | Folgt aus üblichem und bedeutsamem Anteil, für 5 Prozent Irrtum und 80 Prozent Trefferquote |
| Auswertung | `experiment-evaluation-v1`: erst nach dem Ende, alle zugeteilten Kunden, exakter Test nach Fisher und Bandbreite nach Newcombe. Mehrere Vergleiche werden korrigiert (Bonferroni). |
| Befund | Nur aus der Hauptkennzahl. Zu kleine oder auffällig ungleiche Gruppen ergeben keine Aussage. |
| Widerspruch | Unter **Meine Daten**. Er löscht Pseudonym, Zuweisungen und Ereignisse sofort. Eine Rücknahme wirkt nur für später gestartete Experimente. |
| Speicherdauer (E25, nach Vorschlag umgesetzt) | Einzelne Daten bis 365 Tage nach dem Ende, danach nur Summen. Der Tageslauf wertet vorher aus, falls das fehlt. |

„Kein Unterschied belegt“ heißt nicht, dass es keinen gibt.

## Umgesetzte Varianten

| Element | Stufe | Standard | Variante | Zweck |
| --- | --- | --- | --- | --- |
| `portal.mailbox.new_form` | `open` | Formular unter den Nachrichten | Formular darüber | Erste Prüfung der Technik |
| `portal.dispute.file_button` | `rights` | Link „Einspruch einlegen“ an der Schadenentscheidung | Link und zusätzlicher Knopf „Einspruch erheben“ | Wirkung eines ausdrücklichen Knopfs |

Die Stelle zum Einspruch erscheint heute nur an Schäden mit Ablehnung oder Teilleistung. Andere Entscheidungen führen weiter über den Menüpunkt.

Eine neue Variante braucht einen Eintrag in `elements.py` und `experiments.mjs`, die Darstellung im Portal und eine Prüfung der Barrierefreiheit.

## Kennzahlen

| Kennzahl | Quelle |
| --- | --- |
| Element benutzt | Ereignisse Beginn, Klick oder Abschicken |
| Nachricht geschrieben | Postfach im Vertragsbestand, ab der Zuweisung |
| Einspruch eingelegt | Einsprüche im Vertragsbestand, ab der Zuweisung |

Aus dem Vertragsbestand liest die Auswertung nur, gespeichert werden Summen je Gruppe. Kündigungen und Zahlungen aus dem Entwurf fehlen noch als Kennzahlen.

**Fallzahl:** Alle Kunden, die das Portal öffnen, zählen mit, auch ohne Entscheidung. Belastende Entscheidungen sind selten. Für den Einspruch-Knopf sind deshalb sehr viele Kunden nötig. Von 1 auf 1,5 Prozent sind es rund 7.750 je Gruppe.

## Bedienung

Die Seite `/intern#/experiments` zeigt Schutzstufen, Register, Gruppengrößen, Protokoll und Auswertung. Einzelne Kunden zeigt sie nicht. `experiments.db` ist im Datenbank-Explorer gesperrt, weil sie Pseudonyme den Kunden zuordnet.

## Aufbau

| Ort | Inhalt |
| --- | --- |
| `backend/modules/experiments/elements.py` | Schutzstufen aus der Webapp und umgesetzte Varianten |
| `backend/modules/experiments/register.py` | Eingaben, Status, Fristen und Kennzahlen |
| `backend/modules/experiments/assignment.py`, `statistics.py` | Zuweisung und Auswertung |
| `backend/database/experiment_store.py` | `experiments.db`, Abläufe, Widerspruch, Auskunft, Löschung |
| `webapp/shared/experiments.mjs` | Varianten binden, Ereignisse melden, Widerspruch |
| `webapp/internal-workspace/experiments.mjs` | Interne Seite |

| Methode | Pfad | Wirkung |
| --- | --- | --- |
| GET | `/api/customer/experiments` | Varianten des Kunden, hält die Zuweisung fest |
| POST | `/api/customer/experience-events` | Bis zu 20 Ereignisse. Unpassende zu beendeten Experimenten entfallen still. |
| GET | `/api/customer/experiments/participation` | Widerspruch und laufende Vergleiche |
| POST | `/api/customer/experiments/objection` | Widersprechen oder zurücknehmen |
| GET, POST | `/api/internal/experiments` | Register, neues Experiment |
| POST | `/api/internal/experiments/elements/release` | Schutzstufen freigeben, nur `legal` |
| POST | `/api/internal/experiments/{id}/approvals`, `/start`, `/shutdown`, `/evaluations` | Freigeben, starten, abschalten, auswerten |

## Personenbezug

| Tabelle | Auskunft | Löschung |
| --- | --- | --- |
| `experiment_pseudonyms` | Pseudonym selbst nicht enthalten | Löschlauf, Widerspruch, Fristablauf |
| `experiment_assignments`, `experiment_observations` | ja | Löschlauf, Widerspruch, Fristablauf |
| `experiment_objections` | ja | Löschlauf |

Register, Protokoll und Auswertungen enthalten nur Namen von Mitarbeitenden und Summen.

## Übergangslösung

| Punkt | Festlegung |
| --- | --- |
| Heute | SQLite-Datei `experiments.db`, Ereignisse einzeln über die API |
| Ziel | Eigenes Schema in PostgreSQL mit eigenen Rechten, Ereignisse gebündelt über eine Warteschlange |
| Auslöser | Mehrere Serverinstanzen oder dauerhaft mehr als 50 Ereignisse je Sekunde. Der Wert ist eine Annahme. |
| Schnittstelle | `experiment_store`, die Fachregeln in `modules/experiments` kennen die Datenbank nicht |
| Migration | Tabellen mit Kennungen und Pseudonymen übernehmen, damit Zuweisungen gleich bleiben |
| Abnahme | `tests/test_experimente.py` gegen das Zielsystem, gleiche Varianten für bestehende Kunden |

## Vor dem ersten Start offen

- Rechtsgrundlage, Abwägung und Datenschutz-Folgenabschätzung (Art. 6 und 35 DSGVO)
- Ob das Melden von Klicks eine Einwilligung braucht (§ 25 TDDDG), auch ohne Speicherung im Gerät
- Information der Kunden über Messung und Widerspruch (Art. 13 und 21 DSGVO). Der Text unter **Meine Daten** ist ein Entwurf.
- Ob Summen kleiner Gruppen und verbleibende Daten nach der Löschung anonym sind
- Messung auf der Website für Besucher ohne Anmeldung

## Testarten (Schritt 54, E42)

Zwei Personen, eine davon mit der Rolle `legal`, geben eine Art frei: Stellen der Stufe `open`, längste Laufzeit, erlaubte Kennzahlen, Abbruchregel, Schwelle und Abwägung mit Folgenabschätzung. Wer die Art einträgt, ist die erste Person.

- Ein Entwurf mit gleicher Stelle, gleicher Abbruchregel und höchstens der genannten Laufzeit und Kennzahlen startet beim nächsten Tageslauf `experiment-start`, ohne eigene Freigabe. Im Protokoll steht `Testregel` und die Nummer der Art.
- Bricht in einer Variante der Anteil abgebrochener Eingaben um mehr als die Schwelle über dem Standard aus, schaltet die Regel ab. Das gilt erst ab 100 zugeteilten Kunden je Gruppe (`experiment-start-v1`).
- Eine geänderte Schutzliste oder die Rücknahme der Art schaltet ab. Zurücknehmen darf jede Person allein.
- Stellen der Stufe `rights` brauchen weiter je Experiment zwei Freigaben.
- Die Datenbank erlaubt einen Start nur mit zwei Freigaben oder mit einer freigegebenen Art.

API: `POST /api/internal/experiments/kinds`, `…/kinds/{id}/approvals`, `…/kinds/{id}/revocation`.

Es läuft weiterhin kein echtes Experiment, und vor der Rechtsprüfung E25 soll keine Art freigegeben werden.
