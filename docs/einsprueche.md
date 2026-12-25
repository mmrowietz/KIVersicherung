# Einsprüche aufnehmen

Schritt 22 (Anforderungen A11 und A12), Regeln nach E17. Kunden wehren sich gegen eine Entscheidung oder beschweren sich. Der Fall wird bestätigt, einer unbeteiligten Person zugeordnet und nach Frist überwacht. Bewertung und Entscheidung folgen mit Schritt 23, siehe [Plan](einsprueche-rechtsstreitigkeiten.md).

**Grenze bis Schritt 23:** Ein Fall endet nur durch Rücknahme. Antworten gehen über das [Postfach](postfach.md) oder per Brief hinaus und beenden ihn nicht. Bis dahin bleiben alle Sperren bestehen.

## Abnahmekriterien

1. Zu jeder eigenen belastenden Entscheidung ist ein Einspruch möglich, im Portal oder über Mitarbeitende. Fremde und unbekannte Entscheidungen und Fälle sind nicht unterscheidbar.
2. Späte und formlose Einsprüche werden angenommen, auch bei eingeschränkter Verarbeitung und nach einer Todesfallmeldung.
3. Akte, zuständige Person und Eingangsbestätigung entstehen gemeinsam oder gar nicht. Zu einer Entscheidung ist höchstens ein Fall offen, auch bei gleichzeitigem Absenden.
4. Wer entschieden oder freigegeben hat, ist nie zuständig. Einsprüche gegen Kündigungen des Versicherers brauchen die Rolle `legal`.
5. Ein offener Einspruch verhindert Mahnung, Kündigung wegen der bestrittenen Beträge und Löschung. Mit seinem Ende enden diese Sperren.
6. Überfällige Fälle und nahe Vertragsenden stehen oben in der Arbeitsliste.
7. Kein belastendes Schreiben geht ohne Hinweis auf Einspruch, Schlichtung, Aufsicht und Gericht hinaus.

## Regeln `dispute-demo-v1`

| Regel | Wert |
| --- | --- |
| Eingangsbestätigung | Sofort als Dokument, nach einer Todesfallmeldung an die Kontaktperson |
| Antwortfrist | 14 Kalendertage ab Eingang |
| Eilig | Der betroffene Vertrag endet in höchstens 30 Tagen |
| Zuständige Person | Unbeteiligt, aktives internes Konto, die wenigsten offenen Fälle, bei Gleichstand alphabetisch |
| Frist abgelaufen | Einmal je Fall: Meldung speichern und an eine andere Person geben, falls es eine gibt |
| Einträge je Kunde und Tag im Portal | 20 |

Gibt es keine geeignete Person, bleibt der Fall sichtbar ohne Zuständigkeit. Der Tageslauf `disputes` weist ihn zu, sobald es eine gibt.

## Was angefochten werden kann

| `kind` | Entscheidung |
| --- | --- |
| `claim_decision` | Ablehnung, Teilleistung, Schließung oder Rückforderung zu einem Teilschaden, jeweils der letzte Stand |
| `claim_cover` | Nicht versicherter Teilschaden ohne spätere Entscheidung |
| `insurer_cancellation` | Wirksame Kündigung durch den Versicherer |
| `request_refusal` | Abgelehnte Kündigung oder abgelehnter Widerruf, je Art die letzte |
| `premium_adjustment` | Beitragsanpassung |
| `invoice`, `dunning_notice` | Rechnung, Gutschrift oder Mahnung |
| `application_refusal` | Abgelehnter Antrag, auch ohne Kundenkonto über Mitarbeitende |
| `complaint` | Beschwerde zu einem Vertrag ohne bestimmte Entscheidung |

Die Kennung lautet `<kind>:<id>`. So bleibt der damalige Stand Grundlage der Prüfung.

## Schutz während eines offenen Einspruchs

