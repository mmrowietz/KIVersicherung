# Marktkatalog und Leistungsvergleich

Stand 26. Dezember 2026. **Umgesetzt** als Schritt 31. Marktpreise, Tarifnachbau und Preis je Leistung folgen in Schritt 34, siehe [Entwurf](produktkatalog-markt.md).

## Akzeptanzkriterien

1. Jede Angabe zu einem Marktprodukt nennt Quelle, Adresse, Fundstelle und Lesetag. Die Datenbank verlangt sie.
2. „Nicht bekannt“ und „nicht versichert“ sind verschiedene Angaben. Fehlt eine Angabe, zeigt der Vergleich „nicht bekannt“.
3. Ohne freigegebene Quelle startet kein Abruf. Untersagt eine Quelle den Abruf, lässt sie sich nicht freigeben. Beides prüft auch die Datenbank.
4. Tagesgrenze und Mindestabstand gelten vor jedem Abruf. Nach einer Abweisung ist die Quelle bis zu einer neuen Prüfung gesperrt.
5. Frühere Angaben, Prüfungen und Abrufe bleiben unverändert erhalten.
6. Marktdaten liegen getrennt von Kunden, Verträgen und Schäden.

## Regeln

| Thema | Regel |
| --- | --- |
| Erste Auswahl (E24, nach Vorschlag umgesetzt) | Privathaftpflicht in Deutschland, wenige Anbieter, keine Tarifrechner |
| Vergleichsthemen | `marktthemen-v1`: elf feste Fälle aus dem Merkmalskatalog von [Schritt 29](leistungen-bedingungen.md) |
| Eigener Tarif | Antwortet auf jeden Fall mit seiner Deckungsregel `schadenzuordnung-v1`. Gezeigt werden Tarife mit Merkmalen, derzeit `demo-4`. |
| Marktprodukt | Antwortet mit der neuesten erfassten Angabe. Bei widersprüchlichem oder unklarem Text der Quelle: „nicht bekannt“ |
| Freigabe einer Quelle | Nur Rolle `legal`, nach Lesen von `robots.txt` und Nutzungsbedingungen, mit höchstens 50 Abrufen je Tag und mindestens 10 Sekunden Abstand |
| `robots.txt` | Der Befund wird festgehalten und fließt in die Entscheidung ein, er entscheidet nicht allein |
| Bot-Schutz | Wird nicht umgangen. Status 401, 403, 407, 429, 451 und 503 sowie erkannte Schutzseiten gelten als Abweisung. |
| Inhalte | Nur Fakten und Anmerkungen in eigenen Worten. Der Originalinhalt eines Abrufs liegt nur intern in der Datenbank. |

## Mitgelieferte Angaben

`backend/modules/market/captures/phv-de-2026-12-26.json` enthält fünf Tarife, am 26. Dezember 2026 von Hand auf öffentlichen Produktseiten gelesen: HUK-COBURG Basis, Classic und Classic PLUS, ADAC Basis und Exklusiv. Bei Zurich antwortete ein Bot-Schutz, daher ist die Quelle abgelehnt und nichts erfasst.

- Gelesen wurden Produktseiten, noch nicht die Bedingungen und Produktinformationsblätter. Maßgeblich sind immer die Bedingungen.
- Die Angaben kommen erst mit **Mitgelieferte Angaben übernehmen** in die Datenbank. Ein zweiter Lauf ändert nichts, eigene spätere Einträge gelten weiter.
- Keine dieser Quellen ist für Abrufe freigegeben. Die Einträge sind eine Bestandsaufnahme und keine Rechtsprüfung.

Die Erfassung hat die Merkmale geprüft: Alle elf Fälle ließen sich ausdrücken. Drei Angaben passen nur in die Anmerkung: Grenze je Person, Jahreshöchstleistung und zeitliche Grenze im Ausland. Vor Schritt 34 ist zu entscheiden, ob sie eigene Felder werden.

## Bedienung

Die Seite steht unter `/intern#/market`. Sie zeigt den Vergleich, die Formulare zum Erfassen und das Quellenregister, geordnet nach offenen, freigegebenen und übrigen Quellen. Versicherer, Tarife aller Sparten und Abrufe je Seite stehen unter [Marktprodukte](marktprodukte.md). Einen einzelnen Abruf startet auch die Kommandozeile:

```bash
python3 -m backend.jobs.market_fetch NUMMER
```

`NUMMER` steht im Quellenregister. Optional folgt eine Adresse beim selben Anbieter. Ein Abruf speichert den Originalinhalt mit Prüfsumme und Zeitpunkt. Feste Regeln schlagen Tarife, Leistungen und Textstellen vor, eine Person entscheidet, siehe [Tarife automatisch vorschlagen](tarifvorschlaege.md).

## Aufbau

| Ort | Inhalt |
| --- | --- |
| `backend/modules/market/topics.py` | Vergleichsthemen und Antworten eigener Tarife |
| `backend/modules/market/models.py` | Prüfung der Eingaben und Bedingungen einer Freigabe |
| `backend/modules/market/repository.py` | Zeilen in `market.db`, neuester Eintrag gilt |
| `backend/modules/market/comparison.py` | Eigene Tarife und Auswahlwerte für die Seite |
| `backend/database/market_store.py` | Schema und Transaktionen |
| `backend/database/own_files.py` | Schemapflege eigener SQLite-Dateien, auch für spätere Datenbanken |
| `backend/jobs/market_fetch.py` | Einzelner Abruf |
| `webapp/internal-workspace/market.mjs` | Seite |

| Methode | Pfad unter `/api/internal` | Wirkung |
| --- | --- | --- |
| GET | `/market` | Themen, eigene Tarife, Marktprodukte, Quellen |
| POST | `/market/captures` | Mitgelieferte Angaben übernehmen, leeres Objekt als Eingabe |
| POST | `/market/sources` | Quelle eintragen |
| POST | `/market/sources/{id}/reviews` | Quelle prüfen, nur Rolle `legal` |
| POST | `/market/products` | Tarif eintragen |
| GET | `/market/products/{id}` | Alle Angaben zu einem Tarif, neueste zuerst |
| POST | `/market/products/{id}/values` | Angabe erfassen |

## Übergangslösung

| Punkt | Festlegung |
| --- | --- |
| Heute | SQLite-Datei `market.db`, Originalinhalte in der Datei, Abrufe über Webapp, Server und Kommandozeile |
| Ziel | Eigenes Schema in PostgreSQL, Originalinhalte in einem Objektspeicher mit Prüfsumme, Abrufe über den gemeinsamen Auftragsdienst |
| Auslöser | Regelmäßige Abrufe mehrerer Quellen oder mehr als 1 GB Originalinhalte |
| Schnittstelle | `market_store`, Fachregeln in `modules/market` kennen die Datenbank nicht |
| Migration | Tabellen mit Kennungen übernehmen, Prüfsummen der Inhalte vergleichen |
| Abnahme | `tests/test_marktkatalog.py` gegen das Zielsystem, gleiche Zahl an Zeilen und Prüfsummen |

## Offen

- Rechtsprüfung je Quelle: Schutz von Datenbanken, Vorbehalt gegen Text und Data Mining, Nutzungsbedingungen. Die Fragen stehen im [Entwurf](produktkatalog-markt.md#rechtliche-fragen-zu-prüfen).
- Der Vergleich ist nur intern. Eine Veröffentlichung wäre vergleichende Werbung und braucht eine eigene Prüfung.
