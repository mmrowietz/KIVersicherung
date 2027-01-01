# Leitung und Schlüsselfunktionen

Schritt 74 im [Plan der Pflichtprozesse](../plaene/pflichtprozesse-plan.md#74-schlüsselfunktionen-und-beschlüsse), dort stehen die Abnahmekriterien. Rechtlicher Hintergrund: Gutachten B35 und N18. Regel `leitung-demo-v1`.

## Beschlüsse

Die Seite „Leitung und Beschlüsse“ (`/intern#/governance`) nimmt wesentliche Entscheidungen auf: Leitlinien, Ausgliederungen, Notfallpläne, Maßnahmen nach einer Revision und andere. Jede Person mit der Rolle `internal` legt vor, nur `management` stimmt ab.

| Stand | Bedeutung |
| --- | --- |
| Offen | Es fehlen Stimmen. |
| Beschlossen | Zwei verschiedene Personen haben zugestimmt (§ 23 VAG in der Auslegung der BaFin). |
| Abgelehnt | Eine Person hat mit Begründung abgelehnt. |

Wortlaut und Stimmen sind unveränderlich. Vor jeder Stimme vergleicht die App den Wortlaut mit seiner Prüfsumme. Ein Text mit der Markierung „[bitte ergänzen]“ lässt sich nicht vorlegen. Den Entwurf des Notfallplans schreibt der [IT-Betrieb](it-betrieb.md#notfallplan). Beschlüsse zu [Produkten](../vertrag/produktfreigabe.md) und [Datenschutz-Nachweisen](../recht/datenschutz-nachweise.md) legt nur deren eigener Ablauf vor. Beitragsanpassung, Quartalsbericht und automatische Abläufe behalten ihre eigenen Freigaben.

## Schlüsselfunktionen

| Funktion | Vorschrift | Konto | Anzeige |
| --- | --- | --- | --- |
| Risikocontrolling | §§ 24, 26 VAG | `internal` | BaFin, § 47 VAG |
| Compliance | §§ 24, 29 VAG | `internal` | BaFin, § 47 VAG |
| Versicherungsmathematik | §§ 24, 31 VAG | `internal` | BaFin, § 47 VAG |
| Interne Revision | §§ 24, 30 VAG | nur `audit` | BaFin, § 47 VAG |
| Datenschutz | Art. 37 bis 39 DSGVO, § 38 BDSG | `internal`, ohne `management`, `admin` und `technical` | Datenschutzaufsicht, Art. 37 Abs. 7 DSGVO |

- Besetzung und Abberufung sind Beschlüsse mit Beginn, Vertretung und Nachweis der Eignung. Über die eigene Besetzung stimmt niemand ab.
- Die App prüft die Rollen bei der Vorlage und bei jeder Zustimmung. Ändern sie sich danach, steht der Widerspruch auf der Seite und im [Arbeitskorb](arbeitskorb.md).
- Jeder Wechsel bleibt im Arbeitskorb, bis Tag und Zeichen der Anzeige eingetragen sind. Die App sendet nichts.
- Unbesetzte Funktionen zeigt nur die Seite. Ein Fall im Arbeitskorb bliebe sonst dauerhaft offen.

## Rolle `audit`

Die Revision liest interne Steuerung, Technischen Arbeitsplatz und Kontenverwaltung. Jede Änderung lehnt der Server mit 403 ab (`auth.may_enter`). Die Rolle steht allein und gilt wie andere [besondere Rechte](besondere-rechte.md) höchstens 365 Tage.

## Umsetzung

| Ort | Inhalt |
| --- | --- |
| `backend/modules/governance/` | Funktionen, Arten, unvereinbare Rollen und Ableitung der Zustände |
| `backend/database/governance_store.py` | Transaktionen |
| `governance_resolutions`, `governance_votes`, `governance_notices` (v058) | Unveränderliche Einträge |

Schnittstellen unter `/api/internal/governance`: `GET` Übersicht, `POST /resolutions`, `POST /resolutions/{id}/vote`, `POST /resolutions/{id}/notice`.

## Grenzen

- Die Vorlage eines [Großschadens](../schaden/personenschaeden-renten.md#großschäden) entsteht nur auf der Seite „Große Schäden“, abgestimmt wird hier.
- Ob jemand geeignet ist, beurteilt die Geschäftsleitung. Die App speichert nur den Nachweis.
- Ob eine Abberufung der Datenschutzbeauftragten zulässig ist (Art. 38 Abs. 3 DSGVO), prüft sie nicht.
- Die Bestellung der Geschäftsleitung selbst fehlt. Wer dazugehört, folgt aus der Rolle `management`.

**Übergangslösung:** Die Anzeige geschieht außerhalb der App. Zielsystem ist das Meldeportal der BaFin, Auslöser der echte Betrieb. Schnittstelle ist `governance_store.notify`, vorhandene Einträge bleiben gültig. Abnahme: Eine gesendete Anzeige erzeugt genau einen Eintrag, ein Fehler lässt den Fall offen.
