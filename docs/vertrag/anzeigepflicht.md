# Falsche Angaben, Gefahrerhöhung und Wegfall des Risikos

Schritt 79 im [Plan der Pflichtprozesse](../plaene/pflichtprozesse-plan.md#79-falsche-angaben-und-gefahrerhöhung). Rechtlicher Hintergrund: Gutachten B40 und B41. Regeln `anzeigepflicht-demo-v1` und `risikowegfall-demo-v1`. Alle Gutachten sind von einer KI geschrieben und nicht juristisch geprüft.

Mitarbeitende arbeiten auf der Seite „Falsche Angaben“ (`/intern#/disclosure-cases`). Kunden finden Anhörung, Kündigungsrecht und Meldung unter „Meine Policen“.

## Abnahmekriterien

1. Der Tag der Kenntnis ist gespeichert. Die Seite zeigt den letzten Tag für eine Erklärung.
2. Niemand entscheidet, bevor der Kunde geantwortet hat oder die Zeit dafür vorbei ist.
3. Eine Regel nennt die zulässigen Folgen und schreibt den Brief. Das Verschulden bewertet eine Person.
4. Nach dem letzten Tag wirkt keine Erklärung mehr. Der Fall endet ohne Folge.
5. Der Kunde meldet den Wegfall des Risikos im Portal. Eine Regel entscheidet sofort.
6. Fall, Antworten, Bewertung, Brief und Ergebnis sind unveränderlich gespeichert.

## Wo eine Person nötig ist

| Aufgabe | Wer | Vorschrift |
| --- | --- | --- |
| Umstand, Quelle und Tag der Kenntnis festhalten | Rolle `internal` | §§ 19, 21 VVG |
| Verschulden bewerten, Folge wählen, begründen | Rolle `internal` | §§ 19, 22, 24 VVG; Art. 22 DSGVO |
| Erklärung nach § 19 VVG eigenhändig unterschreiben und absenden | Wer den Versicherer vertreten darf | § 21 Abs. 1 VVG; § 126 BGB |
| Beitrag und Annahme prüfen, Fristen, Anhörung, Brief, Verfall | Regel | keine verlangt eine Person |
| Kündigung nach einer Anpassung, Wegfall des Risikos, doppelte Versicherung | Regel, auf Erklärung des Kunden | keine verlangt eine Person |

## Ablauf eines Falls

1. **Anlegen:** Geprüft werden Geburtsdatum, Familienstand und Kinderzahl. Die App rechnet mit Tarif und Annahmeregeln von damals, was mit der richtigen Angabe gegolten hätte.
2. **Kein Recht:** Der Fall schließt sofort, der Kunde erhält keine Post. Das gilt, wenn der Umstand unerheblich oder schon bekannt war oder der gesonderte Hinweis vor dem Antrag fehlt.
3. **Anhörung:** Der Kunde hat bis zu 14 Tage Zeit, mindestens 7. Reicht die Zeit dafür nicht, gibt es keine Folge.
4. **Entscheidung:** Eine Person bewertet das Verschulden und wählt unter den zulässigen Folgen.
5. **Unterschrift:** Folgen nach § 19 VVG wirken erst, wenn eine Person bestätigt, dass der gezeigte Brief unterschrieben und abgesandt ist.

## Zulässige Folgen

„Keine Folgen“ geht immer. Darüber hinaus bietet die Seite nur an, was zur Bewertung passt.

**Falsche Angabe im Antrag**

| Verschulden | Mit richtiger Angabe versicherbar | Nicht versicherbar |
| --- | --- | --- |
| Keines | Anpassung ab dem laufenden Versicherungsjahr | Kündigung mit einem Monat Frist |
| Einfache Fahrlässigkeit | Anpassung ab Beginn | Kündigung mit einem Monat Frist |
| Grobe Fahrlässigkeit | Anpassung ab Beginn | Rücktritt |
| Vorsatz | Rücktritt | Rücktritt |
| Arglistige Täuschung | Rücktritt oder Anfechtung | Rücktritt oder Anfechtung |

Ohne gesonderten Hinweis bleibt nur die Anfechtung wegen Arglist.

**Gefahrerhöhung** (Familienstand oder Kinderzahl)

| Ursache und Verschulden | Folgen |
| --- | --- |
| Vom Kunden vorgenommen, ohne Verschulden | keine |
| Vom Kunden vorgenommen, einfache Fahrlässigkeit | Anpassung ab der Erhöhung oder Kündigung mit einem Monat Frist |
| Vom Kunden vorgenommen, grobe Fahrlässigkeit oder Vorsatz | Anpassung ab der Erhöhung oder Kündigung ohne Frist |
| Ohne seinen Willen eingetreten | Anpassung ab der Erhöhung oder Kündigung mit einem Monat Frist |

Die Anpassung entfällt, wenn das Risiko mit der richtigen Angabe nicht versicherbar ist.

## Fristen

| Frist | Dauer | Grundlage |
| --- | --- | --- |
| Erklärung des Versicherers | 1 Monat ab Kenntnis, Zugang zählt | §§ 21, 24 VVG |
| Anfechtung | 1 Jahr ab Entdeckung | § 124 BGB |
| Äußerste Grenze | 5 Jahre ab Vertragsschluss, bei Vorsatz 10 | § 21 Abs. 3 VVG; § 124 BGB |
| Postweg | 4 Tage | eigene Annahme |
| Zeit für die Entscheidung nach der Anhörung | 3 Tage | eigene Festlegung |
| Kündigung des Kunden nach einer Erhöhung um mehr als 10 % | 1 Monat ab Zugang der Mitteilung | § 19 Abs. 6, § 25 Abs. 2 VVG |

Der Lauf `disclosure-deadlines` schließt abgelaufene Fälle jeden Tag.

## Meldungen des Kunden

- **Wegfall des Risikos:** Zieht der Kunde dauerhaft ins Ausland, endet der Vertrag mit Ablauf des Tages, an dem die Meldung eingeht, oder am genannten späteren Tag. Andere Gründe führen zur [üblichen Kündigung](../kunden/kundenkuendigung.md).
- **Doppelte Versicherung:** Die Aufhebung setzt voraus, dass der andere Vertrag spätestens am Tag unseres Abschlusses begann und der Kunde nichts davon wusste.

Auch abgelehnte Meldungen sind mit Grund gespeichert. Der Beitragsausgleich folgt automatisch.

## Auswirkungen auf andere Abläufe

- **Unterlagen vor dem Antrag:** Die [Regeln v2](vorvertragliche-unterlagen.md) enthalten den gesonderten Hinweis nach § 19 Abs. 5 VVG. Verträge mit älteren Unterlagen haben ihn nicht.
- **Geburtsdatum:** Gab es einen Fall dazu, rechnet eine Berichtigung diesen Vertrag nicht rückwirkend neu. Sonst ließe sich die Anhörung umgehen.
- **Schäden:** Die Schadenprüfung weist auf offene Fälle, Rücktritt, Anfechtung und Gefahrerhöhung hin. Über die Leistung entscheidet eine Person. Eine Kündigung wegen falscher Angaben lässt den Schutz bis zum Ende bestehen.
- **Kündigung zurücknehmen:** Der Kunde kann eine Erklärung des Versicherers nicht selbst zurücknehmen. Er kann [Einspruch](../schaden/einsprueche.md) einlegen.

## Für Entwickler

- `backend/modules/disclosure/`: `rules.py` (Fristen, Folgen), `risk_end.py` (Meldungen), `letters.py`, `journal.py` (Stand der Fälle). Zugriff über `backend/database/disclosure_store.py`.
- Migration `v063_disclosure.py`. Alle Einträge sind unveränderlich, der Stand folgt aus ihnen.
- Tests: `tests/test_anzeigepflicht.py`, `tests/disclosure.test.mjs`.

| Methode und Pfad | Zweck |
| --- | --- |
| `GET /api/customer/policies/{id}/disclosure` | Offene Fälle und Rechte zum eigenen Vertrag |
| `POST /api/customer/disclosure-cases/{id}/answers` | Stellung nehmen |
| `POST …/policies/{id}/disclosure-termination` | Nach einer Anpassung kündigen, auch intern |
| `POST …/policies/{id}/risk-end` | Wegfall oder doppelte Versicherung melden, auch intern |
| `GET`, `POST /api/internal/disclosure-cases` | Fälle zeigen, Fall anlegen |
| `POST /api/internal/disclosure-cases/{id}/answers`, `…/decision`, `…/signature` | Antwort erfassen, entscheiden, Versand bestätigen |

## Grenzen

- Ob der Hinweis in den Unterlagen rechtlich als gesonderte Mitteilung genügt, ist nicht geprüft.
- Die Unterschrift ist nur bestätigt. Die App prüft keine Vollmacht.
- Fälle zu beendeten Verträgen fehlen, ebenso Rechte für Schäden vor Ablauf der Ausschlussfrist (§ 21 Abs. 3 VVG).
- Erkennt der Kunde eine selbst vorgenommene Gefahrerhöhung erst später (§ 23 Abs. 2 VVG), kennt die App dafür keinen eigenen Fall.
- Stellt der Kunde den früheren Zustand wieder her, wählen Mitarbeitende „Keine Folgen“. Die App prüft das nicht.
- Dass ein Umzug ins Ausland das Risiko entfallen lässt, ist eine eigene Festlegung.
- Bei doppelter Versicherung zählt der Beginn des anderen Vertrags, nicht der Tag seines Abschlusses. Eine Herabsetzung der Summe statt der Aufhebung fehlt.
- Die Anfechtung beendet den Vertrag erst mit Zugang, obwohl sie ihn rechtlich von Anfang an beseitigt. Der Beitrag steht dem Versicherer bis dahin zu (§ 39 VVG).
