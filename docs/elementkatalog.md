# Elementkatalog der Kundensicht

Umgesetzt mit Schritt 28. Jedes Formular und jeder eigenständige Knopf der Website und des Kundenportals trägt einen festen Schlüssel. Hinzu kommen Menüs, wichtige Links und einzelne Pflichttexte. Der Katalog steht in `webapp/shared/elements.mjs` (Fassung `elemente-v1`), im HTML steht der Schlüssel als `data-element`.

Gemessen wird noch nichts. Zuweisung, Varianten und Ereignisse folgen mit [Schritt 32](experimente-kundenverhalten.md).

## Regeln

- Aufbau: `public|portal.<Bereich>.<Element>`, etwa `portal.dispute.file_form`. Der erste Teil nennt den Ort, für den das Element gebaut ist. Gemeinsame Formulare behalten ihren Schlüssel auf beiden Seiten. Bei einer Auswertung zählt zusätzlich der Bereich der Seite.
- Ein Schlüssel bleibt fest und wird nicht für ein anderes Element wiederverwendet. Ändert sich die Bedeutung, entsteht ein neuer Schlüssel.
- Neue Formulare und Knöpfe der Kundensicht brauchen einen Eintrag. `tests/elements.test.mjs` schlägt sonst fehl.
- Formulare, die nur Mitarbeitende sehen, stehen nicht im Katalog.

## Schutz

| Stufe | Bedeutung |
| --- | --- |
| `fixed` | Keine Varianten: Beiträge, Unterlagen, Zustimmungen, Belege |
| `rights` | Rechte wie Widerruf, Kündigung und Einspruch. Eine Variante darf den Weg nicht erschweren |
| `open` | Varianten möglich |

Die Einstufung ist ein Vorschlag. Bis zur Freigabe durch die Rolle `legal` gelten alle Elemente als `fixed`.

## Tests

`node --test tests/elements.test.mjs` prüft, dass Schlüssel eindeutig sind, jeder vergebene im Katalog steht und jeder katalogisierte vorkommt.
