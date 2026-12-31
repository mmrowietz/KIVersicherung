# Einsprüche und Rechtsstreitigkeiten (Plan)

**Stand: 26. Dezember 2026. Die Schritte 22 und 23 sind umgesetzt, siehe [Einsprüche aufnehmen](einsprueche.md) und [entscheiden](einspruch-entscheidung.md). Schritt 25 ist umgesetzt, siehe [Verfahren](verfahren.md), [Abwehr für Kunden](abwehr-fuer-kunden.md) und [eigene Klagen](eigene-klagen.md).** Grundlage sind die Anforderungen A11 bis A14 im [Abgleich](../betrieb/anforderungsabgleich.md). Schritte 22, 23 und 25 im [Umsetzungsplan](../plaene/umsetzungsplan.md#block-h-kundenkontakt-und-streitfälle), Entscheidungen E15 bis E18.

## Ziel und Begriffe

Kunden können sich gegen Entscheidungen des Versicherers wehren. Jeder Fall wird aufgenommen, von einer unbeteiligten Person bewertet, begründet beantwortet und bei Bedarf bis zum Gerichtsurteil geführt.

- **Einspruch** ist hier jede Erklärung, mit der ein Kunde eine Entscheidung nicht hinnimmt. Das Wort ist frei gewählt: Gegen private Versicherer gibt es keinen gesetzlichen Widerspruch wie bei Behörden. Auch „Widerspruch“ oder „Beschwerde“ zählt.
- **Beschwerde ohne Entscheidung**, etwa über lange Bearbeitung, nutzt denselben Ablauf ohne Folgen am Vertrag.
- **Streitfall** ist die Akte. Sie bündelt den Einspruch und alle späteren Verfahren zu einer Sache.
- **Verfahren** ist eine Stufe außerhalb des Hauses: Schlichtung, Aufsichtsbeschwerde oder Gericht.

## Was angefochten werden kann

Der Einspruch verweist auf die gespeicherte Entscheidung, nicht nur auf den Vertrag. So bleibt der damalige Stand Grundlage der Bewertung.

| Entscheidung | Grundlage im Bestand | Mögliche Abhilfe über vorhandene Vorgänge |
| --- | --- | --- |
| Ablehnung, Teilleistung oder Schließung eines Teilschadens | `claim_decisions` | `claim_decision`, danach Zahlung mit zweiter Person |
| Rückforderung nach geänderter Entscheidung | `claim_decisions` | `claim_decision` |
| Deckung oder Zuordnung eines Schadens | `claim_item_assessments` | `claim_reassignment` |
| Kündigung wegen Zahlungsverzugs | `policy_changes`, Mahnverfahren | `cancellation_withdrawal` |
| Ordentliche Kündigung oder Kündigung nach Schaden durch den Versicherer | `policy_changes` | `cancellation_withdrawal` |
| Abgelehnte Kündigung oder abgelehnter Widerruf des Kunden | `change_reviews` | Kündigung oder Widerruf mit damaligem Eingang nachholen (neu) |
| Beitragsanpassung, Nachberechnung, Rechnung, Mahnung | `premium_adjustments`, `invoices`, `dunning_notices` | Mahnsperre, Gutschrift oder Rücknahme der Anpassung (beides neu) |
| Ablehnung eines Antrags | `application_decisions` | Neue Prüfung durch einen Menschen (neu) |

Zu einer Entscheidung ist höchstens ein Einspruch offen. Weitere Schreiben ergänzen ihn. Nach einer Antwort ist mit neuen Tatsachen ein weiterer möglich.

## Kündigungen durch den Versicherer

Die Bewertung prüft jede Voraussetzung einzeln und verlangt je Punkt „erfüllt“, „nicht erfüllt“ oder „offen“ mit Beleg. Die Liste gehört zum Vorfall der Produktversion.

| Grund | Prüfpunkte |
| --- | --- |
| Alle | Richtiger Empfänger, Textform, Zugang und Tag, Grund genannt, Frist eingehalten, Vertragsende richtig, Vollmacht |
| `payment_default` | Forderung bestand und war fällig, Mahnung mit Einzelbeträgen und Rechtsfolgen, Frist von mindestens zwei Wochen ab Zugang, Verzug bei Kündigung, **keine Zahlung innerhalb eines Monats danach** (§ 38 VVG) |
| `first_premium_rescission` | Erster Beitrag war fällig und bei Zugang des Rücktritts nicht gezahlt, Kunde hat die Nichtzahlung zu vertreten, kein Beitrag verlangt (§§ 37, 39 VVG) |
| `insurer_ordinary` | Ende der Versicherungsperiode, Frist nach § 11 VVG und Vertrag |
| `insurer_after_claim` | Anerkennung oder Ablehnung im Sinne von § 111 VVG, Monatsfrist, ein Monat Kündigungsfrist |

**Wirkung eines Einspruchs:** Er hält die Kündigung nicht von selbst auf. Fällt der Streit in die Zeit vor dem Vertragsende, wird er vorrangig entschieden. Ist die Kündigung fehlerhaft, wird sie zurückgenommen und der Schutz gilt ohne Lücke weiter. Schäden aus der Zwischenzeit werden neu geprüft, der Beitrag wird ausgeglichen. Ein Schreiben bestätigt das.

Eine Zahlung innerhalb der Monatsfrist erkennt das System auch ohne Einspruch und legt die Rücknahme zur Bestätigung vor (Schritt 20).

## Ablauf

```text
Eingang (Portal, Postfach, Brief, Telefon)
  -> Akte mit angefochtener Entscheidung, Eingangsbestätigung
  -> Folgen sichern: Mahnsperre bei bestrittener Rechnung, Löschsperre, Vorrang bei nahem Vertragsende
  -> Zuständige Person, nicht die Person der ersten Entscheidung
  -> Bewertung: Tatsachen, Prüfpunkte, Vorschriften, Urteile, Betrag, Risiko
  -> Rückfragen über das Postfach
  -> Entscheidung: volle Abhilfe, teilweise Abhilfe, Zurückweisung, Vergleich
  -> Folgen über vorhandene Vorgänge, Antwort mit Begründung und weiteren Wegen
  -> Schlichtung, Aufsicht oder Gericht -> Ergebnis umsetzen -> Abschluss
```

| Zustand | Übergang |
| --- | --- |
| Eingegangen | Eine Person übernimmt → In Prüfung |
| In Prüfung | Frage an den Kunden → Wartet auf Kunden, Antwort → In Prüfung |
| In Prüfung | Entscheidung → Abgeholfen, Teilweise abgeholfen, Zurückgewiesen oder Verglichen |
| Jeder offene Zustand | Kunde nimmt zurück → Zurückgenommen |
| Zurückgewiesen, Teilweise abgeholfen | Neue Tatsachen → In Prüfung, Verfahren beginnt → Im Verfahren |
| Eingegangen, In Prüfung, Wartet auf Kunden | Kunde wendet sich direkt an Schlichtung, Aufsicht oder Gericht → Im Verfahren |
| Im Verfahren | Endgültiges Ergebnis umgesetzt → Abgeschlossen |

Zustände werden aus Einträgen abgeleitet. Alle Übergänge kommen in den [Vorgangskatalog](../betrieb/vorgangskatalog.md).

## Regeln

1. **Keine Hürden beim Eingang.** Auch ein später oder formloser Einspruch wird angenommen. Die Verjährung wird bewertet, nicht als Grund genutzt, den Eingang abzulehnen.
2. **Andere Person.** Wer die angefochtene Entscheidung getroffen oder freigegeben hat, entscheidet nicht über den Einspruch. Das sichert auch die Datenbank.
3. **Begründung mit Belegen.** Genannte Vorschriften werden wörtlich gegen die Rechtsdatenbank geprüft, mit dem Wortlaut am Tag der Entscheidung, soweit er gespeichert ist.
4. **Fristen als versionierte Regel.** Vorschlag: Eingangsbestätigung am selben Tag, Antwort in 14 Tagen, sonst Zwischenbescheid mit Grund und neuem Termin. Der Tageslauf zeigt überfällige Fälle.
5. **Folgen nur über den Vorgangskatalog.** Entscheidung über den Einspruch und Folge entstehen gemeinsam oder gar nicht. Zahlungen brauchen weiter eine zweite Person.
6. **Keine Nachteile.** Ein offener Einspruch gegen eine Rechnung sperrt ihre Mahnung und eine Kündigung wegen dieser Forderung.
7. **Vertraulich.** Risikoeinschätzung und anwaltliche Schreiben sieht nur, wer den Fall bearbeitet. Kunden sehen Stand, eigene Angaben, Antworten und Fristen. Was eine Auskunft nach DSGVO umfasst, ist rechtlich zu klären.
8. **Vertretung.** Anwälte und andere Vertreter werden mit Vollmacht erfasst. Danach gehen Schreiben an sie.
9. **Aufbewahrung.** Ein offener Streitfall verhindert die Löschung von Kunde, Vertrag und Schaden. Danach gilt eine eigene Frist.
10. **Lernen.** Gründe und Ergebnisse sind verschlüsselt. Häufen sich Abhilfen zu einer Regel, entsteht ein Eintrag für die Fachprüfung der Regel.

## Bewertung

Der Bericht ist intern und enthält:

- Angefochtene Entscheidung mit damaligem Vertragsstand, Begründung und Schreiben
- Vorbringen des Kunden, neue Tatsachen und offene Fragen
- Prüfpunkte mit Ergebnis und Beleg
- Passende Vorschriften, freigegebene Interpretationen und Urteile aus der [Rechtsdatenbank](../recht/rechtsdatenbank.md)
- Betrag im Streit, mögliche Kosten und Einschätzung der Aussichten in drei Stufen mit Begründung
- Empfehlung und Entscheidung, jeweils mit Person

**KI:** Der Ablauf funktioniert ohne KI. Später kann ein selbst betriebenes Modell Vorbringen zusammenfassen und Fundstellen vorschlagen. Voraussetzungen sind E13 für Kundendaten und eine bestandene Messung. Die [Urteilsvorhersage](../ki/ki-agent.md#urteilsvorhersage) misst Modelle. Eine Prognose für einen einzelnen Streitfall ist erst zu erwägen, wenn ein Modell die Vergleichswerte belegbar übertrifft. Über einen Einspruch entscheidet immer ein Mensch. Das passt zu Art. 22 Abs. 3 DSGVO, der bei zulässigen automatisierten Entscheidungen Anfechtung und menschliches Eingreifen verlangt.

## Verfahren außerhalb des Hauses

| Verfahren | Inhalt | Besonderes |
| --- | --- | --- |
| Schlichtung | Anrufung, Stellungnahme, Vorschlag oder Entscheidung, Annahme | Anerkannte Schlichtungsstelle nach § 214 VVG. Wie weit ihre Entscheidungen binden, steht in ihrer Verfahrensordnung und wird als versionierte Regel mit Quelle hinterlegt. Der Rechtsweg bleibt offen |
| Aufsichtsbeschwerde | Anfrage, Stellungnahme, Ergebnis | Entscheidet den Streit nicht, kann aber eine Regel infrage stellen |
| Klage des Kunden | Zustellung, Mandat, Erwiderung, Termin, Urteil, Rechtsmittel, Rechtskraft, Kosten | Gericht am Wohnsitz des Kunden ist möglich (§ 215 VVG) |
| Klage oder Mahnbescheid des Versicherers | Forderung, Freigabe, Antrag, Titel | Nur offene Beiträge und Rückforderungen, mit Freigabe durch eine zweite Person. Zuständig ist allein das Gericht am Wohnsitz des Kunden |
| Abwehr für den Kunden | Ein Geschädigter verklagt den Kunden | Besonderheit der Haftpflicht: Der Versicherer wehrt unbegründete Ansprüche ab und trägt gebotene Kosten (§§ 100, 101 VVG). Gehört zum Schaden und ist kein Streit mit dem Kunden |

**Gerichtliche Fristen** werden nicht berechnet. Eine Person trägt sie mit Quelle ein, eine zweite bestätigt sie. Der Tageslauf erinnert mehrfach. Eine Frist gilt erst mit Nachweis als erledigt. Eine versäumte Frist ist ein eigener Eintrag und verschwindet nicht.

**Umsetzung eines Ergebnisses:** Urteil, Vergleich oder Schlichterspruch führt zu denselben Folgen wie eine Abhilfe. Umgesetzt wird erst nach Eintrag von Rechtskraft, vorläufiger Vollstreckbarkeit oder Annahme.

**Kosten und Reserve:** Anwalts- und Gerichtskosten werden je Verfahren erfasst. Für offene Verfahren wird vorerst pauschal eine Reserve gebildet, getrennt von der [Schadenreserve](schadenreserven.md).

**Fristlauf:** Nach § 15 VVG ruht die Verjährung ab Anmeldung bis zum Zugang der Entscheidung in Textform. Verhandlungen und Verfahren können sie erneut hemmen (§§ 203, 204 BGB). Die Akte hält dafür die nötigen Tage fest, das Ergebnis bewertet ein Mensch.

## Schreiben

- Eingangsbestätigung, Rückfrage, Zwischenbescheid, Antwort, Bestätigung der Rücknahme
- Neue Hinweise in Schreiben zu Ablehnung, Teilleistung, Kündigung durch den Versicherer und Beitragsanpassung: Einspruch, Schlichtung, Aufsicht, Rechtsweg (Nr. 19 und 20 in § 1 Abs. 1 VVG-InfoV nennen diese Angaben für die Information vor Vertragsschluss)
- Texte sind versioniert und vor einem echten Betrieb rechtlich zu prüfen

## Aufbau

| Baustein | Aufgabe |
| --- | --- |
| `backend/modules/disputes/` | Regeln, Zustände, Prüfpunkte, Fristen. Kennt weder Schaden- noch Vertragstabellen |
| `backend/database/dispute_store.py` | Vorgänge in je einer Transaktion, Aufruf der Folgen |
| `backend/processes/dispute_handling/` | Prozessdefinition und Datenbankspezifikation |
| `webapp/customer-portal/disputes.mjs` | Einspruch an der Entscheidung einlegen, Stand verfolgen |
| `webapp/internal-workspace/disputes.mjs` | Arbeitsliste, Akte, Bewertung, Fristen |

| Tabelle | Inhalt |
| --- | --- |
| `disputes` | Nummer, Kunde, Art und Kennung der Entscheidung, Eingangsweg, Eingangstag |
| `dispute_statements` | Vorbringen und Ergänzungen, unveränderlich |
| `dispute_representatives` | Vertretung mit Vollmacht und Ende |
| `dispute_assignments` | Zuständige Person |
| `dispute_assessments`, `dispute_assessment_points` | Bewertung mit Prüfpunkten, Belegen, Betrag und Risiko |
| `dispute_decisions` | Ergebnis, Begründung, Person und Verweis auf den ausgeführten Vorgang |
| `dispute_proceedings`, `dispute_proceeding_events` | Verfahren mit Stelle, Aktenzeichen und Verlauf |
| `dispute_deadlines`, `dispute_deadline_events` | Fristen, Bestätigung, Erinnerung und Erledigung |
| `dispute_costs` | Kosten und Reserve |

Tabellen werden nur ergänzt und stehen im Personenbezugskatalog, in Auskunft und Löschung.

| Geplanter Vorgang | Auslöser |
| --- | --- |
| `dispute_filing`, `dispute_supplement`, `dispute_withdrawal` | Kunde, Erfassung auch intern |
| `dispute_assignment`, `dispute_question`, `dispute_assessment`, `dispute_decision` | Versicherer |
| `dispute_reminder` | Tageslauf |
| `proceeding_opening`, `proceeding_event`, `proceeding_result` | Dritte oder Versicherer |
| `deadline_entry`, `deadline_confirmation`, `deadline_completion` | Versicherer |

Die Vorgänge kommen mit dem jeweiligen Schritt in den Katalog und in die Datenbankspezifikation.

## Abweichungen in Schritt 22

- Ein gemeinsamer Verlauf `dispute_entries` ersetzt `dispute_statements` und `dispute_assignments`.
- Sperren werden aus offenen Fällen abgeleitet, nicht gespeichert.
- Der Tageslauf heißt im Katalog `dispute_supervision` statt `dispute_reminder`.
- Vertretungen und Dateien direkt am Fall folgen später. Dateien gehen über das Postfach ein.
- Ein Einspruch gegen eine Beitragsanpassung hält keine Mahnung an, nur einer gegen die Rechnung oder Mahnung.

## Abweichungen in Schritt 23

- Zwischenbescheide sind ein eigener Vorgang `dispute_interim_notice`.
- Statt einer Gutschrift gibt es einen Verzicht (`invoice_waiver`), den spätere Abrechnungen berücksichtigen.
- Eine schon ausgeführte Korrektur lässt sich als Abhilfe bestätigen. Das gilt für alles, wofür es keine eigene Abhilfe gibt.
- Bewertung und Entscheidung kommen von derselben Person.

## Abnahme

**Schritt 22, Aufnahme**

1. Ein Kunde legt im Portal zu jeder eigenen belastenden Entscheidung Einspruch ein, Mitarbeitende erfassen ihn für ihn. Fremde Entscheidungen sind nicht erreichbar.
2. Akte, Sperren und Eingangsbestätigung entstehen gemeinsam oder gar nicht. Wiederholtes Absenden legt keine zweite Akte an.
3. Der offene Einspruch verhindert Löschung, Mahnung der bestrittenen Rechnung und Kündigung wegen dieser Rechnung. Nach dem Abschluss enden diese Sperren.
4. Überfällige Fälle und nahe Vertragsenden stehen oben in der Arbeitsliste.
5. Kein belastendes Schreiben geht ohne Hinweis auf die weiteren Wege hinaus.

**Schritt 23, Bewertung und Entscheidung**

1. Die Person der angefochtenen Entscheidung kann nicht entscheiden, auch nicht direkt in der Datenbank.
2. Ohne vollständige Prüfpunkte gibt es keine Entscheidung. Bei einer Kündigung wegen Zahlungsverzugs ist die Zahlung innerhalb eines Monats ein eigener Punkt.
3. Eine Abhilfe nimmt die Kündigung ohne Lücke zurück oder ersetzt die Schadenentscheidung. Scheitert die Folge, gibt es auch keine Entscheidung.
4. Die Antwort nennt Ergebnis, Begründung und weitere Wege. Interne Einschätzungen erscheinen weder im Schreiben noch im Portal.
5. Alle früheren Entscheidungen und Bewertungen bleiben lesbar.

**Schritt 25, Verfahren**

1. Zu einer Akte lassen sich mehrere Verfahren und Instanzen führen.
2. Eine gerichtliche Frist gilt erst nach Bestätigung durch eine zweite Person. Eine unbestätigte, nahe oder versäumte Frist ist überall sichtbar, wo der Fall erscheint.
3. Ein Ergebnis wirkt erst nach Rechtskraft, vorläufiger Vollstreckbarkeit oder Annahme.
4. Die Abwehr eines Anspruchs gegen den Kunden ist vom Streit mit dem Kunden getrennt.
5. Tests nutzen nur erfundene Fälle.

## Grenzen

- Das System gibt keine Rechtsberatung und übermittelt nichts an Gerichte, Schlichtungsstellen oder Behörden.
- ZPO (Auszug) und VSBG stehen im Quellenregister. Ihr Wortlaut kommt mit dem nächsten Abruf der Gesetze in die Rechtsdatenbank.
- Fristen, Zuständigkeiten und Texte sind Vorschläge und brauchen juristische Prüfung.
- Die EIOPA-Leitlinien zur Beschwerdebearbeitung (EIOPA-BoS-12/069) wendet die BaFin nach ihrer Übernahmetabelle an. Der Text selbst ist noch gegen diesen Plan zu prüfen.
