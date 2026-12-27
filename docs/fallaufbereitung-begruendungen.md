# Fallaufbereitung und Begründungskatalog (geplant)

**Stand: Entwurf vom 27. Dezember 2026, nicht freigegeben und nicht umgesetzt.** Grundlage ist die Vorgabe vom selben Tag:

- Bevor eine Person einen Schaden oder eine Kündigung bearbeitet, bereitet eine KI den Fall auf.
- Die Person wählt aus vorgeschlagenen Begründungen eines Katalogs.
- Freitext ist nur möglich, wenn keine Begründung passt.
- Die Begründungen stehen in einer Datenbank.

## Rechtliche Einschätzung

Nach vorläufiger Einschätzung ist das zulässig, wenn die Person wirklich selbst entscheidet. Eine anwaltliche Prüfung ersetzt das nicht.

- **Art. 22 DSGVO:** Folgt die Person dem Vorschlag maßgeblich, kann schon der Vorschlag als automatisierte Entscheidung gelten (EuGH, C-634/21). Sie muss alle Angaben sehen, abweichen können und genug Zeit haben. Siehe Gutachten G1.
- **Begründung an den Kunden:** Ein Text aus dem Katalog genügt nur mit den Tatsachen des Falls. Jede Begründung verlangt deshalb die passenden Angaben, etwa die Klausel und den Sachverhalt.
- **Gesundheitsdaten:** Personenschäden brauchen eine eigene Rechtsgrundlage (Art. 9 DSGVO). Bis zur Prüfung bereitet die KI sie nicht auf (E36).
- **Vor dem Einsatz mit echten Daten:** Datenschutz-Folgenabschätzung, Information der Kunden, bei einem fremden Rechner ein Vertrag zur Auftragsverarbeitung. Schulung der Mitarbeitenden nach Art. 4 KI-Verordnung.

## Entwurf

**Aufbereitung.** Jeder Fall erhält vor der Entscheidung eine gespeicherte Aufbereitung: Sachverhalt, Vertrag und Schutz am Schadentag, einschlägige Klauseln, Fristen, offene Fragen und bis zu drei passende Begründungen mit Fundstelle. Fakten und Vorschläge sind getrennt. Feste Regeln liefern Fakten und Fristen, die KI Zusammenfassung und Vorschläge.

**Ausfall.** Fällt die KI aus, bleibt die Aufbereitung nach Regeln. So ist jeder Fall aufbereitet, und gesetzliche Fristen (§ 14 VVG) hängen nicht am Modell.

**Echte Entscheidung.** Kein Vorschlag ist vorausgewählt. Es gibt Vorschläge für und gegen den Kunden. Gespeichert wird, was vorgeschlagen und was gewählt wurde. Eine Übernahmequote nahe 100 % löst eine Stichprobe aus.

**Katalog.** Jede Begründung hat Kennung, Version, Vorgang, Ausgang (etwa Ablehnung), Kurztext, Text für das Schreiben mit Platzhaltern, Pflichtangaben, Fundstelle und Gültigkeit. Versionen werden nie überschrieben. Die Entscheidung speichert Kennung, Version und den fertigen Wortlaut.

**Freitext.** Er wird erst mit „Keine Begründung passt“ frei. Die Person nennt kurz, was fehlt. Daraus entsteht ein Vorschlag für den Katalog, den die Rolle `legal` prüft (E35).

Gründe des Kunden bleiben im [Produktkatalog](beendigungsgruende.md). Die KI nutzt die Schnittstellen der [Schadenauswertung](schadenauswertung.md).

## Akzeptanzkriterien

1. Schadenentscheidung, Abschlag, Kündigung und Rücktritt durch den Versicherer verlangen eine gespeicherte Aufbereitung zum aktuellen Stand. Neue Angaben machen sie ungültig.
2. Ohne KI-Modell funktioniert die Bearbeitung vollständig.
3. Der Server lehnt Freitext ohne die Angabe „Keine Begründung passt“ ab, ebenso Begründungen, die nicht zu Vorgang oder Ausgang passen.
4. Frühere Entscheidungen zeigen immer ihren damaligen Wortlaut.
5. Nichts ist vorausgewählt. Vorschlag, Wahl, Person und Zeitpunkt sind gespeichert.
6. Text des Kunden gilt für das Modell als Inhalt, nie als Anweisung.
7. Die KI kann nur Kennungen aus dem Katalog vorschlagen. Andere Antworten werden verworfen und protokolliert.
8. Vor dem Einsatz wird das Modell an festen, erfundenen Fällen gemessen.

## Schritte

| Schritt | Inhalt | Modell und Aufwand |
| --- | --- | --- |
| 44 | Katalog, Auswahl in allen Entscheidungen, Aufbereitung nach Regeln, Vorgänge, Tests | Opus 5.6, hoch: greift in Entscheidungen und Schreiben ein. Katalogtexte mit mittlerem Aufwand, danach fachliche Durchsicht |
| 45 | Vorschläge durch ein lokales Modell mit offenen Gewichten, Messung, Stichprobe | Opus 5.6, hoch: Schutz vor Anweisungen im Kundentext und Messung |

Schritt 45 braucht Schritt 26 (gemeinsamer Modellzugang), einen Rechner für das Modell (E10d) und die Angaben zu E13.

## Offene Entscheidungen

E34 bis E36 mit Vorschlägen stehen in [Bewertung und Umsetzung](umsetzung-aenderungen.md#entscheidungen-mit-vorschlag).
