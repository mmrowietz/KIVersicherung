# Messbarkeit kundengerichteter Elemente und Experimente

Stand 26. Dezember 2026. **Status:** Die Technik im Portal ist umgesetzt, siehe [Experimente](experimente.md). Ein Start ist nicht freigegeben, die rechtlichen Fragen sind offen. Eintrag `AP-27` in der [Änderungsplanung](aenderungsplanung.md).

## Ziel

Jedes Element, das ein Kunde sieht oder bedient, lässt sich so messen, dass später Auswertungen möglich sind. Beispiel: Wie wirkt sich ein ausdrücklicher Button „Einspruch erheben“ im Kundenportal auf das weitere Kundenverhalten aus? Dazu sind A/B-Tests nötig, also zufällig oder regelbasiert zugewiesene Varianten derselben Stelle.

Der Entwurf regelt drei Dinge: wie Elemente benannt und protokolliert werden, wie Varianten zugewiesen und begrenzt werden, und welche rechtlichen Grenzen gelten.

## Grundsatz

Varianten dürfen die **Wahrnehmung und Bedienung** verändern, nicht aber **Inhalt, Pflichten und Rechte**. Ein Experiment darf also nie
- eine Pflichtinformation, Widerrufsbelehrung oder Rechtsbehelfsbelehrung auslassen, kürzen oder anders formulieren,
- einen Einspruch, Widerruf, eine Kündigung oder eine Auskunft schwerer machen als in der Standardvariante,
- Fristen, Beträge oder Entscheidungen beeinflussen.

Ob ein Element solchen Schutz hat, legt die Liste der geschützten Elemente fest. Sie wird wie der [Vorgangskatalog](vorgangskatalog.md) versioniert und fachlich geprüft. Es gibt drei Stufen:

| Stufe | Beispiele | Erlaubt |
| --- | --- | --- |
| `fixed` | Pflichtinformationen, Belehrungen, Fristen, Beträge | keine Varianten |
| `rights` | Einspruch, Widerruf, Kündigung, Auskunft | nur Varianten, die den Weg mindestens so sichtbar und kurz lassen wie heute |
| `open` | Reihenfolge, Hilfetexte, Gestaltung | freie Varianten |

Der ausdrückliche Button „Einspruch erheben“ gehört zu `rights`: Heute führt der Weg über den Menüpunkt „Einsprüche“. Er bleibt die Standardvariante und in jeder Gruppe erhalten. Die Testgruppe erhält zusätzlich einen Button direkt an der Entscheidung. Neue Elemente sind `fixed`, bis der Katalog sie einstuft.

## Elemente mit stabilen Schlüsseln

- Jedes kundengerichtete Element erhält einen festen Schlüssel, etwa `portal.dispute.file_button` oder `portal.policy.payment_form`. Die Schlüssel stehen in einem Katalog im Repository.
- Ein Test prüft, dass jeder im Portal verwendete Schlüssel im Katalog steht und jeder Katalogeintrag im Portal vorkommt.
- Umbenennen ist eine neue Version, kein stilles Überschreiben. Alte Messungen bleiben einem Schlüssel zugeordnet.

## Zuweisung

- **Serverseitig und deterministisch:** Die Variante ergibt sich aus einer Prüfsumme über Experiment und Pseudonym des Kunden. Der Browser würfelt nicht. Dadurch bleibt eine Zuweisung stabil, ohne dass der Browser etwas speichern muss.
- **Portal zuerst:** Die Zuweisung hängt am angemeldeten Kunden und braucht keine zusätzliche Speicherung im Endgerät. Ob das Auslesen von Klicks trotzdem unter § 25 TDDDG fällt, ist zu prüfen.
- **Website später:** Besucher sind nicht angemeldet. Eine stabile Zuweisung bräuchte dort eine Speicherung im Endgerät und voraussichtlich eine Einwilligung.
- **Historisiert:** Jede Zuweisung mit Experiment, Variante, Regelversion und Zeitpunkt wird gespeichert, auch Wechsel. Abgeschaltete Experimente bleiben nachvollziehbar.
- **Regel versioniert:** Die Zuweisungsregel `experiment-assignment-v1` ist eine feste Regel mit Version, wie alle Automatisierungen im Projekt.

