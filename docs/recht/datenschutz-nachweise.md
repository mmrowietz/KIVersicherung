# Datenschutz-Nachweise

Schritt 77 im [Plan der Pflichtprozesse](../plaene/pflichtprozesse-plan.md#77-datenschutz-nachweise), dort stehen die Abnahmekriterien. Rechtlicher Hintergrund: Gutachten B38, N21. Regel `datenschutz-demo-v1`. Alle Gutachten sind von einer KI geschrieben und nicht juristisch geprüft.

Die Seite „Datenschutz-Nachweise“ (`/intern#/data-protection`) zeigt Verzeichnis, Löschplan, Folgenabschätzung und gespeicherte Fassungen.

## Wo eine Person nötig ist

| Aufgabe | Wer | Vorschrift |
| --- | --- | --- |
| Verzeichnis und Löschplan bilden | Regel | keine verlangt eine Person |
| Lücken der Folgenabschätzung füllen | Rolle `internal` | Art. 35 DSGVO |
| Rat geben | Bestellte Person für den Datenschutz ([Schlüsselfunktion](../betrieb/schluesselfunktionen.md)) | Art. 35 Abs. 2 DSGVO |
| Fassung bestätigen | Zwei Personen der Geschäftsleitung | Art. 24, 30, 35 DSGVO, eigene Festlegung |

## Ablauf

1. Das Verzeichnis entsteht aus den Bereichen des Datenbestands, dem Personenbezugskatalog und dem Vorgangskatalog. Zweck, Grundlage, Empfänger und Löschfrist stehen je Bereich in `backend/modules/data_protection/activities.py`.
2. Die Folgenabschätzung ist eine Fassung für alle Abläufe, die ohne Person entscheiden (Art. 35 Abs. 1 DSGVO erlaubt das für ähnliche Vorgänge). Die App schreibt den Entwurf mit Lücken.
3. Fassung speichern, Rat einholen, der Geschäftsleitung vorlegen, unter „Leitung und Beschlüsse“ zustimmen. Fassungen und Rat sind unveränderlich.
4. Ändern sich Verarbeitungen nach der Bestätigung, steht das im [Arbeitskorb](../betrieb/arbeitskorb.md).

## Neue Bestände

Legt der Server oder der Tageslauf einen Bestand neu an, setzt er einen Merker. Entscheidende Abläufe stehen dann auf „Folgenabschätzung fehlt“, bis eine bestätigte Fassung sie nennt. Derselbe Merker verlangt vor dem ersten Verkauf eine [Produktfreigabe](../vertrag/produktfreigabe.md). Vorhandene Bestände laufen weiter. Ein später hinzugefügter entscheidender Ablauf wartet dort ebenfalls auf eine neue Fassung.

## Neue Verarbeitungen

Ein neuer Bereich oder eine neue Ereigniskategorie ohne Tätigkeit lässt `tests/test_datenschutz_nachweise.py` fehlschlagen.

## Grenzen

- Verarbeitungen außerhalb der App, etwa Buchhaltung, fehlen.
- Anschrift des Verantwortlichen fehlt.
- Nicht jede Frist setzt ein Löschlauf um. Der Löschplan kennzeichnet das.
- Schnittstellen: `GET /api/internal/data-protection`, `POST …/documents`, `…/documents/{id}/advice`, `…/documents/{id}/submit`.
