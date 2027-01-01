# Produktentwicklung: As-if-Auswertung und Preis je Leistung

Stand 26. Dezember 2026, Schritte 34 und 35 der [Umsetzung](../betrieb/umsetzung-aenderungen.md). Die Seite **Interne Steuerung → Produktentwicklung** (`/intern#/product-development`) erprobt zwei Verfahren an erzeugten Daten. **Alle Schäden, Tarife und Preise dort sind erfunden.** Aussagen über echte Kunden oder den Markt lassen sich daraus nicht ableiten.

## Abnahmekriterien

1. Eine geplante Leistung wird mit denselben Deckungsregeln geprüft wie eine bestehende. Das Ergebnis nennt neu gedeckte, schon gedeckte, offene und nicht betroffene Fälle mit Beträgen.
2. Fehlt eine Angabe, zählt der Fall als offen und nie als „nicht betroffen“. Die fehlenden Merkmale sind genannt.
3. Jede Kostenzahl hat eine Bandbreite von 95 %. Weniger als 30 Fälle sind als dünne Grundlage gekennzeichnet.
4. Die Auswertung öffnet den Vertragsbestand nicht. Ein Test belegt das.
5. An künstlichen Tarifen findet das Verfahren die vorgegebenen Preise je Leistung innerhalb seiner Bandbreite.
6. Leistungen, die immer gemeinsam vorkommen, erscheinen als Paket. Was sich nicht trennen lässt, bleibt ohne Preis.
7. Der Nachbau eines Tarifs nennt seine Abweichung bei Profilen, mit denen er nicht erstellt wurde.
8. Eingaben, Regelversionen und Ergebnisse bleiben unverändert gespeichert.

## Verfahren

| Regel | Inhalt |
| --- | --- |
| `erzeugte-schaeden-v1` | Schäden mit Merkmalen aus einem Startwert. Gleiche Eingaben ergeben dieselben Schäden. Ein Teil der Angaben fehlt absichtlich |
| `as-if-v1` | Mehrkosten einer Leistungsidee gegenüber dem heutigen Produkt, nach Grenze und Selbstbehalt |
| `kuenstliche-tarife-v1` | Tarife erfundener Anbieter mit vorgegebenen Preisen je Leistung |
| `preis-je-leistung-v1` | Vergleich von Tarifen desselben Anbieters. Kosten und Gewinn des Anbieters fallen dabei heraus |

Gemessen mit zwölf Anbietern: In 95 von 100 Durchläufen lagen alle vorgegebenen Preise in der gemeinsamen Bandbreite.

## Aufbau

- `backend/modules/analytics/`: `claim_samples.py`, `as_if.py`, `linear.py`, `tariff_samples.py`, `benefit_prices.py`
- `backend/database/analysis_store.py`: eigene Datenbank `data/analysis.db` mit sieben Tabellen, nur anfügen
- `webapp/internal-workspace/product-development.mjs`
- Vorgänge der Kategorie Produktentwicklung im [Vorgangskatalog](../betrieb/vorgangskatalog.md), Tests in `tests/test_produktentwicklung.py`

| Methode | Pfad unter `/api/internal/product-development` | Inhalt |
| --- | --- | --- |
| GET | – | Schadensätze, Ideen, Tarifsätze, Ergebnisse |
| POST | `/claims`, `/tariffs` | Daten erzeugen |
| POST | `/ideas`, `/ideas/{id}/simulations` | Leistungsidee speichern, auswerten |
| POST | `/tariffs/{id}/estimates` | Preise schätzen |

## Übergangslösung

| Punkt | Festlegung |
| --- | --- |
| Zielsystem | Gemeldete Schäden ohne Personenbezug und freigegebene Marktpreise |
| Auslöser | Rechtsprüfung zu E27 für Schäden, freigegebene Quellen im [Marktkatalog](marktkatalog.md) für Preise |
| Schnittstelle | Fälle mit `amount` und `facts`, Tarife mit `provider`, `benefits` und Beitrag je Profil |
| Datenmigration | Keine, neue Sätze kommen hinzu |
| Abnahme | Die vorhandenen Tests, dazu Vergleich mit einem bekannten Produkt |

## Grenzen

- Nicht gemeldete Schäden und verändertes Verhalten nach Einführung einer Leistung sind nicht abgebildet.
- Preise sind Schätzungen aus Unterschieden zwischen Tarifen. Sie sagen nichts über Schadenkosten.

## Neu rechnen von selbst (Schritt 54)

Der Tageslauf `product-ideas` rechnet jede Leistungsidee mit den neuesten erzeugten Schäden, wenn es für Schäden, Produktversion, `as-if`-Regel und Zuordnungsregel noch kein Ergebnis gibt. Der Erfasser ist `Rechenregel`. Passt eine alte Idee nicht mehr zum Produkt, zählt sie als Fehler und die übrigen laufen weiter.
