# Tarife automatisch vorschlagen

Stand 26. Dezember 2026. **Umgesetzt** als Schritt 39, der Probelauf steht aus. Eintrag `AP-43` im [Projektstand](../projektstand.md). Baut auf [Marktprodukte](marktprodukte.md) und [Marktkatalog](marktkatalog.md) auf.

## Ziel

Der Server ruft freigegebene Produktseiten ab, erkennt Tarifnamen und Leistungen nach festen Regeln und legt Vorschläge an. Eine Person bestätigt sie. Von Hand bleibt nur, was die Regeln nicht finden. Kein Agent und kein KI-Modell.

## Ausgangslage vor der Umsetzung

| Befund | Zahl |
| --- | ---: |
| Anbieter mit gemeldeter Privathaftpflicht | 80 |
| Davon mit Produktseite zur Privathaftpflicht | 52, auf 45 Websites |
| Davon nur mit Dokumentseite | 15 |
| Davon ohne Fundstelle | 13 |
| Für Abrufe freigegebene Quellen | 0 |
| Gespeicherte Seiteninhalte | 0 |

Fundstellen und Quellen waren getrennt, die Webapp rief nur Seiten vorhandener Tarife ab, Tarifnamen und Tabellenspalten erkannte keine Regel.

## Bedienung

1. **Marktvergleich**, Abschnitt Quellen: **Quellen aus den Fundstellen der Privathaftpflicht eintragen**.
2. Rolle `legal`: Unter **Prüfung offen** je Website `robots.txt` und Nutzungsbedingungen lesen und entscheiden.
3. **Produktseite jetzt abrufen** oder auf den Server warten. Er prüft stündlich, was fällig ist.
4. **Marktprodukte**, Abschnitt Tarifvorschläge: übernehmen, zuordnen oder ablehnen.
5. Beim Tarif die vorgeschlagenen Leistungen am Original prüfen und gemeinsam speichern.

Die Übersicht der Privathaftpflicht zeigt je Anbieter den nächsten offenen Schritt.

## Ablauf

| Schritt | Wer | Ergebnis |
| --- | --- | --- |
| 1. Quellen aus Fundstellen anlegen | Mitarbeitende, ein Klick | Eine Quelle je Website, noch ohne Freigabe |
| 2. Quelle prüfen | Rolle `legal`, je Website | Freigabe mit Tagesgrenze und Abstand, oder Ablehnung mit Grund |
| 3. Produktseite abrufen | Server | Gespeicherter Inhalt, erneuter Abruf alle 30 Tage |
| 4. Tarife und Leistungen erkennen | Server, feste Regeln | Vorschläge mit Textstelle und Regelversion |
| 5. Vorschlag entscheiden | Mitarbeitende | Tarif angelegt, vorhandenem Tarif zugeordnet oder abgelehnt |
| 6. Leistungen bestätigen | Mitarbeitende, alle Themen in einem Formular | Angaben mit Quelle, Fundstelle und Lesetag |

Nach Schritt 6 erscheint der Tarif im Leistungsvergleich und in der Übersicht.

## Regeln `tariferkennung-v1`

| Fall | Regel |
| --- | --- |
| Vergleichstabelle | Mindestens zwei Spalten und zwei Zeilen, die zu Vergleichsthemen passen. Die Spaltenköpfe sind Tarifnamen. Tarife als Zeilen gehen ebenso. |
| Tarifkarten | Mindestens zwei gleichrangige Überschriften auf derselben Seite, jeweils mit einer Textstelle zu einem Vergleichsthema. Mindestens ein Name klingt nach einem Tarif, etwa „Komfort“ oder „Plus“. |
| Einzelner Tarif | Überschrift mit dem Wort „Tarif“ und einem Namen |
| Kein Name | Allgemeine Wörter wie „Leistungen“, „Vorteile“, „Jetzt berechnen“, reine Beträge und Namen mit mehr als 60 Zeichen |
| Leistung aus Tabelle | Zelle mit „ja“, Haken oder Betrag: versichert. Zelle mit „nein“, Kreuz oder Strich: nicht versichert. Alles andere: nicht bekannt |
| Zwei Zeilen zum selben Thema | Bei Widerspruch nicht bekannt, bei verschiedenen Grenzen ohne Grenze |
| Reihenfolge | Eine Tabelle geht Karten vor, Karten einzelnen Überschriften |
| Häkchen als Bild | Zählt nur mit eindeutigem Alternativtext, sonst nicht bekannt |
| Leistung aus Fließtext | Nur Textstelle zeigen, keinen Zustand vorbelegen |
| Gleicher Fund | Derselbe Name auf derselben Seite erzeugt keinen zweiten Vorschlag. Ein abgelehnter kommt nicht wieder. |
| Verschwundener Tarif | Hinweis zur Prüfung, der Tarif bleibt bestehen |

