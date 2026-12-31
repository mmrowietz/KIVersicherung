# Leistungen und Bedingungen im Produkt

Umgesetzt mit [Schritt 29](../betrieb/umsetzung-aenderungen.md) (`AP-10`). Grundlage für Schadendialog und Zuordnung, Marktvergleich, Chatbot und Schadenauswertung.

## Abnahme

| Kriterium | Nachweis |
| --- | --- |
| Jede Leistung hat Text und Merkmale. Lücken und unbekannte Schlüssel fallen auf | Die Produktversion prüft das beim Laden, `tests/test_leistungen.py` |
| Bedingungen stehen in den Unterlagen vor der Zustimmung und auf der Produktseite | `tests/test_leistungen.py`, gleicher Wortlaut aus einer Quelle |
| Ein Vertrag zeigt die Bedingungen seiner Version am gewählten Tag | `tests/test_leistungen.py` mit Tarifwechsel |
| Wechsel in die neue Version | `tests/test_leistungen.py`, `tests/test_tarifwechsel.py` |
| Beiträge und Unterlagen von `demo-1` bis `demo-3` unverändert | Beiträge im Test festgehalten, Unterlagen einmalig mit dem Stand davor verglichen |

## Tarif `demo-4`

Fiktive Leistungen nach dem Vorschlag E22. Grundbeiträge 60 EUR (Schadenbedarf) und 14 EUR (Fixkosten), sonst Faktoren und Regeln wie `demo-3`.

| Leistung | Grenze je Schaden | Selbstbeteiligung | Schadenart |
| --- | --- | --- | --- |
| Sachschäden, Personenschäden, Vermögensschäden | je 20 Mio. EUR | – | wie bisher |
| Schäden an gemieteten Räumen | 5 Mio. EUR | – | `rental_damage` |
| Schäden an geliehenen Sachen | 50.000 EUR | 150 EUR | `borrowed_item` |
| Schäden bei Gefälligkeiten | 100.000 EUR | – | `favour_damage` |
| Verlust privater Schlüssel | 50.000 EUR | – | `key_loss` |
| Verlust beruflicher Schlüssel | 50.000 EUR | 150 EUR | `work_key_loss` |
| Schäden durch kleine Kinder | 100.000 EUR | – | `child_damage` |
| Forderungsausfall | 20 Mio. EUR | – | `bad_debt` |

Für alle Leistungen ausgeschlossen: Vorsatz, Beruf (außer beruflichen Schlüsseln), versicherungspflichtige Fahrzeuge, Ansprüche aus dem eigenen Haushalt.

## Aufbau

- `coverage_features.py`: Merkmalskatalog `deckungsmerkmale-v1` mit festen Schlüsseln und Werten. Eigene Leistungen, Schäden und Marktprodukte verwenden denselben Katalog. Ein Schlüssel wird nie umgedeutet.
- `line_coverages.py`: Leistungen der Sparte mit Leistungsversprechen (`terms`), Deckungsmerkmalen (`requires`, alle müssen zutreffen), Ausschlüssen (`exclusions`), Grenze und Selbstbeteiligung. `part_of` nennt die Leistung, die frühere Versionen zusammenfassen. Der Tarifvergleich zeigt sie dann als aufgeteilt, nicht als entfallen.
- `ProductVersion.general_exclusions`: Ausschlüsse für alle Leistungen. `None` kennzeichnet Versionen ohne gegliederte Leistungen. Nur `demo-1` bis `demo-3` sind so geführt.
- `conditions.py`: Bedingungen als Text für Produktseite, Unterlagen und Vertrag.
- Jedes Leistungsversprechen hat eine Kennung aus Leistung und Nummer, etwa `favours.1`. Versionen sind unveränderlich, geänderte Texte brauchen eine neue Version.
- Berechnungen und Angebote speichern weiter nur die Kurzfassung. Die Bedingungen folgen aus der gespeicherten Produktversion.

## Schäden

- Die neuen Schadenarten stehen in jeder Meldung zur Wahl. Ein älterer Tarif prüft sie als allgemeine Art, etwa Schäden an gemieteten Räumen als Sachschaden. Den Forderungsausfall kennt er nicht. Die Abbildung steht in `LATER_KINDS` in `claim_rules.py`.
- Die Schadenakte zeigt die Selbstbeteiligung. Wer entscheidet, berücksichtigt sie beim Betrag.

## Schnittstellen

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/public/product-catalog` | Je Version `contents` mit Versprechen und Merkmalen, `conditions` als Text |
| GET | `/api/{internal\|customer}/policies/{id}/conditions?effective_at=` | Bedingungen der Version an diesem Tag, ohne Angabe heute. Kunden nur für ihre eigene Zeit |

## Grenzen

- Merkmale und Ausschlüsse werden noch nicht mit einem Schaden abgeglichen. Das folgt mit Schritt 30. Bis dahin entscheidet die gewählte Schadenart über den Versicherungsschutz.
- Die Selbstbeteiligung wird angezeigt, aber nicht abgezogen, weil die Schadenhöhe nur eine Angabe des Kunden ist.
- Alle Texte, Beträge und Ausschlüsse sind erfunden und rechtlich nicht geprüft.