## Ereignisse

Drei Arten, getrennt gespeichert:

| Art | Beispiel | Zweck |
| --- | --- | --- |
| Sicht | Element `portal.dispute.file_button` in Variante B angezeigt | Nenner jeder Rate |
| Interaktion | Klick, Eingabe begonnen, Eingabe abgebrochen, Abschluss | Verhalten innerhalb des Elements |
| Fachvorfall | bestehender Vorfall, etwa `dispute_filing` | Ergebnis, nur aus den bestehenden Vorfällen |

Sicht und Interaktion tragen Experiment, Variante, Elementschlüssel, Zeitpunkt und einen Sitzungsbezug, damit sich Interaktionen einer Sicht und einem Fachvorfall zuordnen lassen. Eine Auswertung bezieht immer die Sichten als Nenner ein.

Nicht erfasst werden Ausgabe-Inhalte der Eingabefelder, IP-Adressen und genaue Gerätedaten.

## Experimente als Register

Jedes Experiment steht in einem Register mit:
- Hypothese, Element, Varianten und Standardvariante,
- Hauptkennzahl und Nebenkennzahlen, **vor dem Start festgelegt**,
- Mindestgröße der Gruppen, Laufzeit und Abbruchregel,
- Freigabe durch zwei Personen, eine davon mit Rolle `legal`,
- Status: Entwurf, freigegeben, laufend, beendet, abgeschaltet.

Ein Schalter schaltet jedes Experiment ab. Danach zeigt das Portal die Standardvariante, und die Abschaltung wird protokolliert.

## Datenschutz und Recht

- **Rechtsgrundlage** ist zu entscheiden: berechtigtes Interesse nach Art. 6 Abs. 1 lit. f DSGVO mit dokumentierter Abwägung oder Einwilligung. Vorschlag: berechtigtes Interesse für reine Gestaltung, Einwilligung für alles, was über Gestaltung hinausgeht.
- **Datenschutz-Folgenabschätzung** (Art. 35 DSGVO) vor dem ersten Experiment, weil Verhalten über längere Zeit bei einer Versicherung erfasst wird.
- **Pseudonym:** Die Zuordnung Kunde zu Pseudonym liegt in einer eigenen Tabelle. Löschung eines Kunden entfernt sie. Ob die verbleibenden Verhaltensdaten dann anonym sind, ist rechtlich zu prüfen.
- **Auskunft und Löschung:** Die Sichten und Interaktionen gehören in den Personenbezugskatalog, die Auskunft und die Löschfristen (siehe [Auskunft und Löschung](auskunft-loeschung.md)).
- **Widerspruch** nach Art. 21 DSGVO muss die Erfassung beenden, wo das Experiment auf berechtigtem Interesse beruht.
- **Kein Ausschluss von Kunden aus Rechten:** Eine Variante darf keine Gruppe von Kunden von Pflichten oder Rechten ausschließen.

## Auswertung

- Auswertungen laufen lesend auf eigenen Kopien, nicht auf dem Vertragsbestand.
- Die Hauptkennzahl und der Test sind vorab festgelegt. Mehrere Vergleiche werden korrigiert.
- Zu jeder Auswertung gehören Gruppengrößen, Zeitraum, Regelversion und die Angabe, welche Schlüssel betroffen sind.
- Ergebnisse gehen an die Person mit Rolle `legal` und an die fachliche Verantwortung, nicht an Einzelpersonen.

