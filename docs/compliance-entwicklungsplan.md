# Entwicklungsplan für Law, Compliance & Reporting

## Ziel und Umfang

Das Modul soll relevante Rechtsnormen, Gerichtsentscheidungen und aufsichtsrechtliche Veröffentlichungen in einer historisierten Rechtsquellendatenbank bereitstellen. Ein zu entwickelnder KI-Agent soll Unternehmensprozesse anhand dieser Quellen prüfen und nachvollziehbare Befunde sowie Berichtsentwürfe erstellen. Fachlich Verantwortliche prüfen und genehmigen die Ergebnisse. Der aktuelle Stand enthält nur die beispielhafte Prüfung der Prozessdokumentation.

Als Startannahme dienen deutsches Versicherungsrecht und einschlägiges EU-Recht. Rechtsräume, Geschäftstätigkeit, zuständige Aufsicht und verbindliche Berichtsformate müssen fachlich bestätigt werden. Die Quellenliste ist ein Ausgangspunkt und erhebt keinen Anspruch auf Vollständigkeit.

## Quellen und Abdeckung

| Quellenart | Kandidaten | Geplante Erfassung |
| --- | --- | --- |
| Bundesrecht | [Gesetze im Internet](https://www.gesetze-im-internet.de/hinweise.html) | XML und Inhaltsverzeichnis für freigegebene Normen, etwa VVG, VAG und BGB |
| Verkündungen | [Bundesgesetzblatt](https://www.recht.bund.de/) | Verkündungsstand und Inkrafttreten ergänzen, Änderungen mit konsolidierten Texten abgleichen |
| Deutsche Rechtsprechung | [Rechtsprechung im Internet](https://www.rechtsprechung-im-internet.de/), [BGH](https://www.bundesgerichtshof.de/), bei Bedarf Landesjustizportale | Veröffentlichte Entscheidungen und Fundstellen erfassen, Abdeckung und Nutzungsbedingungen je Quelle prüfen |
| EU-Recht und Rechtsprechung | [EUR-Lex](https://eur-lex.europa.eu/content/help/data-reuse/webservice.html), [Curia](https://curia.europa.eu/de/content/juris/contenu.htm) | Rechtsakte und Entscheidungen über dokumentierte Zugänge beziehen, CELEX und ECLI soweit vorhanden übernehmen |
| Aufsicht | [BaFin](https://bafin.de/DE/unternehmen-maerkte/recht-regelungen/verwaltungspraxis/rundschreiben/rundschreiben_node.html) | Rundschreiben und weitere relevante Veröffentlichungen erfassen und als Aufsichtspraxis kennzeichnen |

Die juristische Redaktion legt Quellen, Suchprofile und Prioritäten fest. Für jede Quelle sind Nutzungsrechte, verfügbare Schnittstellen, Abrufgrenzen und erkennbare Lücken zu dokumentieren. Eine frei erreichbare Veröffentlichung ist keine Zusage vollständiger oder automatisiert nutzbarer Daten. Kostenpflichtige Datenbanken werden erst nach fachlicher und wirtschaftlicher Entscheidung angebunden.

## Datenmodell und Aktualisierung

- Quellenregister mit Herausgeber, Quellenart, Rechtsraum, Abrufverfahren, Abdeckungsbereich, Nutzungsbedingungen und letztem erfolgreichen Abruf.
- Dokumente und Fassungen mit stabiler Kennung, Fundstelle, Titel, Originaladresse, Veröffentlichungsdatum, Abrufzeit, Text, Inhaltsprüfsumme und Herkunft.
- Normabschnitte mit Paragraph, Absatz und Satz sowie fachlicher Gültigkeit. Technische Gültigkeit bildet den jeweiligen Kenntnisstand ab. Offene Enden und spätere Korrekturen bleiben abfragbar.
- Entscheidungen mit Gericht, Datum, Aktenzeichen, ECLI soweit vorhanden, Entscheidungsart, Bezug zu Normen und bekannten Folgeentscheidungen. Die Einordnung von Rechtskraft und Bedeutung erfolgt nur mit belegbarer Grundlage.
- Beziehungen zwischen Fassungen, Normen, Entscheidungen, internen Kontrollen und Prozessversionen. Unsichere Zuordnungen gehen zur Redaktion.
- Abrufdienste je Quelle prüfen regelmäßig auf Änderungen. Als Startwert ist ein täglicher Lauf vorgesehen. Frequenz und Aktualitätsziele werden je Quelle festgelegt. Prüfsummen verhindern doppelte Fassungen. Fehler werden erneut versucht und bei anhaltender Störung gemeldet. Letzter erfolgreicher Stand und Lücken bleiben sichtbar.
- Neue oder geänderte Quellen lösen einen Vergleich aus. Fachlich relevante Änderungen gehen zur Prüfung. Freigegebene Fassungen werden für Bewertungen bereitgestellt. Bereits erstellte Bewertungen behalten ihre Quellenstände.

## KI-Agent und Prüfung

1. Einen versionierten Prozess mit Zweck, Rollen, Eingaben, Entscheidungen, Nachweisen, Rechtsraum und Prüfzeitpunkt übernehmen. Fehlende Angaben abfragen.
2. Passende Normfassungen, Entscheidungen und Aufsichtshinweise anhand von Rechtsraum, Zeitraum und Prozessbezug suchen. Fundstellen und Textstellen gemeinsam mit dem Prozesskontext bereitstellen.
3. Je Prüfpunkt einen begründeten Vorschlag mit Zitaten, Quellenfassung und Unsicherheiten erzeugen. Mögliche Ergebnisse sind erfüllt, Abweichung, unklar und nicht anwendbar.
4. Aussagen mit den zitierten Textstellen abgleichen. Fehlende Quellen, widersprüchliche Rechtsprechung und unvollständige Prozessangaben zur fachlichen Prüfung vorlegen. Der Agent trifft keine verbindliche rechtliche Freigabe.
5. Fachprüfer können Befunde bestätigen, korrigieren oder zurückweisen. Entscheidung, Begründung, Bearbeitungszeit, Modell- und Regelversion sowie verwendete Quellen werden historisiert.
6. Bei geänderten Quellen betroffene Prozesse und frühere Bewertungen ermitteln und eine erneute Prüfung anstoßen. Keine eigenständige Änderung von Unternehmensprozessen.

Prozessdaten sollen nur im erforderlichen Umfang bereitgestellt werden. Ob und welche Daten ein externer Modelldienst verarbeiten darf, ist vor dessen Einsatz fachlich zu entscheiden. Modell und Suchverfahren bleiben austauschbar. Ein lokaler Testbetrieb soll ohne kostenpflichtigen Modelldienst möglich sein.

## Reporting und Oberfläche

Die Webapp soll Quellenbestand, Aktualität, offene Änderungen, Prüfaufträge und Befunde anzeigen. Berichte enthalten Zeitraum, Rechtsraum, zuständige Aufsicht, Prozessversionen, Quellenstand, offene Punkte und Freigabestatus. Verbindliche Meldeformate werden je Behörde separat spezifiziert. Eine Übermittlung erfolgt erst nach fachlicher Freigabe und gesonderter Umsetzung.

## Umsetzung und Abnahme

| Phase | Ergebnis und Abnahme |
| --- | --- |
| 1. Fachlicher Umfang | Rechtsräume, Prozessarten, Quellenauswahl, Verantwortliche und Aktualitätsziele bestätigen. |
| 2. Quellenbestand | Einen Normenimport und einen Entscheidungsimport prototypisch umsetzen. Wiederholte Importe erzeugen keine Duplikate. Fassungen und Fundstellen sind abrufbar. |
| 3. Laufende Aktualisierung | Geplante Abrufe, Änderungsvergleich, Fehleranzeige und Wiederanlauf testen. Ausfälle und verspätete Quellenstände sind sichtbar. |
| 4. Prüfagent | Einen ausgewählten Prozess mit kuratierten Prüffällen bewerten. Zitate müssen auf gespeicherte Fassungen verweisen. Unklare Fälle werden zur Prüfung vorgelegt. |
| 5. Freigabe und Reporting | Prüferentscheidungen und Berichtsentwürfe historisieren. Ergebnisse aus einem früheren Kenntnisstand reproduzieren. |
| 6. Ausbau | Weitere Quellen und Prozesse anhand gemessener Abdeckung, Aktualität, Qualität, Laufzeit und Kosten aufnehmen. |

Die lokale Entwicklung kann mit SQLite, einem geplanten Abrufprozess und einer austauschbaren Suchschnittstelle beginnen. Für wachsende Datenmengen ist PostgreSQL als Zielkandidat vorgesehen. Vor dem Wechsel werden Datenmigration, Wiederholbarkeit, Intervallabfragen und Ergebnisgleichheit anhand derselben Testfälle geprüft. Eine zusätzliche Suchinfrastruktur wird erst bei gemessenem Bedarf entschieden.

## Offene Entscheidungen

- Welche Rechtsräume, Sparten und Prozesse werden zuerst abgedeckt?
- Wer verantwortet Quellenfreigaben, fachliche Prüfungen und Berichte?
- Welche Aktualität, Abdeckung und Antwortzeiten werden benötigt?
- Welche Behörden und Berichtsformate sind relevant?
- Welche Kosten und Betriebsformen für Rechtsdaten und KI sind zulässig?