Eine geänderte Regel erhält eine neue Version und wird auf gespeicherte Inhalte angewendet, ohne neuen Abruf.

## Akzeptanzkriterien

1. Aus den Fundstellen einer Sparte entstehen Quellen in einem Schritt, je Website eine. Vorhandene Quellen und Prüfungen bleiben unverändert.
2. Ohne Freigabe startet kein Abruf. Freigaben werden einzeln je Website erteilt, eine Sammelfreigabe gibt es nicht.
3. Seiten freigegebener Quellen werden auch ohne vorhandenen Tarif regelmäßig abgerufen. Tagesgrenze, Abstand und Sperre nach einer Abweisung gelten unverändert.
4. Jeder Vorschlag nennt Seite, Textstelle, Abruf und Regelversion.
5. Ein Tarif oder eine Leistung entsteht nur durch die Entscheidung einer Person. Die Entscheidung ist mit Person und Zeitpunkt gespeichert.
6. Vorbelegte Leistungen sind als Vorschlag erkennbar. Unklare Zellen stehen auf „nicht bekannt“, nie auf „nicht versichert“.
7. Ein Tarif aus einem Vorschlag ist mit dem Anbieter im Verzeichnis verknüpft. Teilen sich mehrere Gesellschaften eine Website, wählt die Person die Gesellschaft. Vorhandene Tarife lassen sich nachträglich verknüpfen.
8. Die Übersicht zeigt je Anbieter, woran es hängt: Quelle fehlt, Prüfung offen, abgelehnt, noch nicht abgerufen, kein Tarif erkannt, Vorschlag offen, erfasst.
9. Frühere Vorschläge und Entscheidungen bleiben erhalten.

## Aufbau

| Teil | Inhalt | Ort |
| --- | --- | --- |
| A. Quellen und Übersicht | Quellen aus Fundstellen, Verknüpfung Tarif zu Anbieter, Stand je Anbieter | `tariffs.py`, `landscape.py`, `market_store.py` |
| B. Erkennung | Tabellen mit Spalten lesen, Regeln, Vorschläge speichern | `tariff_rules.py`, `tariffs.py` |
| C. Abruf | Fundstellen freigegebener Quellen in die fälligen Adressen aufnehmen, Erkennung nach jedem neuen Inhalt | `directory.due()`, `market_fetch.py` |
| D. Prüfliste | Vorschlag übernehmen, zuordnen, ablehnen, Leistungen gesammelt bestätigen | `market-suggestions.mjs`, `market-explorer.mjs` |

Neue Tabellen in `market.db`, alle nur ergänzend: `market_tariff_scans` (Ergebnis je Inhalt und Regelversion), `market_tariff_suggestions`, `market_tariff_decisions`, `market_product_providers`. Vorgänge im [Vorgangskatalog](../betrieb/vorgangskatalog.md): `market_place_registration`, `market_tariff_recognition`, `market_tariff_decision`, `market_provider_link`.