**Was sich messen lässt:** Weil der Button zufällig zugeteilt ist, zeigt der Vergleich der ganzen Gruppen seine Wirkung auf alles Spätere: Einsprüche, Beschwerden, Zahlungen, Kündigungen. Verglichen werden immer alle zugeteilten Kunden, nicht nur die, die geklickt haben.

**Was sich so nicht messen lässt:** Kunden mit und ohne Einspruch direkt zu vergleichen, zeigt nicht die Wirkung des Einspruchs. Diese Gruppen unterscheiden sich schon vorher.

**Fallzahl:** Belastende Entscheidungen sind selten. Vor dem Start ist zu berechnen, ob genug Fälle zusammenkommen. Ohne echte Kunden lässt sich in der Demo nur die Technik prüfen, nicht das Verhalten.

## Architektur

- Eigene Datenbank `experiments.db`, getrennt von Vertrags- und Rechtsdaten, wie `legal.db` und `automation.db` heute.
- Modul `backend/modules/experiments/`: Register, Zuweisung, Schutzliste, Ereignisse.
- API: `GET /api/customer/experiments` liefert dem Portal nur die Varianten der angezeigten Schlüssel, nicht die Regeln. `POST /api/customer/experience-events` nimmt Sichten und Interaktionen entgegen, mit Prüfung der Schlüssel.
- Frontend: kleiner Helfer in `webapp/shared/experiments.mjs`, der Schlüssel an Varianten bindet. Ein Element ohne Schlüssel zeigt die Standardvariante und meldet das.
- Interne Ansicht: Register, Status, Gruppengrößen je Experiment, Freigabe. Einzelne Zuordnungen von Kunden sind für Mitarbeitende nicht sichtbar, außer für Support und nur mit Begründung im Protokoll.

## Abnahme

- Dieselbe Kundin bekommt über Tage und Sitzungen dieselbe Variante. Die Verteilung auf viele Pseudonyme ist ausgeglichen.
- Zu einem Element der Stufe `fixed` lässt sich kein Experiment anlegen. Bei `rights` enthält jede Variante den Standardweg.
- Jede Sicht und Interaktion erscheint im Protokoll mit Experiment, Variante, Regelversion und Zeitpunkt.
- Ein abgeschaltetes Experiment zeigt die Standardvariante, und das Ende wird protokolliert.
- Alle Varianten erfüllen die Barrierefreiheitsprüfung (Tastatur, Kontrast, Beschriftung).
- Auskunft und Löschung erfassen die neuen Tabellen. Der Personenbezugskatalog ist aktualisiert.
- Die Datenbankspezifikation und die Wissensdatei sind aktualisiert.

## Offene Entscheidungen

1. **Rechtsgrundlage:** berechtigtes Interesse mit Abwägung, Einwilligung oder beides?
2. **Geschützte Elemente:** Wer prüft die erste Liste, und welche Elemente sind von Anfang an geschützt? Vorschlag: die drei Stufen oben, freigegeben durch ein Konto mit der Rolle `legal`.
3. **Speicherdauer** der Verhaltensdaten. Vorschlag: 12 Monate nach Ende des Experiments, danach nur Zusammenfassungen.
4. **Staffelung der Erstbewertung:** Soll das erste Experiment der Einspruch-Button sein, oder zuerst ein harmloses Element, um das System zu prüfen? Vorschlag: zuerst ein harmloses Element.
5. **Experimente mit Kunden im Vertrag** (Rechtsverhältnis laufend) und mit Interessenten (noch kein Vertrag): getrennt behandeln oder nicht?

## Nicht im Umfang

- Auswertung mit KI über Kundenverhalten. Dazu braucht es eine eigene Rechtsprüfung und Entscheidung.
- Werbung und Vermarktung. Experimente dienen der Gestaltung des Angebots, nicht dem Verkauf zusätzlicher Produkte.
- Messung im Fremdsystem (Drittanbieter-Analytics). Ohne Entscheidung werden keine Daten an Dritte übertragen.
