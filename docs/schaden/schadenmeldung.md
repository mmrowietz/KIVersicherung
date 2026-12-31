# Schadenmeldung und Vertragszuordnung

Teil 1 der Schadenbearbeitung (Schritt 13 im [Umsetzungsplan](../plaene/umsetzungsplan.md)). Kunden und Mitarbeitende melden einen Schaden. Er beschreibt das Ereignis und besteht aus einem oder mehreren Teilschäden. Der Vertragsstand am Schadentag bestimmt je Teilschaden, ob Versicherungsschutz bestand. Teil 2 ist die [Prüfung und Entscheidung](schadenentscheidung.md), Teil 3 die [Zahlung](schadenzahlung.md).

## Abnahmekriterien

1. Kunden melden Schäden zu eigenen Verträgen im Portal, Mitarbeitende erfassen sie intern. Jeder Schaden hat einen Kunden, einen Vertrag und eine eindeutige Schadennummer.
2. Die Angaben des Kunden bleiben unverändert gespeichert. Ergänzungen sind neue Einträge.
3. Die Zuordnung hält Vertrag und Schadentag fest. Je Teilschaden kommen Schadenart, Produktversion, Leistungsgrenze und das Ergebnis der Deckungsprüfung hinzu. Eine geänderte Zuordnung ist begründet, die frühere bleibt erhalten.
4. Ohne Schutz am Schadentag wird die Meldung gespeichert und als nicht versichert gekennzeichnet. Ein Schaden kann teilweise versichert sein.
5. Kunden sehen Stand, eigene Angaben und Ergebnis der Deckungsprüfung. Interne Notizen und Begründungen von Zuordnungen sehen sie nicht. Fremde Schäden sind nicht erreichbar.
6. Meldung, Zuordnung und Eingangsbestätigung entstehen gemeinsam oder gar nicht.
7. Eine wiederholte gleiche Meldung legt keinen zweiten Schaden an.
8. Schadendaten sind Teil von Auskunft und Löschung. Ein offener Schaden verhindert die Löschung des Vertrags.
9. Jeder Schaden hat mindestens einen Teilschaden. Weitere lassen sich nachmelden und folgen der geltenden Zuordnung.

Je Teilschaden entsteht mit der Meldung auch eine [Reserve](schadenreserven.md).

## Regeln

| Regel | Festlegung |
| --- | --- |
| Schadenarten | Je Sparte definiert (`line_claims.py`): Sachschaden, Personenschaden, Vermögensschaden, Schlüsselverlust und sechs genauere Arten für [gegliederte Leistungen](../vertrag/leistungen-bedingungen.md). Jede Art gehört zu einer Leistung. Alle deckenden Leistungen ermittelt der [Schadendialog](schadendialog.md). |
| Ebenen | Der Schaden ist das Ereignis: Nummer, Tag, Ort, Hergang, Kunde und Vertrag. Ein Teilschaden hat Schadenart, Beschreibung, geschädigte Person und geschätzte Höhe. |
| Anzahl | 1 bis 20 Teilschäden, fortlaufend nummeriert. Zwei Teilschäden mit denselben Angaben sind nicht möglich. |
| Umfang | Eine Schadenart ist versichert, wenn die Produktversion am Schadentag die Leistung enthält. Schlüsselverlust enthalten `demo-3` und `demo-4`. Ältere Tarife prüfen eine genauere Art als allgemeine. |
| Schutz am Schadentag | Der Vertrag ist an diesem Tag aktiv, und der Kunde ist an diesem Tag Versicherungsnehmer. |
| Schadentag | Höchstens heute. Tage vor Beginn oder nach Ende sind zulässig und führen zu „nicht versichert“. |
| Kunde | Im Portal das angemeldete Konto. Intern der Versicherungsnehmer am Schadentag. Er bleibt am Schaden, auch wenn der Vertrag übertragen wird. |
| Zuordnung ändern | Nur intern, mit Begründung und nur zu Verträgen, die dieser Kunde hat oder hatte. Dabei lassen sich Schadenarten berichtigen. Alle Teilschäden werden neu geprüft. |
| Spätere Vertragsänderung | Ändert sich der Vertragsstand rückwirkend, zeigt die interne Ansicht die Abweichung. Eine neue Zuordnung übernimmt sie, automatisch geschieht nichts. |
| Eingeschränkte Verarbeitung | Während einer [Einschränkung](../recht/auskunft-loeschung.md) sind keine Einträge möglich. |

