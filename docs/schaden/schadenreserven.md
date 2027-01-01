# Schadenreserven

Für jeden gemeldeten Teilschaden bildet der Versicherer eine Reserve: den Betrag, mit dem er voraussichtlich noch rechnen muss. Vorgabe vom 24. Dezember 2026: vorerst pauschal, definiert je Sparte und Produkt für jede Schadenart. Später sollen statistische Modelle folgen.

## Abnahmekriterien

1. Mit jeder Meldung und Nachmeldung entsteht in derselben Transaktion eine Reserve je Teilschaden.
2. Die Sparte legt je Schadenart einen Betrag fest. Eine Produktversion kann ihn ersetzen. Es gilt die Produktversion am Schadentag.
3. Ohne einen Betrag für jede Schadenart ist eine Produktversion mit Schadenmeldung ungültig.
4. Zuordnung und Entscheidung passen die Reserve an. Frühere Reserven bleiben gespeichert.
5. Jede Reserve nennt Grundlage, Verfahren und Regelversion.
6. Kunden sehen keine Reserven, auch nicht in Schreiben. In der Auskunft wird der Betrag als zurückgehalten gekennzeichnet.

## Regeln

| Lage des Teilschadens | Reserve | Grundlage |
| --- | --- | --- |
| Versichert, noch nicht entschieden | Pauschale der Schadenart, höchstens die Leistungsgrenze | `estimate` |
| Leistung oder Teilleistung entschieden | Entschiedener Betrag abzüglich [Zahlungen](schadenzahlung.md) | `decision` |
| Abgelehnt oder geschlossen | 0 | `no_benefit` |
| Abgelehnt, aber [Klage gegen den Kunden](abwehr-fuer-kunden.md) läuft | Pauschale der Schadenart | `estimate` |
| Leistung entschieden, Klage läuft | mindestens die Pauschale | `estimate` oder `decision` |
| Kein Versicherungsschutz | 0 | `not_insured` |

Fiktive Pauschalen der Privathaftpflicht (`phv-reserven-v1`):

| Schadenart | Betrag |
| --- | --- |
| Sachschaden | 1.500 EUR |
| Personenschaden | 10.000 EUR |
| Vermögensschaden | 3.000 EUR |
| Schlüsselverlust | 800 EUR |

`demo-4` nutzt `phv-reserven-v2` mit denselben Beträgen und zusätzlich: gemietete Räume 1.500 EUR, geliehene Sachen 500 EUR, Gefälligkeit 1.000 EUR, berufliche Schlüssel 1.500 EUR, kleine Kinder 800 EUR, Forderungsausfall 5.000 EUR. Ältere Tarife verwenden für diese Arten den Betrag der allgemeinen Art.

Auch die Pauschale mindert sich um bereits Gezahltes, etwa wenn eine Entscheidung entfallen ist. Eine Rückforderung ergibt keine negative Reserve.

Die geschätzte Höhe aus der Meldung ändert die Pauschale nicht.

## Umsetzung

- `backend/modules/products/claim_reserves.py`: Beträge der Sparte (`LineReserves`) und Regel der Produktversion (`ReserveRules`). Die Werte stehen in `line_claims.py`.
- `backend/modules/claims/reserves.py`: Reserve aus dem Stand des Teilschadens.
- Folge `update_claim_reserves` im [Vorgangskatalog](../betrieb/vorgangskatalog.md) für Meldung, Nachmeldung, Zuordnung, Prüfung, Entscheidung und Zahlung. Sie speichert nur Änderungen.
- Migration v020: `claim_reserves`, wird nur ergänzt. Für Schäden aus der Zeit davor entsteht die Reserve mit dem nächsten Vorgang, etwa der Prüfung.
- **Interne Steuerung → Schäden** zeigt die Summe aller Reserven, die Reserve je Teilschaden und ihren Verlauf.

## Statistische Modelle (geplant)

Ein neues Verfahren wird unter eigenem Namen in `METHODS` und `ESTIMATORS` ergänzt und in einer neuen Regelversion ausgewählt. Es erhält Regel und Teilschaden und liefert einen Betrag. Meldung, Entscheidung und Speicherung bleiben unverändert.

- **Grundlage:** Gespeichert sind schon heute alle Schätzungen mit Verfahren sowie die späteren Entscheidungen. Daran lässt sich die Abweichung messen.
- **Auslöser für den Wechsel:** genug entschiedene Schäden je Schadenart. Menge, Methodik und Verantwortung legt Entscheidung E14 fest.
- **Abnahme:** Das Modell läuft zuerst neben der Pauschale und wird auf nicht verwendeten Schäden mit ihr verglichen. Gleiche Eingaben und Modellversion ergeben denselben Betrag. Bei Ausfall gilt die Pauschale.
- Ein Modell, das außer der Schadenart weitere Merkmale braucht, erhält sie als eigene, gespeicherte Eingabe. Die [automatische Auswertung](schadenauswertung.md) kann solche Merkmale liefern.

## Architekturentscheidung

Die Reserve gehört zum Teilschaden, weil Schadenart, Deckung und Entscheidung dort liegen. Die Reserve eines Schadens ist die Summe. Sie ist ein Protokoll statt eines Felds am Schaden, damit der Stand zu jedem Zeitpunkt nachvollziehbar bleibt.

## Grenzen

- Nur Einzelreserven für gemeldete Schäden. Reserven für noch nicht gemeldete Schäden, Regulierungskosten und Rückversicherung fehlen.
- Die Pauschale wird je Teilschaden auf die Leistungsgrenze begrenzt, nicht über alle Teilschäden zusammen.
- Kosten der Abwehr stehen als eigene Reserve beim Verfahren und nicht hier.
- Eine manuelle Anpassung im Einzelfall ist nicht vorgesehen. Die Rückstellung einer [Rente](personenschaeden-renten.md#renten) bestätigt die Versicherungsmathematik getrennt davon.
- Beträge sind fiktiv und weder versicherungsmathematisch noch bilanziell geprüft.
