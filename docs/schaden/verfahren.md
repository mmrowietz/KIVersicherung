# Schlichtung, Aufsicht und Klagen des Kunden

Klagen Dritter gegen den Kunden folgen denselben Abläufen und gehören zum Schaden, siehe [Abwehr für Kunden](abwehr-fuer-kunden.md). Eigene Klagen und Mahnbescheide gehören zu einer Forderungssache, siehe [Eigene Klagen](eigene-klagen.md).

Schritt 25, erster Teil (Anforderung A14), Umfang nach E18. Baut auf [Einsprüche entscheiden](einspruch-entscheidung.md) auf. Die App führt die Akte zu einem Verfahren außerhalb des Hauses. Sie gibt keine Rechtsberatung und übermittelt nichts an Gerichte, Schlichtungsstellen oder Behörden.

## Abnahmekriterien

1. Zu einer Einspruchsakte lassen sich mehrere Verfahren führen, auch wenn der Einspruch schon beendet ist. Ein Rechtsmittel beendet die Instanz und eröffnet die nächste.
2. Ein laufendes Verfahren verhindert Löschung, Mahnung der bestrittenen Beträge und Kündigung deswegen. Der Schutz endet mit dem letzten Verfahren und dem Einspruch.
3. Eine Frist gilt erst, wenn eine zweite Person das Datum unabhängig eingegeben hat. Weicht es ab, wird sie nicht bestätigt.
4. Eine unbestätigte, nahe oder versäumte Frist ist in der Arbeitsliste und in der Akte sichtbar. Der Tageslauf erinnert mehrfach und speichert eine Versäumnis, die nicht mehr verschwindet.
5. Eine Frist gilt nur mit Nachweis als erledigt. Mit offenen Fristen endet kein Verfahren.
6. Ein [erfasstes Schreiben](../betrieb/post-mit-ki.md#schreiben) bleibt offen, bis jede mögliche Frist eingetragen oder verworfen ist. Mit offenen Schreiben endet kein Verfahren.
7. Ein Ergebnis wird erst nach Annahme, Bindung, vorläufiger Vollstreckbarkeit oder Rechtskraft umgesetzt. Umsetzung, Protokoll und Schreiben entstehen gemeinsam oder gar nicht.
8. Ergebnis, Wirksamkeit und Umsetzung trägt nur die zuständige Person mit der Rolle `legal` ein.
9. Kosten und eine pauschale Reserve stehen je Verfahren und getrennt von der Schadenreserve.
10. Kunden sehen Stelle, Stand und Ergebnis, aber weder Notizen noch Fristen, Kosten oder Reserve. Das gilt auch für die Auskunft.
11. Einträge sind unveränderlich, auch direkt in der Datenbank. Nur der Löschlauf ersetzt Texte.

## Ablauf

Interne Konten nehmen unter **Einsprüche** in der Akte ein Verfahren auf. Klagt jemand direkt, wird zuerst der Einspruch erfasst und dann das Verfahren. Der Stand des Verfahrens ist vom Stand des Einspruchs getrennt.

| Zustand | Bedeutung |
| --- | --- |
| `running` | Die Stelle prüft |
| `decided` | Ergebnis liegt vor, wirkt aber noch nicht. Es lässt sich durch ein neues ersetzen, das alte bleibt lesbar |
| `effective` | Ergebnis wirkt und ist umzusetzen |
| `provisional` | Ein vorläufig vollstreckbares Urteil ist umgesetzt, die Rechtskraft steht aus |
| `ended` | Abgeschlossen oder in der nächsten Instanz. Nur Kosten sind noch möglich |

| Verfahren | Wirksam durch | Endet ohne Umsetzung bei |
| --- | --- | --- |
| Schlichtung | Annahme oder Bindung | erfolglosem Antrag, Rücknahme, Ende ohne Entscheidung, nicht angenommenem Vorschlag |
| Aufsichtsbeschwerde | Beanstandung selbst | keiner Beanstandung, Rücknahme, Ende ohne Entscheidung |
| Klage, bis zu drei Instanzen | vorläufige Vollstreckbarkeit, Rechtskraft, Annahme eines Vergleichs | rechtskräftiger Abweisung, Rücknahme, Ende ohne Entscheidung |

**Umsetzung:** Es gelten dieselben Abhilfen wie bei einem [Einspruch](einspruch-entscheidung.md), etwa eine neue Schadenentscheidung oder die Rücknahme einer Kündigung. Ohne Abhilfe geht es, wenn keine ausführbar ist, bei einer Beschwerde, nach einer Beanstandung der Aufsicht oder nach der ausdrücklichen Wahl, dass keine passt, etwa wenn ein Urteil nur Zinsen zuspricht. Die Erläuterung nennt dann, was geschehen ist. Eine Zahlung braucht weiter eine zweite Person. Der Kunde erhält zu jeder Umsetzung und zu jedem Ende ein Schreiben, außer beim Wechsel in die nächste Instanz.

**Widerspruch zwischen Instanzen:** Ist eine Instanz schon umgesetzt und entscheidet die nächste anders, zeigt die Akte einen Hinweis. Den Ausgleich klärt ein Mensch.

## Regeln `proceeding-demo-v3`

| Regel | Demowert |
| --- | --- |
| Reserve je Schlichtung | 500 EUR |
| Reserve je Klage und Instanz | 3.000 EUR |
| Reserve je eigenem Mahnbescheid | 150 EUR |
| Reserve je Aufsichtsbeschwerde | keine |
| Erinnerung vor einer Frist | 14, 7, 3 und 1 Tag vorher und am Tag selbst, je einmal |
| Hinweis in Arbeitsliste und Akte | unbestätigt, versäumt oder höchstens 7 Tage |

- Die Reserve sinkt um erfasste Kosten, nie unter null, und entfällt mit dem Ende. Erstattungen zählen gegen die Kosten. Gebucht oder gezahlt wird nichts.
- Zuständig wird die Person mit der Rolle `legal` und den wenigsten laufenden Verfahren. Fehlt eine, bleibt das Verfahren ohne Zuständigkeit sichtbar, bis der Tageslauf eine findet.
- Aufnahme, Einträge, Kosten und Fristen sind allen internen Konten möglich.
- Eine versäumte Frist lässt sich nicht aufheben, nur mit Nachweis erledigen. Sie bleibt als versäumt erkennbar.

## Schnittstellen

Alle Routen liegen unter `/api/internal/`, verlangen die Rolle `internal` und liefern die ganze Akte.

| Route | Inhalt |
| --- | --- |
| `POST disputes/{id}/proceedings` | `kind`, `body`, `subject`, `received_on`, optional `reference` |
| `POST proceedings/{id}/notes` | `topic`, `content`, `occurred_on` |
| `POST proceedings/{id}/assignment` | `assignee` |
| `POST proceedings/{id}/result` | `outcome`, `content`, `decided_on` |
| `POST proceedings/{id}/effect` | `basis`, `content`, `occurred_on` |
| `POST proceedings/{id}/implementation` | `content`, optional `remedy`, mit `{"kind": "none"}` ausdrücklich ohne Abhilfe |
| `POST proceedings/{id}/appeal` | `party`, `body`, `subject`, `received_on`, optional `reference` |
| `POST proceedings/{id}/costs` | `kind`, `amount`, `incurred_on`, `description` |
| `POST proceedings/{id}/deadlines` | `label`, `due_on`, `source` |
| `POST proceeding-deadlines/{id}/confirmation` | `due_on`, von einer zweiten Person |
| `POST proceeding-deadlines/{id}/completion` | `content`, `completed_on` |
| `POST proceeding-deadlines/{id}/cancellation` | `content` |

Routen zu Schreiben stehen unter [Post mit KI vorbereiten](../betrieb/post-mit-ki.md#schnittstellen).

Das Portal zeigt Verfahren in der vorhandenen Einspruchsansicht, eine eigene Route gibt es dort nicht.

## Daten und Module

| Tabelle | Inhalt |
| --- | --- |
| `proceedings` | Nummer, Akte, Art, Instanz, Vorinstanz, Stelle, Aktenzeichen, Gegenstand, Eingang |
| `proceeding_entries` | Einträge, Zuständigkeit, Ergebnis, Wirksamkeit, Umsetzung, Rechtsmittel |
| `proceeding_deadlines`, `proceeding_deadline_entries` | Frist mit Quelle, Bestätigung, Erinnerung, Versäumnis, Erledigung, Aufhebung |
| `proceeding_costs`, `proceeding_reserves` | Kosten und Verlauf der Reserve |

Migration v038. Trigger verlangen die zuständige Person, die zweite Person, die Reihenfolge und erledigte Fristen vor dem Ende.

- `backend/modules/disputes/proceedings.py`: Regeln, Stand und Einträge
- `backend/database/proceeding_store.py`: Abläufe in je einer Transaktion
- `backend/modules/disputes/journal.py`: Schutz durch Einsprüche und Verfahren
- `webapp/internal-workspace/proceedings.mjs`: Bearbeitung in der Akte

Tests: `tests/test_verfahren.py`, Pfade in `tests/test_vorgangspfade_allgemein.py`, Anzeige in `tests/disputes.test.mjs`.

## Architekturentscheidungen

- Ein Verfahren ist ein eigener Gegenstand neben dem Einspruch und kein weiterer Zustand davon. So sind mehrere Verfahren möglich, und ein beendeter Einspruch bleibt beendet. Das weicht vom ersten [Plan](einsprueche-rechtsstreitigkeiten.md) ab.
- Der Schutz wird aus offenen Einsprüchen und laufenden Verfahren abgeleitet und nicht gespeichert.
- Erinnerungen stehen bis auf Weiteres nur in der App. **Zielsystem:** Benachrichtigung der zuständigen Person und ihrer Vertretung. **Auslöser:** erster echter Betrieb. **Schnittstelle:** `proceeding_store.supervise`, die Einträge `reminder` und `missed` sind die Quelle. **Datenmigration:** keine. **Abnahme:** jede Erinnerung geht genau einmal zu, ein Fehler beim Versand bleibt sichtbar und wird wiederholt.

## Grenzen

- Die Reserven sind Demowerte ohne statistische Grundlage. Fristarten, Texte und die Folgen jeder Entscheidung brauchen juristische Prüfung.
- Ob eine Schlichtung bindet, entscheidet die zuständige Person anhand der Verfahrensordnung. Die App prüft das nicht.
- Vertretungen mit Vollmacht fehlen. Schreiben gehen an den Kunden, auch wenn ein Anwalt ihn vertritt. Vor einem echten Betrieb ist das zu ändern.
- Zinsen und Verfahrenskosten zahlt die App nicht aus. Die Person führt solche Folgen selbst aus und nennt sie in der Erläuterung.
- Notizen, Fristen, Kosten und Reserve fehlen in der Datenauskunft. Ob das zulässig ist, ist rechtlich zu prüfen.
