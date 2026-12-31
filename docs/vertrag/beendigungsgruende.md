# Vorgegebene Storno- und Widerrufsgründe

Storno und Antragswiderruf akzeptieren ausschließlich Kennungen aus dem Katalog der gebundenen Produktversion. Freitext und fehlende oder unzulässige Kennungen werden zurückgewiesen.

## Definition

- `backend/modules/products/line_reasons.py` enthält die versionierten Spartenkataloge mit Kennung und Bezeichnung je Vorgangsart.
- Die Produktversion definiert in `termination_reasons` die zulässigen Teilmengen. Der Katalog muss zum Produkt und zur Sparte der Annahmeregeln passen.
- Die fiktive Privathaftpflicht erlaubt beim Storno Kundenwunsch, Ersatzvertrag und Doppelvertrag. Beim Widerruf sind Kundenwunsch und doppelter Antrag auswählbar.
- Neue fachliche Änderungen an Katalogen erhalten neue Versionen. Bereits gebundene Produktversionen und historische Gründe bleiben nachvollziehbar.

Gründe des Versicherers und die Sonderkündigung nach einer Beitragserhöhung sind davon getrennt und stehen im [Vorgangskatalog](../betrieb/vorgangskatalog.md).

## Verarbeitung

Die Webapp lädt die Auswahl über `GET /api/internal/products/versions`. Die vorhandenen Felder `reason` in `POST /api/internal/policies/{id}/cancel` und `POST /api/internal/applications/{id}/revoke` enthalten die Kennung, etwa `customer_request`. Das Backend prüft die Kennung erneut anhand der Produktversion und Vorgangsart.

Fristprüfungen speichern Kennung, damalige Bezeichnung, Produktkatalogversion und Spartenkatalogversion in [`change_reviews`](aenderungspruefungen.md). Ältere Einträge mit Freitext bleiben unverändert erhalten. Begründungen für Vertragsänderungen und Kundenänderungen bleiben weiterhin Freitext.
