# Mitarbeiterbeteiligung und Automatisierung

Die Seite `/technik#/staff-tasks` zeigt, an welchen Abläufen Mitarbeitende noch mitwirken, was sich mit festen Regeln automatisieren lässt und welche Rechtsfragen dabei offen sind. Stand der Einschätzungen ist der 29. Dezember 2026.

**Die Rechtseinschätzungen sind vorläufig und nicht juristisch geprüft.** Sie stützen sich auf die Texte in der [Rechtsdatenbank](../recht/rechtsdatenbank.md). Verbindlich wird eine Einschätzung erst mit einem Befund, den die Rolle `legal` freigibt. Die Übersicht schaltet keine Automatisierung frei.

**Vorgabe vom 27. Dezember 2026:** Alles läuft ohne Menschen, soweit das Gesetz es erlaubt. Die Kurzeinschätzungen hier sollen durch [Gutachten](../recht/automatisierungsgutachten.md) ersetzt werden. Alle 60 sind geschrieben, jedes gilt erst nach der Freigabe durch die Rolle `legal`. Welche Automatisierungen sich danach anbieten, zeigt die [Rangliste](../recht/automatisierungsgutachten.md#rangliste-der-möglichen-automatisierungen). Der freigegebene [Umbauplan](../plaene/automatisierungsumbau.md) legt die Schritte dafür fest.

## Abnahme

1. Jeder Vorgang, den Mitarbeitende auslösen können, gehört zu genau einer Aufgabe. Ausgenommen sind nur Vorgänge, die trotz interner Eingabe eine Regel auslöst. Sie stehen mit Grund in `BY_RULE`.
2. Jede Aufgabe nennt den heutigen Ablauf, den Vorschlag, den Rest für Menschen, Voraussetzungen und eine Rechtseinschätzung mit Vorschriften.
3. Vorschriften führen zum gespeicherten Wortlaut, Vorgänge in den [Vorgangskatalog](../betrieb/vorgangskatalog.md).
4. Für jede vorgeschlagene Automatisierung lässt sich ein Prüfauftrag anlegen, alle fehlenden gemeinsam oder keiner. Ändert sich der Vorschlag, ist der Befund neu zu prüfen.
5. Eine Aufgabe mit offener Rechtsfrage wird nicht als nächster Schritt empfohlen.

## Ergebnis

61 Aufgaben, davon 37 nur mit Mitarbeitenden möglich (Stand Schritt 81). 99 von 342 umgesetzten Vorgängen laufen ohne sie, 70 weitere lösen Mitarbeitende nur ersatzweise oder ausnahmsweise aus.

| Einstufung | Aufgaben |
| --- | --- |
| Automatisierbar | Vertrag auf eine andere Person übertragen |
| Teilweise automatisierbar | 30 Aufgaben, darunter [Rückgriff bei Dritten](../schaden/rueckgriff.md), [Personenschäden, Renten und Gutachten](../schaden/personenschaeden-renten.md), [Kontoauszüge, Guthaben und Rückzahlungen](../zahlung/zahlungsverkehr.md), [Begründungskatalog](../schaden/fallaufbereitung-begruendungen.md), [Verfahren](../schaden/verfahren.md), [Klagen gegen Kunden](../schaden/abwehr-fuer-kunden.md), [eigene Klagen](../schaden/eigene-klagen.md), Schadenentscheidung, Abschläge, Schadenzahlung, Todesfall und Kündigung wegen Zahlungsverzugs |
| Bleibt beim Menschen | [Sanktionstreffer und Abweichungen der Bank](../zahlung/zahlungsverkehr.md) klären, Ausnahmen bei Geburtsdatum, Dubletten, Auskunft und Löschung (Normalfall [im Portal](kundenportal-daten.md)), unklare Identität klären, [Einsprüche](../schaden/einsprueche.md) bearbeiten, Beiträge im Bestand anpassen, ordentliche Kündigung und Kündigung nach einem Schaden, Rollen vergeben, [Experimente](../betrieb/experimente.md) freigeben, [Produktentwicklung](../vertrag/produktentwicklung.md), [Zugang zu KI-Modellen](../ki/modellzugang.md#schalter), Berichte an die Aufsicht |
| Läuft schon ohne | Antrag, Kundendaten, Vertragsänderungen, Kündigung, Schadenmeldung und Eingang von Einsprüchen |

**Als Nächstes sinnvoll:** die [Regel für kleine Schäden](../schaden/kleine-schaeden.md) aus Schritt 52 in Stufe 1 beobachten, prüfen lassen und freigeben. Zahlungen und Guthaben bucht seit Schritt 51 eine [Regel](../zahlung/zahlungsverkehr.md). Folgearbeiten wie den Zahlungsvorschlag erledigen seit Schritt 50 [Regeln](../betrieb/folgearbeiten.md).

**Offene Rechtsfragen:** Kündigung wegen Zahlungsverzugs ohne menschliche Entscheidung (Art. 22 DSGVO) und Todesfall (Nachweis der Erben). Beide behandeln inzwischen die Gutachten B10 und B6, freigegeben sind sie noch nicht. Beim [Marktkatalog](../vertrag/marktkatalog.md) fehlt die Rechtsprüfung je Quelle, bei [Experimenten](../betrieb/experimente.md) die Prüfung aus E25. Die Freigabe von Schadenzahlungen durch zwei Personen bleibt nach E8, außer bei Zusagen der Regel für kleine Schäden (E37).

**Abgelehnte Anträge:** Eine Regel lehnt Anträge automatisch ab. Das Schreiben bietet eine Prüfung durch einen Menschen an. Dafür gibt es den [Einspruch](../schaden/einsprueche.md). Eine Person [prüft und entscheidet](../schaden/einspruch-entscheidung.md), annehmen kann sie den Antrag aber nur nach denselben Regeln.

## Rechtlicher Zwang

Jede Aufgabe trägt ein Kennzeichen, ob eine Vorschrift verlangt, dass ein Mensch mitwirkt. Es ist unabhängig davon, ob Mitarbeitende heute beteiligt sind.

| Kennzeichen | Bedeutung | Aufgaben |
| --- | --- | --- |
| Ja | Eine gespeicherte Vorschrift verlangt einen Menschen | 6 |
| In bestimmten Fällen | Die Pflicht hängt vom Einzelfall ab, etwa bei einer automatisierten Entscheidung nach Art. 22 DSGVO | 8 |
| Keiner erkannt | Die genannten Vorschriften enthalten keine solche Pflicht | 21 |
| Ungeklärt | Die Vorschrift fehlt in der Rechtsdatenbank oder die Lage ist offen | 8 |

Die Kennzeichen stehen in `backend/processes/staff_duties.py`. Jede neue Aufgabe braucht eines, sonst schlägt ein Test fehl. „Keiner erkannt“ ist kein Freibrief, denn nur die genannten Vorschriften sind betrachtet.

## Einstufungen

| Beteiligung | Bedeutung |
| --- | --- |
| Nötig | Ohne Mitarbeitende geht es nicht weiter |
| Ausnahme | Eine Regel erledigt den Normalfall, Mitarbeitende den Rest |
| Ersatzweg | Der Kunde erledigt es selbst, Mitarbeitende können es für ihn erfassen |

Das Diagramm zählt umgesetzte Vorgänge je Bereich des Vorgangskatalogs. Es misst nicht, wie oft ein Vorgang vorkommt oder wie lange er dauert. Dafür fehlen Betriebsdaten.

## Aufbau

| Ort | Inhalt |
| --- | --- |
| `backend/processes/staff_tasks.py` | Versionierter Katalog der Aufgaben, Einschätzungen und Leitplanken |
| `backend/processes/staff_duties.py` | Rechtlicher Zwang je Aufgabe mit Begründung und Vorschriften |
| `backend/processes/staff_reviews.py` | Übersicht, Zählung und Prüfgegenstände `workflow` / `automatisierung:<Aufgabe>` |
| `backend/processes/review_status.py` | Stand der Rechtsprüfung, gemeinsam mit den Beendigungen genutzt |
| `webapp/technical-workspace/staff-tasks.mjs` | Übersicht, Filter und Einzelansicht |

| Methode | Pfad | Wirkung |
| --- | --- | --- |
| GET | `/api/technical/staff-tasks` | Aufgaben, Zahlen je Bereich, Leitplanken, Stand der Rechtsprüfung |
| POST | `/api/internal/legal/automation-reviews` | Legt fehlende und veraltete Prüfaufträge an, leeres Objekt als Eingabe |

Die Übersicht braucht die Rolle `technical` und ist rein lesend. Prüfaufträge entstehen unter `/intern#/legal/pruefungen` mit der Rolle `internal`. Frühere Adressen der Übersicht unter `/intern` leiten um. Wer nur eine der beiden Rollen hat, sieht den jeweils anderen Teil nicht. Der Prüfgegenstand enthält Vorschlag und Voraussetzungen, aber nicht die vorläufige Einschätzung. So entsteht der Befund unabhängig von ihr. Gespeichert werden nur Prüfaufträge in `legal.db` über den Vorgang `compliance_review`. Eine Migration war nicht nötig.

**Pflege:** Ein neuer interner Vorgang braucht eine Aufgabe, sonst schlägt `tests/test_mitarbeiterbeteiligung.py` fehl. Wird eine Automatisierung umgesetzt, sind Beteiligung, Einstufung und `VERSION` anzupassen.