- **Rechnung oder Mahnung:** Bestrittene Rechnungen kommen in keine neue Mahnung. Ein laufendes Mahnverfahren mit einem bestrittenen Betrag ruht ganz.
- **Kündigung wegen Zahlungsverzugs:** Weder Vorschlag noch Freigabe sind möglich. Nach dem Ende des Einspruchs beginnt die Frist von zwei Wochen neu.
- **Kündigung des Versicherers:** Ein Einspruch hält sie nicht auf. Der Fall gilt bei nahem Vertragsende als eilig.
- **Beitragsanpassung:** Der Einspruch hält Mahnungen nicht an. Dafür ist die einzelne Rechnung anzufechten.
- **Löschung:** Vertrag, Abrechnung oder Antrag bleiben erhalten. Danach zählt der letzte Eintrag für die [Aufbewahrung](auskunft-loeschung.md).

Diese Sperren werden aus den offenen Fällen abgeleitet und nicht gespeichert. Sie können deshalb nicht vergessen werden.

## Hinweise in Schreiben

`backend/modules/documents/remedies.py` hält die Texte (`rechtsbehelf-demo-v1`). Sie stehen in Schreiben zu Ablehnung und Teilleistung, fehlender Deckung, Kündigung durch den Versicherer, abgelehntem Widerruf, Beitragsanpassung, Nachbelastung, Mahnung, Vertragsende und abgelehntem Antrag. Name und Anschrift der Schlichtungsstelle sind Platzhalter. Die Texte sind nicht juristisch geprüft.

## Bedienung und API

- **Kundenportal:** **Einsprüche** zum Einlegen, Ergänzen und Zurücknehmen. Belastende Schadenentscheidungen verweisen darauf.
- **Interne Steuerung:** **Einsprüche** mit Arbeitsliste, Akte, Zuweisung und Erfassung für Kunden. Bei der Erfassung sind Eingangsweg und Eingangstag nötig.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/customer/disputes` | Eigene Fälle und anfechtbare Entscheidungen |
| POST | `/api/customer/disputes` | `decision`, `content` |
| GET | `/api/internal/disputes` | `open` vollständig nach Dringlichkeit, `finished` begrenzt, `total` |
| POST | `/api/internal/disputes` | zusätzlich `customer_id` oder `application_id`, `channel`, `received_on` |
| GET | `/api/{customer,internal}/disputes/{id}` | Akte, intern mit Zuständigkeit und Fristmeldungen |
| POST | `/api/{customer,internal}/disputes/{id}/statements` | `content`, intern dazu `channel`, `received_on` |
| POST | `/api/{customer,internal}/disputes/{id}/withdrawal` | `{}`, intern `channel`, `received_on` |
| POST | `/api/internal/disputes/{id}/assignment` | `assignee` |
| GET | `/api/internal/{customers,applications}/{id}/disputable-decisions` | Entscheidungen ohne offenen Einspruch |

`channel` ist `letter`, `email`, `phone` oder `mailbox`.

## Daten und Module

| Tabelle | Inhalt |
| --- | --- |
| `disputes` | Nummer, Kunde oder Antrag, Bezug, Kennung der Entscheidung, Eingangstag, Regelversion |
| `dispute_entries` | Vorbringen, Rücknahme, Zuständigkeit und Fristmeldung in einem Verlauf |

Migration v035. Trigger verhindern Änderungen, einen zweiten offenen Fall je Entscheidung und Einträge nach einer Rücknahme. Nur der Löschlauf ersetzt Texte. Die Auskunft enthält Vorbringen und Stand, aber keine Namen von Beschäftigten.

- `backend/modules/disputes/journal.py`: Regeln, Zustand und Einträge, ohne Kenntnis von Schaden- und Vertragstabellen.
- `backend/database/dispute_decisions.py`: Anfechtbare Entscheidungen und Beteiligte.
- `backend/database/dispute_store.py`: Abläufe in je einer Transaktion.
- `backend/jobs/daily.py`: Lauf `disputes`.

## Offen

- Bewertung, Entscheidung, Abhilfe und Antwort (Schritt 23), Verfahren und gerichtliche Fristen (Schritt 25).
- Dateien gehen über das Postfach ein. Vertretungen mit Vollmacht werden noch nicht erfasst.
- Alle Fristen und Texte sind Demoannahmen. Ob die Neuberechnung der Zahlungsfrist nach einem Einspruch rechtlich nötig ist, ist zu prüfen.
