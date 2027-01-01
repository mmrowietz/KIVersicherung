# Unterlagen und Zustimmungen vor dem Antrag

Schritt 21, zweiter Teil (Rest von A1, E19). Kunden erhalten Bedingungen und Pflichtinformationen, bevor sie den Antrag stellen (§ 7 VVG), und stimmen einem Beginn vor dem Ende der Widerrufsfrist ausdrücklich zu (§ 9 Abs. 2 VVG).

## Abnahmekriterien

1. Ohne angezeigte Unterlagen und bestätigten Erhalt entsteht über den öffentlichen Auftritt kein Antrag. Das gilt auch für Angebote.
2. Unterlagen passen genau zu Tarif, Beginn, Laufzeit, Zahlweise und Beitrag. Sonst sind sie neu anzuzeigen. Jede Fassung gehört zu höchstens einem Antrag.
3. Liegt der Beginn voraussichtlich vor dem Fristende, ist eine gesonderte Zustimmung nötig. Kein Häkchen ist vorbelegt.
4. Wortlaut, Prüfsumme, Regelversion, Zustimmung und Zeitpunkt sind unveränderlich gespeichert.
5. Eine Zustimmung ohne vorherigen Hinweis auf die Folge zählt nicht.
6. Der Versicherungsschein wiederholt Bedingungen, Informationen und Belehrung in derselben Fassung der Regeln.

## Regeln `pre-contract-demo-v2`

Seit Version 2 steht am Anfang ein gesonderter Hinweis auf die Folgen falscher Angaben (§ 19 Abs. 5 VVG). Ohne ihn hat der Versicherer keine Rechte nach § 19 VVG, siehe [Falsche Angaben](anzeigepflicht.md).

Für Tarife mit gegliederten Leistungen enthalten die Bedingungen je Leistung Versprechen, Ausschlüsse, Grenze und Selbstbeteiligung, siehe [Leistungen und Bedingungen](leistungen-bedingungen.md).

| Lage | Folge |
| --- | --- |
| Beginn nach dem voraussichtlichen Fristende | Nur der Erhalt ist zu bestätigen |
| Beginn bis zum voraussichtlichen Fristende | Zusätzlich Zustimmung zum frühen Beginn, sonst späteren Beginn wählen |
| Interner Antrag | Zustimmungen möglich, aber nicht verlangt. Fehlen sie, gilt beim Widerruf die für Kunden günstige Folge |

Das voraussichtliche Fristende nimmt Abschluss heute, Versand morgen und Zugang nach vier Tagen an. Maßgeblich bleibt beim Widerruf der tatsächliche Zugang.

**Folge der Zustimmung:** Widerruft der Kunde nach dem Beginn, bestand der Schutz bis zum Ende des Eingangstags, und der Versicherer behält den Beitrag dafür. Ohne Zustimmung erhält der Kunde alles zurück, siehe [Widerruf](../zahlung/widerruf-fristen.md#folgen-für-schutz-und-beitrag).

## API

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| POST | `/api/public/applications/information` | `product`, `version`, `inputs`, `effective_at`, optional `effective_until`, `payment_frequency` |
| POST | `/api/public/offers/{id}/information` | leeres Objekt `{}` |

Die Antwort enthält `reference`, `content`, `early_start` und `withdrawal_until`. Der Antrag trägt danach `consents` mit `information` (Referenz), `received` und `early_start`.

## Umsetzung

- `backend/modules/documents/pre_contract.py` erzeugt die Texte aus der Produktversion, `backend/database/information_store.py` speichert und prüft. Oberfläche: `webapp/shared/application-documents.mjs`.
- Migration v032 legt `application_information` und `application_consents` an.
- Die Unterlagen enthalten keine Angaben zur Person. Entsteht kein Antrag, entfernt sie der [Löschlauf](../recht/auskunft-loeschung.md) nach 90 Tagen.

## Grenzen

- Texte und Fristlogik sind Demoannahmen in der Lesart von Claude und **nicht juristisch geprüft**. Versicherer, Aufsicht und Schlichtungsstelle sind erfunden oder offen.
- Beratung und Bedarf (§ 6 VVG) werden nicht dokumentiert.
- Der Kunde speichert die Unterlagen selbst als Datei. Eine Zusendung per E-Mail setzt eine bestätigte Adresse voraus und fehlt noch.
