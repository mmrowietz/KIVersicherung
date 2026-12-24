# Schadenmeldung und Vertragszuordnung

Teil 1 der Schadenbearbeitung (Schritt 13 im [Umsetzungsplan](umsetzungsplan.md)). Kunden und Mitarbeitende melden einen Schaden. Der Vertragsstand am Schadentag bestimmt, ob Versicherungsschutz bestand. Teil 2 ergänzt Prüfung und Entscheidung, Teil 3 die Zahlung.

## Abnahmekriterien

1. Kunden melden Schäden zu eigenen Verträgen im Portal, Mitarbeitende erfassen sie intern. Jeder Schaden hat einen Kunden, einen Vertrag und eine eindeutige Schadennummer.
2. Die Angaben des Kunden bleiben unverändert gespeichert. Ergänzungen sind neue Einträge.
3. Die Zuordnung hält Vertrag, Schadentag, Schadenart, Produktversion, Leistungsgrenze und das Ergebnis der Deckungsprüfung fest. Eine geänderte Zuordnung ist begründet, die frühere bleibt erhalten.
4. Ohne Schutz am Schadentag wird die Meldung gespeichert und als nicht versichert gekennzeichnet.
5. Kunden sehen Stand, eigene Angaben und Ergebnis der Deckungsprüfung. Interne Notizen und Begründungen von Zuordnungen sehen sie nicht. Fremde Schäden sind nicht erreichbar.
6. Meldung, Zuordnung und Eingangsbestätigung entstehen gemeinsam oder gar nicht.
7. Eine wiederholte gleiche Meldung legt keinen zweiten Schaden an.
8. Schadendaten sind Teil von Auskunft und Löschung. Ein offener Schaden verhindert die Löschung des Vertrags.

## Regeln

| Regel | Festlegung |
| --- | --- |
| Schadenarten | Je Sparte definiert (`line_claims.py`): Sachschaden, Personenschaden, Vermögensschaden, Schlüsselverlust. Jede Art gehört zu einer Leistung. |
| Umfang | Eine Schadenart ist versichert, wenn die Produktversion am Schadentag die Leistung enthält. Schlüsselverlust enthält nur `demo-3`. |
| Schutz am Schadentag | Der Vertrag ist an diesem Tag aktiv, und der Kunde ist an diesem Tag Versicherungsnehmer. |
| Schadentag | Höchstens heute. Tage vor Beginn oder nach Ende sind zulässig und führen zu „nicht versichert“. |
| Kunde | Im Portal das angemeldete Konto. Intern der Versicherungsnehmer am Schadentag. Er bleibt am Schaden, auch wenn der Vertrag übertragen wird. |
| Zuordnung ändern | Nur intern, mit Begründung und nur zu Verträgen, die dieser Kunde hat oder hatte. |
| Spätere Vertragsänderung | Ändert sich der Vertragsstand rückwirkend, zeigt die interne Ansicht die Abweichung. Eine neue Zuordnung übernimmt sie, automatisch geschieht nichts. |
| Eingeschränkte Verarbeitung | Während einer [Einschränkung](auskunft-loeschung.md) sind keine Einträge möglich. |

„Versichert“ bedeutet nur, dass Schutz bestand. Es ist keine Zusage einer Leistung. Die Vorgänge `claim_report` und `claim_reassignment` mit ihren Folgen stehen im [Vorgangskatalog](vorgangskatalog.md), die Regelversion ist `phv-claims-demo-v1`.

## Umsetzung

- `backend/modules/products/claim_rules.py` und `line_claims.py`: Regel der Produktversion und Schadenarten der Sparte.
- `backend/modules/claims/`: `models.py` prüft Eingaben, `service.py` die Deckung, `repository.py` führt das Protokoll und die Ansichten.
- `backend/database/claim_store.py`: Vorgänge in je einer Transaktion.
- Migration v018: `claims` (Nummer und Kunde), `claim_statements` (Angaben des Kunden), `claim_assignments` (Feststellung des Versicherers), `claim_notes` (interne Notizen), dazu `documents.claim_id`.
- `webapp/customer-portal/claims.mjs` und `webapp/internal-workspace/claims.mjs`: **Meine Schäden** im Portal und **Schäden** in der internen Steuerung.

## Schnittstellen

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/customer/claims` | Eigene Schäden und Schadenarten |
| POST | `/api/customer/claims` | `policy_id`, `occurred_on`, `damage_kind`, `description`, optional `location`, `claimant`, `estimated_amount` |
| GET | `/api/customer/claims/{id}` | Eigener Schaden mit eigenen Angaben |
| POST | `/api/customer/claims/{id}/statements` | `description` |
| GET | `/api/internal/claims?search=` | Die 100 neuesten Schäden und ihre Gesamtzahl. Gesucht wird nach dem Anfang von Schadennummer oder Policen-ID. |
| POST | `/api/internal/claims` | wie im Portal |
| GET | `/api/internal/claims/{id}` | dazu Zuordnungen, Notizen und Abweichung vom heutigen Vertragsstand |
| POST | `/api/internal/claims/{id}/statements` | `description`, etwa nach einem Anruf |
| POST | `/api/internal/claims/{id}/notes` | `text` |
| POST | `/api/internal/claims/{id}/assignment` | `policy_id`, `occurred_on`, `damage_kind`, `reason` |

## Architekturentscheidung

Angaben des Kunden und Feststellungen des Versicherers sind getrennt gespeichert. So bleibt nachvollziehbar, was gemeldet wurde und was daraus abgeleitet ist. Die geplante [automatische Auswertung](schadenauswertung.md) liest die Angaben und macht Vorschläge. Eine Feststellung entsteht weiterhin nur durch eine Person.

Der Stand wird aus den Einträgen abgeleitet und nicht gespeichert. In Teil 1 gibt es nur „Gemeldet“.

## Grenzen

- Schäden lassen sich noch nicht prüfen, entscheiden oder abschließen. Deshalb gilt jeder gemeldete Schaden als offen, auch ein irrtümlich gemeldeter.
- Fotos und andere Dateien können nicht hochgeladen werden. Dafür fehlen Dateiablage und Prüfung auf Schadsoftware.
- Angaben zu Geschädigten stehen als Freitext am Schaden. Eine eigene Beteiligtenverwaltung fehlt.
- Schadenarten, Texte und Grenzen sind fiktiv. Obliegenheiten, Meldefristen und Ausschlüsse sind nicht abgebildet. Es erfolgt kein Versand.