„Versichert“ bedeutet nur, dass Schutz bestand. Es ist keine Zusage einer Leistung. „Nicht versichert“ ist ebenso ein vorläufiger Befund: Das Schreiben sagt, dass eine Person ihn prüft und entscheidet, und bittet um fehlende Angaben. Den Weg zum Einspruch nennt erst die Entscheidung. Die Vorgänge `claim_report`, `claim_item_report` und `claim_reassignment` mit ihren Folgen stehen im [Vorgangskatalog](../betrieb/vorgangskatalog.md), die Regelversion ist `phv-claims-demo-v1`.

## Umsetzung

- `backend/modules/products/claim_rules.py` und `line_claims.py`: Regel der Produktversion und Schadenarten der Sparte.
- `backend/modules/claims/`: `models.py` prüft Eingaben, `service.py` die Deckung, `repository.py` führt das Protokoll und die Ansichten.
- `backend/database/claim_store.py`: Vorgänge in je einer Transaktion.
- Migration v018: `claims` (Nummer und Kunde), `claim_statements` (Hergang und Ergänzungen), `claim_items` (gemeldete Teilschäden), `claim_assignments` (Vertrag und Schadentag), `claim_item_assessments` (Schadenart und Deckung je Teilschaden), `claim_notes` (interne Notizen), dazu `documents.claim_id`.
- `webapp/customer-portal/claims.mjs` und `webapp/internal-workspace/claims.mjs`: **Meine Schäden** im Portal und **Schäden** in der internen Steuerung.

## Schnittstellen

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/customer/claims` | Eigene Schäden und Schadenarten |
| POST | `/api/customer/claims` | `policy_id`, `occurred_on`, `description`, optional `location`, dazu `items` mit je `damage_kind`, `description`, optional `claimant`, `estimated_amount`. Optional `instant_decision` und `notice_version`, siehe [Einwilligung](../recht/sofortentscheidung-einwilligung.md) |
| GET | `/api/customer/claims/{id}` | Eigener Schaden mit eigenen Angaben |
| POST | `/api/customer/claims/{id}/statements` | `description` |
| POST | `/api/customer/claims/{id}/instant-decision` | `granted`, beim Einwilligen `notice_version` |
| POST | `/api/customer/claims/{id}/items` | Ein weiterer Teilschaden mit denselben Feldern |
| GET | `/api/internal/claims?search=` | Die 100 neuesten Schäden und ihre Gesamtzahl. Gesucht wird nach dem Anfang von Schadennummer oder Policen-ID. |
| POST | `/api/internal/claims` | wie im Portal |
| GET | `/api/internal/claims/{id}` | dazu Zuordnungen, Notizen und Abweichung vom heutigen Vertragsstand |
| POST | `/api/internal/claims/{id}/statements` | `description`, etwa nach einem Anruf |
| POST | `/api/internal/claims/{id}/items` | wie im Portal |
| POST | `/api/internal/claims/{id}/notes` | `text` |
| POST | `/api/internal/claims/{id}/assignment` | `policy_id`, `occurred_on`, `reason`, optional `damage_kinds` als Nummer des Teilschadens zu Schadenart |

## Architekturentscheidung

Angaben des Kunden und Feststellungen des Versicherers sind getrennt gespeichert. So bleibt nachvollziehbar, was gemeldet wurde und was daraus abgeleitet ist. Die [Auswertung mit KI](schadenauswertung.md) liest die Angaben erfundener Schäden und macht Vorschläge. Eine Feststellung entsteht weiterhin nur durch eine Person.

Teilschäden sind eine eigene Ebene, weil sich Deckung, Höhe und Geschädigte innerhalb eines Ereignisses unterscheiden. Prüfung, Entscheidung und Zahlung in Teil 2 und 3 setzen ebenfalls dort an. Vertrag und Schadentag gehören zum Ereignis und gelten für alle Teilschäden.

Der Stand wird aus den Einträgen abgeleitet und nicht gespeichert. In Teil 1 gibt es nur „Gemeldet“.

## Grenzen

- Fotos und andere Dateien kommen nach der Meldung hinzu, siehe [Dateianhänge](../betrieb/dateianhaenge.md). Das Meldeformular selbst nimmt keine an.
- Angaben zu Geschädigten stehen als Freitext am Teilschaden. Eine eigene Beteiligtenverwaltung fehlt.
- Schadenarten, Texte und Grenzen sind fiktiv. Obliegenheiten, Meldefristen und Ausschlüsse sind nicht abgebildet. Der [Versand](../betrieb/dokumentenversand.md) ist simuliert.
