# Rechtsdatenbank

Sie speichert Gesetze und EU-Rechtsakte im Wortlaut der Anbieter, je Paragraph, Artikel oder Anhang und mit allen abgerufenen Fassungen. Dazu kommen Entscheidungen der Bundesgerichte, des Gerichtshofs der EU und der Oberlandes- und Landgerichte in Nordrhein-Westfalen, verknüpft mit den Vorschriften, die sie nennen. Positionen von BaFin, EIOPA, Datenschutzkonferenz und EDSA erhalten eine eigene Einordnung. Ein täglicher Lauf hält alle Quellen aktuell. Eigene [Interpretationen](#interpretationen) stützen sich auf geprüfte Zitate. [Prüfaufträge](#prüfaufträge) bewerten damit bestehende und angedachte Prozesse. Ein [KI-Agent](../ki/ki-agent.md) kann Interpretationen und Befunde als Entwurf vorschlagen. Umgesetzt sind Teil 1 bis 8 aus dem [Entwicklungsplan](../plaene/compliance-entwicklungsplan.md). Die Inhalte sind keine Rechtsberatung, die Einordnung ist **nicht juristisch geprüft**.

## Abnahme

- Ein zweiter Abruf ohne Änderung erzeugt keine neue Fassung, auch wenn der Anbieter die Datei neu erzeugt hat.
- Eine geänderte Vorschrift erzeugt genau einen neuen Wortlaut. Unveränderte Vorschriften werden geteilt.
- Jeder frühere Kenntnisstand bleibt abrufbar, künftige Fassungen sind gekennzeichnet.
- Ein gescheiterter Abruf wird festgehalten und hält die übrigen Rechtsakte nicht auf.
- Eine Entscheidung ist nur einmal gespeichert, auch wenn mehrere Suchbegriffe sie finden.
- Zitate wie „§ 28 Abs. 2 VVG“ oder „Art. 22 DSGVO“ führen zur richtigen Vorschrift. Zweifelhafte Treffer nennen ihren Grund.
- Zieht die Quelle eine Entscheidung zurück, ist ihr Text gelöscht. Kennung, Prüfsumme und Zeitpunkt bleiben.
- Wortlaut und eigene Einordnung einer Aufsichtsposition sind getrennt gespeichert und angezeigt.
- Entwurf, künftig anzuwendende, geltende und aufgehobene Positionen sind unterscheidbar. Jede nennt Herausgeber, Adresse und Datum.
- Eine neue Fassung, eine geänderte Erklärung der BaFin oder ein passendes Urteil verlangt eine erneute Prüfung der Einordnung.
- Eine Interpretation wird nur gespeichert, wenn jedes Zitat wörtlich in der gespeicherten Quelle steht. Ein falsches Zitat oder eine falsche Randnummer wird abgelehnt.
- Ändert sich die Vorschrift oder ein Beleg oder kommt eine Entscheidung oder Aufsichtsposition dazu, steht eine freigegebene Interpretation auf „Erneut zu prüfen“. Sie wird nie still überschrieben.
- Ruft ein Gericht eine Entscheidung zurück, verschwindet auch das Zitat.
- Ein früherer Befund ist mit seinem Prüfgegenstand, dem Wortlaut der Vorschriften und den Fassungen der Interpretationen reproduzierbar.
- Ein geänderter Prozess, eine geänderte Vorschrift oder eine betroffene Interpretation öffnet die darauf gestützten Befunde.
- Bestehende und angedachte Prozesse sind unterscheidbar. Ein Befund auf einer nicht freigegebenen Interpretation trägt einen Vorbehalt.
- Ein Agent kann einen Auftrag allein mit dessen Unterlagen bearbeiten. Erfundene Zitate werden abgelehnt, freigeben können nur Menschen.
- Nach einem Ausfall holt der nächste Lauf den ganzen Zeitraum nach. Was eine Quelle rückwirkend nicht anbietet, ist benannt.
- Eine gestörte, hängende oder langsame Quelle hält die anderen nicht auf, auch nicht den Tageslauf der Verträge.
- Neue, geänderte und zurückgezogene Dokumente stehen in einer Liste. Ausfälle, offene Dokumente und überfällige Läufe sind sichtbar.

## Tägliche Aktualisierung

Der Server prüft beim Start und danach stündlich, welche Abrufe am [deutschen Kalendertag](../betrieb/fachlicher-tag.md) noch fehlen, und startet sie im Hintergrund. `KIV_LEGAL_UPDATES=0` schaltet das ab. Von Hand gleicht dieser Befehl alle Quellen ab, mit Namen nur einzelne, etwa `gii ris`:

```bash
python3 -m backend.jobs.legal_daily
```

In der Webapp startet die Rolle `legal` ausgewählte Quellen unter **Rechtsdatenbank → Aktualisierung**, siehe [Abrufe aus der Webapp](rechtsdatenbank-abrufe.md). Je Anbieter läuft höchstens ein Abruf, auch über Prozesse hinweg.

| Abruf | Nach einem Ausfall |
| --- | --- |
| `gii` Bundesgesetze | Geltende Fassung. Fassungen dazwischen bietet die Quelle nicht an |
| `eu_acts` EU-Rechtsakte | Alle seit dem ersten Abruf erschienenen Fassungen |
| `ris` Bundesgerichte | Neue, geänderte und zurückgezogene Entscheidungen seit dem letzten vollständigen Lauf |
| `eu` Gerichtshof der EU | Neue und geänderte Entscheidungen, erkannt am Bearbeitungsstand |
| `nrw` Gerichte in Nordrhein-Westfalen | Neue Entscheidungen, nachgetragene Angaben und Rückrufe. Berichtigungen im Text zeigt die Quelle nicht an |
| `bafin` | Alle dann verlinkten Dokumente. Was zwischendurch erschien und wieder entfiel, bleibt unbekannt |
| `eiopa` | Neue und geänderte Dokumente laut Seitenübersicht, wegen der Abrufsperre über mehrere Tage |
| `dsk` Datenschutzkonferenz | Alle dann verlinkten Dokumente |
| `edsa` | Neue und geänderte Dokumente laut Seitenübersicht |

- **Unabhängigkeit:** Jeder Anbieter läuft in einem eigenen Thread, Abrufe desselben Anbieters nacheinander.
- **Wiederholung** (`updates.RULESET`): Ein vollständiger oder unvollständiger Lauf genügt für den Tag. Ein gescheiterter wird nach etwa einer Stunde wiederholt, höchstens dreimal am Tag. Auch Läufe von Hand zählen. Einzelne Abrufe versucht der Lauf bei Störungen (Status 500, 502 bis 504, Zeitüberschreitung) bis zu dreimal, bei der EIOPA einmal. Nach zehn Störungen in Folge endet er.
- **Zustand:** „Aktuell“, „Unvollständig“ mit Zahl der offenen Dokumente, „Gestört“, „Überfällig“ ohne Lauf seit gestern, „Noch kein Lauf“.
- **Ausfall** heißt: mindestens ein ganzer Kalendertag ohne erfolgreichen Lauf. Auch ein ausgeschalteter Server zählt.
- **Serverende:** Ein laufender Abruf bricht ab und wird nicht protokolliert. Gespeicherte Dokumente bleiben, der nächste Start beginnt den Lauf neu.
- **Änderungsliste:** Sie entsteht beim Lesen aus den gespeicherten Fassungen. Auch der Erstabruf zählt als neu, ein nachgeladener oder besser zerlegter Wortlaut als geändert. Dass die Quelle ein Aufsichtsdokument nicht mehr verlinkt, zeigt nur dessen eigene Seite.
- **Grenzen:** Läuft ein Befehl von Hand gleichzeitig mit dem Server, entstehen keine doppelten Fassungen, aber doppelte Abrufe. Eine Benachrichtigung bei Störungen gibt es nicht. Hinweise auf noch nicht konsolidierte Gesetze aus dem Bundesgesetzblatt fehlen noch.
- **Übergangslösung:** Der Zeitgeber ist ein Thread im lokalen Server. Ziel ist ein Zeitplandienst, der denselben Befehl aufruft, Auslöser der Betrieb mit mehreren Servern. Schnittstelle bleibt `run_due()`, eine Datenmigration ist nicht nötig. Abnahme: `tests/test_rechtsaktualisierung.py`.

## Einzelne Abrufe

```bash
python3 -m backend.jobs.legal_import
```

```bash
python3 -m backend.jobs.legal_decisions
```

```bash
python3 -m backend.jobs.legal_positions
```

Der erste Befehl holt die Rechtsakte, mit Kürzeln nur einzelne, etwa `vvg dsgvo`. Der zweite holt Entscheidungen, mit `ris` nur die der Bundesgerichte, mit `eu` nur die des Gerichtshofs, mit `nrw` nur die aus Nordrhein-Westfalen. Der dritte holt Positionen der Aufsicht, mit `bafin`, `eiopa`, `dsk` oder `edsa` nur die einer Behörde. Der erste Abruf dauert rund zwei Minuten für die Rechtsakte, fünf für die Entscheidungen und eine für die BaFin, zusammen etwa 100 MB. Nordrhein-Westfalen braucht rund 20 Minuten, Datenschutzkonferenz und EDSA zusammen etwa vier Minuten. Die EIOPA braucht mehrere Läufe. Gesendet werden Adressen, Kennungen und Suchbegriffe aus dem Quellenregister, keine eigenen Daten. Verweise auf andere als die eingetragenen Anbieter werden abgelehnt, der Abruf ist immer verschlüsselt.

## Bestand

Das Quellenregister `legal/register.py` nennt Anbieter, Nutzungsbedingungen, Lücken und Verbindlichkeit.

| Rechtsraum | Rechtsakte | Quelle |
| --- | --- | --- |
| Deutschland | VVG, VVG-InfoV, VAG, DeckRV, RechVersV, VersVermV, VersStG, BDSG, TDDDG, KI-MIG, VSBG, HGB in Auszügen (§§ 238 bis 342), AO in Auszügen, AktG in Auszügen (§§ 76 bis 116), GwG, AWG, UWG, AGG, HinSchG, BFSG, GewO in Auszügen (§§ 11 bis 11d, 34 bis 34l), BGB in Auszügen (§§ 104 bis 218, 241 bis 432, 823 bis 853, 1922 bis 1966, 2032 bis 2063, 2353 bis 2370), ZPO in Auszügen (Gerichtsstand, Kosten, Fristen, Klage, Rechtsmittel, Mahnverfahren, Vollstreckbarkeit) | Gesetze im Internet |
| EU | Solvency II und delegierte Verordnung, IDD, Klauselrichtlinie, DSGVO, ePrivacy-Richtlinie, DORA mit den Delegierten Verordnungen 2024/1772 und 2025/301, KI-Verordnung, Verordnungen 2580/2001 und 269/2014 zu Finanzsanktionen ohne Anhänge | Amt für Veröffentlichungen der EU |

Der [Rechtshinweis von EUR-Lex](https://eur-lex.europa.eu/content/legal-notice/legal-notice.html?locale=de) erlaubt die Weiterverwendung der Rechtsdokumente, auch kommerziell (geprüft am 24. Dezember 2026). Deutsche Entscheidungen und amtliche Leitsätze sind nach § 5 UrhG nicht geschützt. Einzelne Dokumente können besondere Bedingungen haben.

**KI und Datenschutz** gehören zum Umfang (Vorgabe vom 25. Dezember 2026), weil die Anwendung selbst KI nutzen soll:

| Thema | Rechtsakte | Beispiele für Prüfaufträge |
| --- | --- | --- |
| KI | KI-Verordnung (AI Act), deutsches Durchführungsgesetz KI-MIG | Art. 6 und Anhang III zur Einstufung als Hochrisiko-System, Art. 26 zu Pflichten der Betreiber, Art. 50 zur Transparenz |
| Datenschutz | DSGVO, BDSG | Art. 22 DSGVO zu automatisierten Entscheidungen, Art. 28 DSGVO zur Auftragsverarbeitung, etwa auf gemieteten Rechnern, Art. 35 DSGVO zur Folgenabschätzung |
| Webauftritt | TDDDG (früher TTDSG), ePrivacy-Richtlinie | § 25 TDDDG zu Cookies und Zugriffen auf Endgeräte |

Die Pflichten der KI-Verordnung gelten gestaffelt (Artikel 113). Zitate des TTDSG werden dem heutigen TDDDG zugeordnet. Leitlinien der Datenschutzbehörden stehen unter [Aufsicht](#aufsicht).

Ein weiterer Rechtsakt dieser Anbieter braucht nur einen Eintrag im Register. Ein geänderter Auszug wird beim nächsten Abruf neu gelesen, auch wenn die Quelle unverändert ist. Die Auswahl der BGB-Abschnitte ist ein Vorschlag und fachlich zu bestätigen.

## Entscheidungen

| Quelle | Auswahl | Probeabruf am 25. Dezember 2026 |
| --- | --- | --- |
| Rechtsinformationen des Bundes | Suchbegriffe in `DECISION_SEARCHES`, vor allem VVG und Haftpflichtversicherung beim BGH, Datenschutz und KI bei allen Bundesgerichten | 1803, davon 1370 BGH, 115 BAG, 97 BFH, 96 BVerwG, 75 BVerfG, 42 BSG, 8 BPatG |
| Amt für Veröffentlichungen der EU | Urteile und Beschlüsse, die einen beobachteten EU-Rechtsakt auslegen | 306, davon 43 nur auf Französisch |
| Justiz Nordrhein-Westfalen | Oberlandes- und Landgerichte, Suchbegriffe in `STATE_SEARCHES`: VVG, VAG, VersVermV, DSGVO und KI-Verordnung | 2354, davon 1196 Oberlandesgerichte und 1158 Landgerichte |

- **Auswahl:** Entscheidungen ab 2010 (Bund), 2000 (EU) und 2016 (Nordrhein-Westfalen). Oberlandes- und Landgerichte anderer Länder fehlen, siehe [Geprüfte Quellen](#geprüfte-quellen). Die Suchbegriffe sind ein Vorschlag und fachlich zu bestätigen.
- **KI:** Zur KI-Verordnung und zum KI-MIG gibt es im Bestand noch keine Entscheidung. Die Suche läuft täglich mit. Der Begriff „künstliche Intelligenz“ gilt nicht für das Bundespatentgericht, dort geht es um Patente und Marken.
- **Datum:** Ohne Verkündung zählt der Tag der Zustellung.
- **Zuordnung:** Normangaben des Gerichts oder Amts (`source`) und im Text erkannte Zitate (`text`) sind getrennt gespeichert. Zugeordnet wird nur, wenn der Rechtsakt beim Zitat steht. „§ 28 Abs. 2“ ohne Gesetz und Kommentarstellen wie „Prölss/Martin, VVG § 28 Rn. 5“ zählen nicht.
- **Unklar** sind Zitate bestimmter, meist früherer Fassungen (`old`), Entscheidungen vor Inkrafttreten des heutigen Gesetzes (`before`) und in EuGH-Verfahren aus anderen Staaten deutsche Gesetzesnamen (`foreign`). So kann „Bürgerliches Gesetzbuch“ dort das slowakische meinen.
- **Güte:** In 266 geprüften Entscheidungen fand die Texterkennung 363 von 398 Normangaben des Gerichts wieder (91 %). Eine Stichprobe von 36 Treffern war richtig zugeordnet. Bei den Gerichten aus Nordrhein-Westfalen waren 24 von 24 geprüften Treffern richtig zugeordnet. Das ersetzt keine juristische Prüfung.
- **Regeln:** Jedes Zitat trägt die Regelversion `citations.VERSION`. Nach einer Änderung wertet der nächste Lauf alle gespeicherten Texte neu aus, ohne sie erneut abzurufen.
- **Änderungen:** Der Bund führt ein Änderungsprotokoll. Der Lauf liest es tageweise ab dem letzten vollständigen Lauf, weil der Anbieter längere Zeiträume nicht zuverlässig beantwortet. Bei der EU zeigt der Bearbeitungsstand eine Änderung. Scheitert ein Dokument, bleibt der Beginn stehen und der nächste Lauf holt den Zeitraum nach.
- **Nordrhein-Westfalen:** Die Trefferliste zeigt neue Entscheidungen und nachgetragene Normen oder Leitsätze. Fehlt eine Entscheidung in der Liste, prüft der Lauf ihre Seite. Nur wenn auch die fehlt, gilt sie als zurückgezogen. Verschwinden mehr als 20 auf einmal, bricht der Lauf ab und löscht nichts. Eine Berichtigung, die nur den Text ändert, bleibt unbemerkt. Einige Gerichte tragen die Begründung in das Feld für den Tenor ein. Sie wird an der Überschrift abgetrennt, ohne Überschrift bleibt sie im Tenor.
- **Rückruf:** Der Text aller Fassungen wird gelöscht und in der Datei überschrieben (`secure_delete`). Sicherungskopien von `data/legal.db` sind davon nicht erfasst und gesondert zu behandeln.
- **Sprache:** Fehlt ein deutscher Text, wird die englische, sonst die französische Fassung gespeichert und gekennzeichnet. Jeder Lauf sucht erneut nach dem deutschen Text. Verbindlich ist die Verfahrenssprache.
- **Grenzen:** Rechtskraft und Überholung durch spätere Entscheidungen werden nicht geprüft. Für die EU gibt es noch keinen Rückruf, weil das Verzeichnis keine Löschungen meldet.
- **Anbieter:** Der Bund erlaubt etwa 600 Abrufe je Minute, der Lauf bleibt bei höchstens 400 und wartet nach Status 429. Der Dienst ist im Testbetrieb. Adresse, Format und Lizenz können sich ändern.

## Aufsicht

| Quelle | Auswahl | Bestand am 25. Dezember 2026 |
| --- | --- | --- |
| BaFin | Rundschreiben, Auslegungsentscheidungen, Merkblätter und Aufsichtsmitteilungen, die Themenseiten zur Versicherungsaufsicht verlinken, dazu Konsultationen ab 2024 | 50, davon 8 Entwürfe |
| BaFin | Übernahmetabelle, Blatt EIOPA | 52 Leitlinien |
| Datenschutzkonferenz | Beschlüsse, Orientierungshilfen, Kurzpapiere und Anwendungshinweise ab 2017 | 142, davon 9 aufgehoben |
| EDSA | Leitlinien, Empfehlungen und allgemeine Stellungnahmen. Verbindliche Beschlüsse zu einzelnen Verfahren fehlen | 74, davon 7 Entwürfe und 19 nur auf Englisch, 1 ohne Wortlaut |
| EIOPA | Leitlinien, Empfehlungen, aufsichtliche Stellungnahmen, Stellungnahmen und Konsultationen ab 2025, ohne Altersversorgung, Stresstests und Verwaltung | rund 140 gefunden, siehe Grenzen |

- **Verbindlichkeit** folgt aus der Dokumentart (`positions.KINDS`): Leitlinien und Empfehlungen „Einhalten oder begründen“, Rundschreiben und Auslegungsentscheidungen „Verwaltungspraxis“, alles andere „Orientierung“.
- **Status:** Konsultationen sind Entwürfe. „Aufgehoben“ gilt nur, wenn die Quelle es im Titel oder über das Dokument selbst sagt oder die BaFin es in der Übernahmetabelle vermerkt. „Geltend“ heißt daher: keine Aufhebung bekannt. Verlinkt die Quelle ein Dokument nicht mehr, weist die Ansicht darauf hin.
- **Übernahme:** Die Erklärung der BaFin (`compliant`, `partially non-compliant`, `intend to comply`) wird im Wortlaut gespeichert und über die Nummer zugeordnet. Eine überarbeitete Leitlinie (`Rev1`) erbt die Erklärung zur alten nicht.
- **Sprache:** Bei der EIOPA geht die amtliche deutsche Datei vor, neue Leitlinien gibt es meist nur auf Englisch. Artikel von EU-Rechtsakten erkennt `citations.in_foreign_text` auch auf Englisch und Französisch.
- **PDF:** Den Text liest `pdftotext` (Paket `poppler-utils`). Ohne das Programm werden nur die Angaben der Seite gespeichert, der nächste Lauf mit Programm holt den Wortlaut nach. Tabellen, Fußnoten und Gliederung können abweichen, maßgeblich ist die verlinkte Datei.
- **Grenzen:** Die Suche der BaFin ist für automatische Abrufe gesperrt (`robots.txt`), daher zählen nur verlinkte Dokumente. Die EIOPA lehnt viele Abrufe mit Status 429 ab. Der Lauf bleibt ohne [eigene Einstellung](rechtsdatenbank-abrufe.md#abfragerate-einstellen) bei höchstens einem Abruf je Minute, wartet nach einer Ablehnung eine Minute und endet nach drei in Folge. Im abgebrochenen Probelauf kamen 7 Dokumente an, 4 davon mit Wortlaut. Die Sperre wird nicht umgangen. Fragen und Antworten der EIOPA, gemeinsame Leitlinien in der Übernahmetabelle und Verfügungen an einzelne Unternehmen fehlen.
- **Datenschutz:** Leitlinien, Empfehlungen und Stellungnahmen des EDSA sowie Beschlüsse und Orientierungshilfen der Datenschutzkonferenz gelten als „Verwaltungspraxis“, Kurzpapiere und Anwendungshinweise als „Orientierung“. Eine Pflicht, Abweichungen zu begründen, gibt es hier anders als bei der EIOPA nicht. Diese Stufen sind ein Vorschlag und fachlich zu bestätigen.
- **EDSA:** Eine erste Fassung nach beendeter Konsultation bleibt „Entwurf“, bis die endgültige erscheint. Leitlinien der früheren Artikel-29-Gruppe, etwa zu automatisierten Entscheidungen, holt der Lauf in der deutschen Fassung bei der Europäischen Kommission. Dateien unter Pfaden, die deren `robots.txt` sperrt, werden nicht abgerufen, das Dokument steht dann ohne Wortlaut da. Der Server bricht Übertragungen oft ab, der Lauf versucht es bis zu achtmal.
- **Datenschutzkonferenz:** Nennt die Liste keinen Tag, zählt der Stand im Dateinamen oder Dokument. Nennt sie nur den Monat, steht der Monatserste mit Hinweis. Papiere vor 2017 betreffen das Recht vor der DSGVO und fehlen.
- **Nutzung:** [BaFin](https://www.bafin.de/DE/service/nutzungsbedingungen/nutzungsbedingungen_node.html) und [EIOPA](https://www.eiopa.europa.eu/legal-notice_en) erlauben Speichern und Wiedergabe mit Quellenangabe. Amtliche Texte werden nicht verändert.

## Geprüfte Quellen

Stand 25. Dezember 2026. Angebunden ist nur, was automatische Abrufe und Speichern zulässt.

| Quelle | Prüfung | Ergebnis |
| --- | --- | --- |
| [Justiz Nordrhein-Westfalen](https://nrwesuche.justiz.nrw.de/) | Kostenfrei, die Art der Nutzung ist nach Angabe des Anbieters gleichgültig, keine `robots.txt` | Angebunden, höchstens 120 Abrufe je Minute |
| [EDSA](https://www.edpb.europa.eu/copyright_en) | Weiterverwendung mit Quellenangabe ohne Sinnänderung, `robots.txt` erlaubt die Dokumente | Angebunden |
| [Datenschutzkonferenz](https://www.datenschutzkonferenz-online.de/) | Keine Nutzungsbedingungen und keine `robots.txt`, amtliche Veröffentlichungen | Angebunden mit Quellenangabe |
| Bayern (gesetze-bayern.de) | Abruf erlaubt, Betreiber ist ein Verlag. Dessen Leitsätze sind geschützt, das Recht an der Datenbank ist ungeklärt | **Lücke.** Vor einer Anbindung den Betreiber fragen |
| Baden-Württemberg (landesrecht-bw.de) | `robots.txt` schließt allgemeine automatische Abrufe aus | **Lücke** |
| Übrige Länder | Nicht geprüft | **Lücke** |
| openlegaldata.io | Schließt automatische Abrufe der Schnittstelle aus, bietet Datenpakete an | Nicht genutzt |

Entscheidungen aus einem einzigen Land zeigen nicht die ganze Rechtsprechung. Andere Oberlandesgerichte können dieselbe Frage anders entscheiden.

## Eigene Einordnung

| Angabe | Auswahl |
| --- | --- |
| Übernahme | übernommen, teilweise, nicht, offen |
| Verhältnis zum Recht | gibt das Gesetz wieder, konkretisiert, geht darüber hinaus, widerspricht einem Urteil, offen |
| Haltung | umsetzen, begründet abweichen, beobachten, nicht anwendbar |
| Betroffenheit | Sparten, Produkte, Prozesse und Strukturen aus den Katalogen der Anwendung |

- Jedes Konto mit `internal` kann einen Entwurf mit Begründung speichern. „Umsetzen“ und „Begründet abweichen“ brauchen mindestens eine Betroffenheit.
- Die Freigabe benötigt zusätzlich die Rolle `legal` und gilt nur für den neuesten Entwurf zur neuesten Fassung. Eine zweite Person ist nicht vorgeschrieben.
- Änderungen sind neue Einträge. Frühere Einordnungen und Freigaben bleiben sichtbar und sind per Trigger unveränderlich.
- Auch eine freigegebene Einordnung trägt „Nicht juristisch geprüft“, solange keine juristisch qualifizierte Person benannt ist (Entscheidung E10b).
- **Erneut prüfen** ermittelt die Anwendung beim Lesen: neue Fassung, geänderte Erklärung der BaFin oder eine seitdem gespeicherte Entscheidung, die jünger als die Position ist und dieselbe Vorschrift nennt.

Auch ein neuer Wortlaut einer genannten Vorschrift verlangt eine erneute Prüfung der Einordnung.

## Interpretationen

Eine Interpretation ist eine eigene Aussage zu einer Vorschrift mit Begründung und 1 bis 20 Belegen. Sie entsteht auf der Seite der Vorschrift. Die Übersicht liegt unter `/intern#/legal/interpretationen`.

- **Leitsätze:** Die Vorschrift zeigt die amtlichen Leitsätze der Bundesgerichte und den Tenor des Gerichtshofs der EU, deren Absatz sie eindeutig nennt. Sie werden beim Lesen zusammengestellt. „Als Beleg übernehmen“ füllt das Formular.
- **Beleg:** Quelle (Aktenzeichen, ECLI, Nummer oder Kennung), Randnummer oder Abschnitt, wörtliches Zitat und Richtung: stützt, schränkt ein oder widerspricht. Mindestens ein Beleg muss stützen.
- **Prüfung:** Das Zitat muss in der neuesten Fassung der Quelle innerhalb eines Absatzes stehen, an der genannten Stelle, mit vollständigen Wörtern. Nur Leerraum darf abweichen. Auslassungen gelten nicht als wörtlich. Bei Aufsichtspositionen mit weniger als 25 nummerierten Absätzen zeigt die Webapp keine Randnummer, weil die Nummern dort Aufzählungen sind. Eine gescheiterte Prüfung speichert nichts.
- **Speicherung:** Ein Beleg nennt Fassung, Absatz, Zeichenbereich und Prüfsumme, nicht den Wortlaut. So löscht ein Rückruf auch das Zitat. Aussage und Begründung sind eigene Worte und bleiben.
- **Freigabe:** Freigeben und Ablehnen verlangt die Rolle `legal`, Ablehnen eine Begründung. Eine freigegebene Fassung gilt weiter, bis eine neuere freigegeben ist. Dieselbe Person darf vorschlagen und freigeben.
- **Kennzeichnung:** Auch Freigegebenes trägt „Nicht juristisch geprüft“ (Entscheidung E10b).

| Zustand | Bedeutung |
| --- | --- |
| Vorschlag | Belege geprüft, Freigabe offen |
| Freigegeben | Gilt als eigene Auffassung |
| Erneut zu prüfen | Seit der letzten Freigabe gibt es einen Anlass |
| Abgelöst | Eine neuere Fassung wurde freigegeben oder ersetzt den Vorschlag |
| Abgelehnt | Mit Begründung verworfen |

Anlässe sind ein neuer oder angekündigter Wortlaut, eine neue Entscheidung oder Aufsichtsposition zur Vorschrift, eine neue Fassung oder ein Rückruf eines Belegs und eine geänderte Erklärung der BaFin. Sie werden beim Lesen aus den gespeicherten Quellen ermittelt. „Unverändert bestätigen“ speichert eine neue Freigabe. Das ist gesperrt, wenn ein Zitat nicht mehr in der neuesten Fassung steht oder seit der Anzeige ein Anlass dazukam.

**Grenzen:** Das System prüft nur, ob das Zitat wörtlich dort steht. Ob es die Aussage trägt, beurteilt ein Mensch. Leitsätze ohne genannte Vorschrift erscheinen nicht. Auch eine Entscheidung, die eine Vorschrift nur am Rande nennt, ist ein Anlass. Die Übersicht leitet alle Zustände beim Aufruf ab. Ab einigen Tausend Interpretationen braucht sie einen gespeicherten Zustand, den der tägliche Lauf fortschreibt.

## Prüfaufträge

Ein Prüfauftrag stellt eine Frage zu einem Prozess und nennt die Vorschriften, an denen er zu messen ist. Er liegt unter `/intern#/legal/pruefungen`. Für alle Vorgänge, die einen Vertrag beenden oder eine Beendigung aufheben, zeigt die Seite zusätzlich Vorschriften und Stand. `POST /api/internal/legal/termination-reviews` legt fehlende und veraltete Aufträge gemeinsam an. Fehlt eine Vorschrift im Bestand, entsteht keiner. Ebenso entstehen dort Aufträge zu vorgeschlagenen Automatisierungen aus der Übersicht [Mitarbeiterbeteiligung](../kunden/mitarbeit-automatisierung.md).

| Prüfgegenstand | Herkunft |
| --- | --- |
| Vorgang | [Vorgangskatalog](../betrieb/vorgangskatalog.md) mit Auslöser, Fristen, Voraussetzungen, Folgen und Zuständen |
| Ablauf | [Datenbankspezifikation](../betrieb/prozess-datenbankspezifikation.md) mit Schritten, Regeln und Daten |
| Produktversion | Leistungen, Annahmeregeln, Fristen und verwendete Beitragsmerkmale, ohne Tarifwerte |
| Automatisierung | Vorschlag der [Mitarbeiterbeteiligung](../kunden/mitarbeit-automatisierung.md) mit heutigem Ablauf, Rest für Menschen und Voraussetzungen |
| Entwurf | Angedachter Prozess mit Zweck, Ablauf, Entscheidungen und Daten, als Fassungen in `legal.db` |

- **Bestehend oder angedacht:** Vorgänge und Abläufe tragen ihren Stand aus dem Katalog, Entwürfe gelten als geplant. Kundendaten gehören nicht dazu.
- **Auftrag:** Er hält den Gegenstand mit allen Prüfpunkten und den Wortlaut von 1 bis 20 Vorschriften fest. Vorschriften stehen im Klartext, etwa `§§ 28, 29 VVG; Art. 22 DSGVO`. Liegt der Prüfzeitpunkt in der Zukunft, gilt der dann anwendbare gespeicherte Wortlaut.
- **Befund:** Prüfpunkt oder ganzer Gegenstand, Ergebnis (erfüllt, Abweichung, unklar, nicht anwendbar), Aussage, Begründung, Zitate, Interpretationen, offene Frage und Klärungsbedarf.
- **Prüfung beim Speichern:** Zitate müssen wörtlich in einer Vorschrift des Auftrags stehen. „Erfüllt“ und „Abweichung“ brauchen mindestens eines, „unklar“ eine offene Frage. Bei geplanten Gegenständen nennen Abweichung und unklar, was vor der Umsetzung zu klären ist.
- **Freigabe:** Zustände, Freigabe, Bestätigung und Zurückweisung folgen den Regeln der [Interpretationen](#interpretationen). Am geprüften Prozess ändert sich dadurch nichts.

| Anlass | Wirkung auf einen freigegebenen Befund |
| --- | --- |
| Gegenstand geändert, umgesetzt oder entfallen | Erneut zu prüfen, nur mit neuem Auftrag |
| Neuer Wortlaut, Zitat unverändert enthalten | Erneut zu prüfen, Bestätigung möglich |
| Neuer Wortlaut ohne das Zitat | Erneut zu prüfen, nur mit neuem Auftrag |
| Interpretation erneut zu prüfen | Erneut zu prüfen, bis die Interpretation bestätigt ist. Danach gilt der Befund wieder |
| Interpretation abgelöst oder abgelehnt | Erneut zu prüfen, Überarbeitung nötig |
| Neue Entscheidung zu einer Vorschrift ohne zugehörige Interpretation | Erneut zu prüfen, Bestätigung möglich |

**Schnittstelle für den Agenten** (`pruefauftrag-v1`): `legal_store.review_package()` liefert Gegenstand, Vorschriften, offene Interpretationen, bis zu zehn Leitsätze je Vorschrift, Regeln und mögliche Ergebnisse. `legal_store.propose_finding()` nimmt den Befund mit `Author(name, "agent", Modell, Regelversion)` an. Es gelten dieselben Prüfungen wie für Menschen. Über HTTP schlagen nur Personen vor. Der [KI-Agent](../ki/ki-agent.md) nutzt diese Schnittstelle. Eine Änderung des Aufbaus braucht eine neue Kennung.

**Grenzen:** Das Programm vergleicht Texte, die fachliche Bewertung kommt von Menschen. Ein Entwurf, der umgesetzt wird, ist nicht mit dem neuen Vorgang verknüpft und braucht einen neuen Auftrag. Reine Änderungen von Tarifwerten öffnen keinen Befund. Die Übersicht leitet alle Zustände beim Aufruf ab. Ab einigen Tausend Befunden braucht sie einen gespeicherten Zustand und Seiten.

## Fassungen und Zeit

Welche Fassung heute gilt, richtet sich nach dem deutschen Kalendertag (`clock.today()`, in der Webapp `dayOf()`). Zeitstempel bleiben UTC.

- **Gültigkeit:** Bei der EU gilt das Datum der konsolidierten Fassung. Für Rechtsakte, die noch nie geändert wurden, gibt es keine. `original_from` im Register nennt dann das Inkrafttreten der Fassung im Amtsblatt. Sie gilt, bis eine Änderung konsolidiert ist. Gespeichert werden die heute geltende und alle veröffentlichten künftigen Fassungen. Einzelne Vorschriften können später anzuwenden sein, etwa bei DORA und der KI-Verordnung.
- **Deutsche Gesetze:** Der Anbieter führt nur die geltende Fassung ohne Datum. `valid_from` ist deshalb der Tag des ersten Abrufs (`valid_from_basis = observed`). Was davor galt, ist nicht belegt.
- **Kenntnisstand:** `recorded_at` hält fest, seit wann eine Fassung bekannt ist. Berichtigt der Anbieter eine Fassung, kommt eine neue mit gleicher Gültigkeit hinzu. Die alte heißt „Berichtigt“.
- Gespeicherte Fassungen und Abrufe sind per Trigger unveränderlich.

Erwägungsgründe, Fußnoten der EU-Texte und Bilder fehlen. Formeln stehen als „[Abbildung in der Quelle]“, das betrifft vor allem die delegierte Verordnung zu Solvency II.

## Aufbau

| Baustein | Aufgabe |
| --- | --- |
| `modules/law_compliance_reporting/legal/register.py` | Anbieter, Rechtsakte, Verbindlichkeit |
| `modules/law_compliance_reporting/legal/formats.py` | Zerlegung der Formate. Unbekannter Aufbau führt zu einem Fehler statt zu unvollständigem Text |
| `modules/law_compliance_reporting/legal/repository.py` | SQL und Auswertung der Fassungen |
| `database/legal_store.py` | Datei `data/legal.db`, Schema, Transaktionen |
| `modules/law_compliance_reporting/legal/decisions.py` | Zerlegung von Entscheidungen in Abschnitte und Randnummern |
| `modules/law_compliance_reporting/legal/citations.py` | Erkennung und Zuordnung zitierter Vorschriften |
| `modules/law_compliance_reporting/legal/decision_repository.py` | SQL für Entscheidungen, Zitate und Rückrufe |
| `modules/law_compliance_reporting/legal/positions.py` | Dokumentarten, Zerlegung von Seiten, PDF-Text und Übernahmetabelle |
| `modules/law_compliance_reporting/legal/position_repository.py` | SQL für Aufsichtspositionen, Status und Anlässe zur erneuten Prüfung |
| `modules/law_compliance_reporting/legal/classifications.py` | Eigene Einordnung: Auswahl, Prüfung, Historie, Freigabe |
| `jobs/legal_web.py` | Netzabruf, erlaubte Anbieter, Abrufgrenze |
| `jobs/legal_import.py` | Abruf der Rechtsakte |
| `jobs/legal_decisions.py` | Abruf der Entscheidungen, Änderungen und Rückrufe |
| `modules/law_compliance_reporting/legal/interpretations.py` | Interpretationen: Belegprüfung, Zustände, Anlässe, Freigabe, Leitsätze |
| `modules/law_compliance_reporting/legal/reviews.py` | Prüfaufträge, Entwürfe, Befunde und Schnittstelle für den Agenten |
| `modules/law_compliance_reporting/legal/opinions.py` | [Gutachten](automatisierungsgutachten.md): Textprüfung, Belege, Fassungen, Zustände, Freigabe |
| `processes/opinions/`, `jobs/legal_opinions.py` | Zuschnitt und Texte der Gutachten, Übernahme in die Datenbank |
| `processes/review_subjects.py` | Prüfgegenstände aus Vorgangskatalog, Abläufen und Produkten |
| `modules/law_compliance_reporting/legal/updates.py` | Abrufe, Fälligkeit, Stand, Ausfälle und Änderungsliste |
| `jobs/legal_daily.py` | Tägliche Aktualisierung aller Quellen |
| `jobs/locks.py` | Sperren je Anbieter und für den KI-Agenten |
| `jobs/legal_run.py` | Gemeinsamer Lauf mit Abrufgrenze, Ablehnungen und Protokoll |
| `jobs/legal_positions.py`, `jobs/legal_pdf.py` | Abruf der Aufsichtspositionen, Text aus PDF |
| `webapp/internal-workspace/legal.mjs`, `legal-decisions.mjs`, `legal-positions.mjs`, `legal-interpretations.mjs`, `legal-reviews.mjs`, `legal-updates.mjs` | Ansicht **Rechtsdatenbank** unter `/intern` |

Ändert sich die Zerlegung, ist `formats.VERSION`, `decisions.VERSION` oder `positions.VERSION` zu erhöhen. Dann wird auch eine unveränderte Quelle neu gelesen. Ergibt sich dabei ein anderer Text, entsteht eine neue Fassung.

| Tabelle | Inhalt |
| --- | --- |
| `legal_acts` | Rechtsakt mit Quelle und Kennung |
| `legal_act_versions` | Fassung mit Titel, Stand, Gültigkeit, Prüfsumme, Adresse |
| `legal_provision_versions` | Wortlaut einer Vorschrift, je Inhalt einmal |
| `legal_act_version_provisions` | Reihenfolge der Vorschriften einer Fassung |
| `legal_fetches` | Jeder Abruf mit Ergebnis `new`, `unchanged` oder `failed` |
| `legal_decisions` | Entscheidung mit Quelle und Stand des letzten Abrufs |
| `legal_decision_versions` | Fassung mit Gericht, Datum, Aktenzeichen, ECLI und Prüfsumme |
| `legal_decision_passages` | Text je Abschnitt und Randnummer |
| `legal_decision_norms` | Normangaben der Quelle, unverändert |
| `legal_citation_runs`, `legal_citations` | Auswertung je Regelversion mit zugeordneten Vorschriften |
| `legal_decision_withdrawals` | Rückrufe |
| `legal_runs` | Jeder Lauf je Abruf (`source`), mit Ergebnis `complete`, `partial` oder `failed`, Anzahlen, offenen Dokumenten und Regelversion. Rechtsakte erst seit Teil 4, einzelne Abrufe in `legal_fetches` |
| `legal_run_orders`, `legal_run_order_feeds`, `legal_run_order_results` | In der Webapp gestartete Abrufe mit Person, Quellen und zugehörigem Lauf |
| `legal_positions` | Aufsichtsposition mit Quelle, Stand des letzten Abrufs und letztem Auffinden |
| `legal_position_versions`, `legal_position_passages` | Fassung mit Art, Nummer, Status, Daten, Sprache und Adresse, dazu der Wortlaut |
| `legal_position_citation_runs`, `legal_position_citations` | Genannte Vorschriften je Regelversion |
| `legal_adoptions` | Erklärungen der BaFin zu Leitlinien, je Änderung eine Zeile |
| `legal_classifications`, `legal_classification_scopes`, `legal_classification_releases` | Eigene Einordnung, Betroffenheit und Freigabe |
| `legal_interpretations`, `legal_interpretation_versions` | Interpretation je Vorschrift und ihre Fassungen |
| `legal_interpretation_evidence`, `legal_interpretation_decisions` | Belegstellen mit Richtung, Freigaben, Bestätigungen und Ablehnungen |
| `legal_review_subjects` | Festgehaltene Prüfgegenstände und alle Fassungen der Entwürfe |
| `legal_reviews`, `legal_review_provisions` | Prüfauftrag und Wortlaut seiner Vorschriften |
| `legal_opinion_versions`, `legal_opinion_ratings`, `legal_opinion_sources`, `legal_opinion_decisions` | Fassungen der [Gutachten](automatisierungsgutachten.md#speicherung), Stufe je Vorgang, Belegstellen, Freigaben und Ablehnungen |
| `legal_agent_orders`, `legal_agent_runs`, `legal_agent_answers`, `legal_agent_results`, `legal_model_checks` | Aufträge, Protokoll und Messungen des [KI-Agenten](../ki/ki-agent.md#aufbau) |
| `legal_prediction_*` | Fallsammlungen und Läufe der [Urteilsvorhersage](../ki/ki-agent.md#urteilsvorhersage) |
| `legal_findings`, `legal_finding_versions` | Befund und seine Fassungen mit Urheber, bei einem Agenten mit Modell und Regelversion |
| `legal_finding_provisions`, `legal_finding_interpretations`, `legal_finding_decisions` | Zitatstellen, genutzte Interpretationen mit damaligem Zustand, Freigaben und Zurückweisungen |

## Schnittstelle

Für die Rolle `internal`:

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| GET | `/api/internal/legal/acts` | Alle Rechtsakte mit Stand, letztem Abruf und Quellen |
| GET | `/api/internal/legal/acts/{id}` | Fassungen und Vorschriften. `on` wählt den Tag, `known` den Kenntnisstand mit Zeitzone |
| GET | `/api/internal/legal/acts/{id}/provisions/{key}` | Alle Wortlaute einer Vorschrift, etwa `vvg` und `p28` oder `dsgvo` und `art22` |
| GET | `/api/internal/legal/acts/{id}/provisions/{key}/decisions` | Entscheidungen zu einer Vorschrift, angegebene vor zitierten, unklare zuletzt. `page` blättert |
| GET | `/api/internal/legal/acts/{id}/provisions/{key}/interpretations` | Interpretationen mit Zustand, Belegen und Anlässen, dazu Leitsätze mit `page` |
| POST | `/api/internal/legal/acts/{id}/provisions/{key}/interpretations` | Vorschlag speichern: `statement`, `reasoning`, `evidence`, `replaces` (neueste Fassung oder `null`) |
| GET | `/api/internal/legal/interpretations` | Übersicht mit Zahl je Zustand, Filter `state` |
| POST | `/api/internal/legal/interpretations/{nr}/release` | Freigeben oder bestätigen, mit den angezeigten Anlässen in `reasons` und der Rolle `legal` |
| POST | `/api/internal/legal/interpretations/{nr}/reject` | Ablehnen mit `reason` und der Rolle `legal` |
| GET | `/api/internal/legal/reviews` | Prüfaufträge mit Zahl der Befunde, Prüfgegenstände und Entwürfe |
| POST | `/api/internal/legal/reviews` | Auftrag anlegen: `kind`, `code`, `question`, `provisions`, `on_date` |
| GET | `/api/internal/legal/reviews/{nr}` | Unterlagen des Auftrags und alle Befunde |
| POST | `/api/internal/legal/reviews/{nr}/findings` | Befund als Entwurf speichern |
| POST | `/api/internal/legal/findings/{nr}/release` | Freigeben oder bestätigen, mit `reasons` und der Rolle `legal` |
| POST | `/api/internal/legal/findings/{nr}/reject` | Zurückweisen mit `reason` und der Rolle `legal` |
| POST | `/api/internal/legal/drafts` | Fassung eines angedachten Prozesses speichern |
| GET | `/api/internal/legal/opinions`, `…/opinions/{kennung}` | [Gutachten](automatisierungsgutachten.md) mit Stufen, Stand und Hindernissen, einzeln mit allen Fassungen und Belegen |
| POST | `/api/internal/legal/opinion-versions/{nr}/release` und `/reject` | Freigeben oder bestätigen mit `reasons`, ablehnen mit `reason`, jeweils mit der Rolle `legal` |
| GET | `/api/technical/opinions` | Stufe, Stand und Kurzantwort je Gutachten, für die Rolle `technical` |
| GET, POST | `/api/internal/legal/agent`, `…/reviews/{nr}/agent`, `…/provisions/{key}/agent` | Zustand und Aufträge des [KI-Agenten](../ki/ki-agent.md#aufbau) |
| GET | `/api/internal/legal/updates` | Stand je Abruf mit Ausfällen, Änderungen je Tag und die letzten Aufträge |
| POST | `/api/internal/legal/updates` | Abrufe starten: `feeds`, mit der Rolle `legal` |
| POST | `/api/internal/legal/automation-reviews` | Fehlende Prüfaufträge zu [Automatisierungen](../kunden/mitarbeit-automatisierung.md) anlegen |
| GET | `/api/internal/legal/changes` | Neue, geänderte und zurückgezogene Dokumente, mit `source`, `change`, `day` und `page` |
| GET | `/api/internal/legal/decisions` | Suche mit `q` in Aktenzeichen, ECLI, Titel und Leitsatz, dazu `court` und `page` |
| GET | `/api/internal/legal/decisions/{id}` | Entscheidung mit Randnummern und genannten Vorschriften |
| GET | `/api/internal/legal/acts/{id}/provisions/{key}/positions` | Aufsichtspositionen zu einer Vorschrift |
| GET | `/api/internal/legal/positions` | Suche mit `q`, `source`, `kind`, `state`, `stance` und `page` |
| GET | `/api/internal/legal/positions/{id}` | Position mit Wortlaut, Erklärung der BaFin, Einordnungen und Auswahl für das Formular |
| GET | `/api/internal/legal/adoptions` | Übernahme der EIOPA-Leitlinien durch die BaFin |
| POST | `/api/internal/legal/positions/{id}/classifications` | Einordnung als Entwurf speichern |
| POST | `/api/internal/legal/positions/{id}/classifications/{nr}/release` | Entwurf freigeben, zusätzlich mit der Rolle `legal` |

## Entscheidung und Zielsystem

Die Rechtsdaten liegen getrennt vom Vertragsbestand, weil sie keine Kundendaten enthalten und andere Laufzeiten haben. SQLite reicht lokal aus.

- **Ziel:** eigenes Schema in PostgreSQL.
- **Auslöser:** Umzug des Vertragsbestands nach PostgreSQL, mehrere Server oder eine Volltextsuche, die SQLite messbar nicht mehr schafft.
- **Betroffen:** `legal_store.py`, `legal/repository.py`, `legal/decision_repository.py`, `legal/position_repository.py`, `legal/classifications.py`, `legal/interpretations.py`, `legal/reviews.py`, `legal/updates.py` und der Datenbank-Explorer. Abruf, Zerlegung und API bleiben.
- **Migration:** Tabellen mit Kennungen und Zeitstempeln unverändert übernehmen, Prüfsummen neu berechnen und vergleichen.
- **Abnahme:** `tests/test_rechtsdatenbank.py`, `tests/test_entscheidungen.py`, `tests/test_aufsicht.py`, `tests/test_interpretationen.py`, `tests/test_pruefauftraege.py` und `tests/test_rechtsaktualisierung.py` laufen gegen das Zielsystem, Zahl und Prüfsummen der Fassungen stimmen überein.