| Methode | Pfad unter `/api/internal/market` | Wirkung |
| --- | --- | --- |
| POST | `/place-sources` | Quellen aus Fundstellen eintragen, leeres Objekt als Eingabe |
| POST | `/sources/{id}/fetches` | Die am längsten nicht abgerufene Produktseite einer freigegebenen Quelle abrufen |
| GET | `/suggestions` | Offene Vorschläge, verschwundene Tarife, wählbare Tarife |
| POST | `/suggestions/{id}/decisions` | `decision` ist `new` (mit `name`, `entry` oder `provider`), `assign` (mit `product_id`) oder `reject` (mit `reason`) |
| POST | `/products/{id}/value-sets` | Mehrere Leistungen gemeinsam speichern. Mit `snapshot_id` gilt der Inhalt als geprüft. |
| POST | `/products/{id}/providers` | Tarif mit `entry` aus dem Verzeichnis verknüpfen |

Speicherung und spätere Umstellung auf PostgreSQL folgen dem [Marktkatalog](marktkatalog.md#übergangslösung). Die Erkennung läuft im Server nach jedem Abruf und einmal je Stunde für neue Regelversionen.

## Tests und Probelauf

- Tests nutzen nachgebaute Seiten mit erfundenen Anbietern: Tabelle, Karten, Häkchen als Bild, eine Seite ohne Tarif, geänderte und entfallene Tarife. Fremde Originalseiten kommen nicht ins Repository.
- Ein Probelauf mit fünf bis zehn freigegebenen Websites folgt nach dem Merge. Die Tarife darauf werden einmal von Hand gezählt.
- Vorschlag für die Ausweitung auf alle Websites: Die Regeln finden mindestens 70 % der gezählten Tarife, und mindestens 80 % der Vorschläge sind richtig. Sonst werden zuerst die Regeln verbessert.

## Entscheidungen

Mit der Freigabe der Umsetzung am 26. Dezember 2026 entschieden.

| Nr. | Frage | Entscheidung |
| --- | --- | --- |
| E28 | Wer übernimmt Vorschläge? | Rolle `internal`, eine Person genügt. Es geht um öffentliche Marktdaten ohne Kundenbezug. |
| E29 | Welche Websites zuerst? | HUK-COBURG und ADAC, weil deren Angaben zum Vergleich schon vorliegen, dazu drei bis acht weitere nach Wahl der Rolle `legal` |

## Grenzen

- Der Abruf führt kein JavaScript aus. Tarife, die erst im Browser oder nach einer Eingabe erscheinen, findet er nicht.
- Wie viele der 45 Websites Tarife lesbar im Quelltext zeigen, ist unbekannt. Das zeigt erst der Probelauf.
- Bot-Schutz wird nicht umgangen. Bei Zurich ist die Quelle deshalb abgelehnt.
- Für 28 der 80 Anbieter fehlt eine Produktseite. Sie bleiben beim Erfassen von Hand, bis eine Fundstelle ergänzt ist.
- Dokumente (PDF) liefern Textstellen für die Leistungen, aber keine Tarifvorschläge.
- Maßgeblich sind immer die Bedingungen des Anbieters, nicht die Produktseite.

## Übernahme ohne Bestätigung (Schritt 54, E43)

Die Regel `tarifuebernahme-v1` übernimmt Vorschläge erst, wenn Personen mindestens 200 Vorschläge entschieden haben und höchstens 2 Prozent falsch waren. Als falsch zählen eine Ablehnung und ein berichtigter Name.

- Übernommen wird nur, wenn genau ein Anbieter der Website die Sparte meldet und die Seite den Tarif noch nennt. Ein vorhandener Tarif gleichen Namens wird zugeordnet.
- Jeder zwanzigste Vorschlag bleibt bei der Person. So bleibt die Quote gemessen. Steigt sie, hört die Regel auf.
- Übernahmen tragen den Erfasser `Tarifregel` und stehen auf der Seite unter „Automatisch erkannt“. Leistungen bleiben vorbelegt, bis eine Person sie bestätigt.
- Quellen brauchen weiterhin die Freigabe durch `legal`. Tageslauf `tariff-adoption`, anhaltbar unter **Automatische Abläufe**.
