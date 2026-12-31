# Entwicklungsplan für Law, Compliance & Reporting

## Ziel und Umfang

Das Modul soll relevante Rechtsnormen, Gerichtsentscheidungen und aufsichtsrechtliche Veröffentlichungen in einer historisierten Rechtsquellendatenbank bereitstellen. Ein zu entwickelnder KI-Agent soll Unternehmensprozesse anhand dieser Quellen prüfen und nachvollziehbare Befunde sowie Berichtsentwürfe erstellen. Fachlich Verantwortliche prüfen und genehmigen die Ergebnisse. Umgesetzt sind der Abruf von Gesetzen und EU-Rechtsakten und eine beispielhafte Prüfung der Prozessdokumentation.

**Stand 24. Dezember 2026: freigegeben. Teil 1 bis 9 sind umgesetzt (Stand 25. Dezember 2026).** Der Stand der Umsetzung steht unter [Rechtsdatenbank](../recht/rechtsdatenbank.md). Umfang sind deutsches und europäisches Recht sowie Positionen der Aufsicht, etwa von BaFin und EIOPA (Vorgabe vom 24. Dezember 2026). Dazu gehören ausdrücklich KI-Recht wie die KI-Verordnung und Datenschutzrecht wie die DSGVO mit den zugehörigen Urteilen (Vorgabe vom 25. Dezember 2026). Den Anfang macht, was für die Privathaftpflicht und den Betrieb eines Versicherers wichtig ist. Die Quellenliste erhebt keinen Anspruch auf Vollständigkeit. Ergebnisse sind keine Rechtsberatung.

## Getrennte Ebenen

| Ebene | Inhalt | Wer schreibt |
| --- | --- | --- |
| Quelle | Gesetze, EU-Rechtsakte, Entscheidungen und Aufsichtspositionen im amtlichen Wortlaut. Nur ein Rückruf durch die Quelle entfernt Text | Nur der Abruf |
| Einordnung | Verbindlichkeit und eigene Haltung zu einer Quelle, getrennt vom Wortlaut | Regel nach Dokumentart, danach Menschen, später Vorschläge der KI |
| Interpretation | Aussage zu einer Norm, belegt mit Textstellen aus Entscheidungen oder Aufsichtspositionen | Abruf (amtliche Leitsätze), Menschen, später KI |
| Bewertung | Befund zu einem Prozess oder einer Struktur, gestützt auf Normen und Interpretationen | Menschen, später KI-Agent |

Jede Ebene verweist auf die genaue Fassung der darunterliegenden. So bleibt erkennbar, was Gesetz ist, was ein Gericht gesagt hat und was abgeleitet wurde.

## Quellen und Abdeckung

Zugänge am 24. Dezember 2026 geprüft, soweit angegeben.

| Quelle | Zugang | Ergebnis |
| --- | --- | --- |
| Bundesrecht: [Gesetze im Internet](https://www.gesetze-im-internet.de/hinweise.html) | Geprüft. XML je Gesetz, Verzeichnis `gii-toc.xml`, Abruf durch `robots.txt` erlaubt, `ETag` und `Last-Modified` zeigen Änderungen | **Start.** Enthält nur die geltende konsolidierte, nicht amtliche Fassung. Frühere Fassungen entstehen erst durch eigene Abrufe |
| Verkündungen: [Aktualitätendienst](https://www.gesetze-im-internet.de/aktuDienst.html) | Geprüft. RSS mit neuen Einträgen im Bundesgesetzblatt | Noch nicht angebunden. Hinweis auf kommende Änderungen |
| Bundesgerichte: [Rechtsinformationen des Bundes](https://docs.rechtsinformationen.bund.de/) | Geprüft. Offizielle Schnittstelle mit Suche, Volltext und Änderungsprotokoll je Zeitraum, etwa 600 Anfragen je Minute. Die `robots.txt` des Testportals schließt Crawler aus, die Dokumentation der Schnittstelle erlaubt Anwendungen und beschreibt den täglichen Abgleich | **Start.** Testbetrieb: Bestand unvollständig, Schnittstelle kann sich ändern, Lizenz wird erst bis 2028 festgelegt |
| Bundesgerichte: [Rechtsprechung im Internet](https://www.rechtsprechung-im-internet.de/) | Geprüft. `robots.txt` schließt allgemeine automatische Abrufe aus | Kein automatischer Abruf, nur Verweise |
| EU-Recht: [Amt für Veröffentlichungen](https://publications.europa.eu/webapi/rdf/sparql) (Datenbestand von EUR-Lex) | Geprüft. Offener Abfragedienst, Texte über die CELEX-Nummer auf Deutsch, `ETag`. Frühere und bereits beschlossene künftige konsolidierte Fassungen sind abrufbar. Der Rechtshinweis erlaubt die Weiterverwendung | **Start** |
| EuGH und EuG: gleicher Zugang | Geprüft. Der Dienst nennt zu einem Rechtsakt die Entscheidungen, die ihn auslegen | **Start** |
| [BaFin](https://www.bafin.de/DE/service/rss/rss_node.html) | Geprüft. Eigene RSS-Feeds für Rundschreiben, Aufsicht und Maßnahmen. [Speichern und Weitergabe](https://www.bafin.de/DE/service/nutzungsbedingungen/nutzungsbedingungen_node.html) mit Quellenangabe erlaubt, amtliche Werke dürfen nicht verändert werden, Inhalte Dritter ausgenommen | **Start** |
| [EIOPA](https://www.eiopa.europa.eu/legal-notice_en) | Geprüft. Wiedergabe mit Quellenangabe erlaubt, Bearbeitungen brauchen bei Veröffentlichung einen Hinweis. Die Seitenübersicht nennt alle Dokumente mit Änderungsdatum. Der Anbieter lehnt viele automatische Abrufe ab, die Q&A sind nicht abrufbar | **Start**, Bestand wächst über mehrere Läufe |
| Oberlandes- und Landgerichte: [Justiz Nordrhein-Westfalen](https://nrwesuche.justiz.nrw.de/) | Geprüft. Freie Nutzung, Suche nach Begriff und Gerichtsart | **Teil 8** |
| Oberlandes- und Landgerichte anderer Länder | Bayern und Baden-Württemberg geprüft und nicht angebunden, die übrigen nicht geprüft. Gründe unter [Geprüfte Quellen](../recht/rechtsdatenbank.md#geprüfte-quellen) | **Bekannte Lücke** |
| Datenschutz: [EDSA](https://www.edpb.europa.eu/) und [Datenschutzkonferenz](https://www.datenschutzkonferenz-online.de/) | Geprüft | **Teil 8** |
| Kommentare und Verlagsdatenbanken | Urheberrechtlich geschützt | Nur mit Lizenz |

Gesetze, Entscheidungen und amtlich verfasste Leitsätze sind nach [§ 5 UrhG](https://www.gesetze-im-internet.de/urhg/__5.html) nicht geschützt. Leitsätze von Verlagen sind es.

Vorgeschlagener Anfangsbestand:

- **Deutschland:** VVG, VVG-InfoV, VAG, VersVermV, VersStG, BDSG, TDDDG, KI-MIG, VSBG und ausgewählte Teile von BGB und ZPO
- **EU:** Solvency II mit delegierter Verordnung, Vertriebsrichtlinie (IDD), Klauselrichtlinie, DSGVO, ePrivacy-Richtlinie, DORA, KI-Verordnung
- **Urteile:** Entscheidungen, die eine beobachtete Norm nennen, vor allem IV. Zivilsenat des BGH und EuGH
- **Aufsicht:** Rundschreiben und Auslegungsentscheidungen der BaFin für Versicherer, Leitlinien, Stellungnahmen und Q&A der EIOPA

Texte bleiben in der abgerufenen Sprache. Liegt eine Position nur auf Englisch vor, wird eine Übersetzung als eigene, nicht amtliche Fassung gekennzeichnet.

Die juristische Redaktion legt Quellen, Suchprofile und Prioritäten fest. Für jede Quelle sind Nutzungsrechte, verfügbare Schnittstellen, Abrufgrenzen und erkennbare Lücken zu dokumentieren. Eine frei erreichbare Veröffentlichung ist keine Zusage vollständiger oder automatisiert nutzbarer Daten. Kostenpflichtige Datenbanken werden erst nach fachlicher und wirtschaftlicher Entscheidung angebunden.

## Einordnung

Jede Quelle erhält zuerst eine **Verbindlichkeit** nach ihrer Art. Die Stufen sind ein Vorschlag und vor der Nutzung juristisch zu bestätigen.

| Stufe | Beispiele | Bedeutung |
| --- | --- | --- |
| Unmittelbar geltend | Gesetz, Rechtsverordnung, EU-Verordnung, technische Standards als EU-Verordnung | Anforderung |
| Umzusetzen | EU-Richtlinie | Richtet sich an den Staat. Maßgeblich ist das deutsche Umsetzungsgesetz, die Richtlinie hilft bei der Auslegung |
| Gerichtliche Auslegung | EuGH, BVerfG, BGH | Gewicht nach Gericht und Verfahren, nicht nach Stufe allein |
| Einhalten oder begründen | EIOPA-Leitlinien und Empfehlungen nach Art. 16 der Verordnung (EU) Nr. 1094/2010 | Aufsicht und Unternehmen sollen alle Anstrengungen unternehmen, ihnen nachzukommen |
| Verwaltungspraxis | Rundschreiben und Auslegungsentscheidungen der BaFin | Zeigt, wie die Aufsicht Recht anwendet. Gerichte können anders entscheiden |
| Orientierung | Q&A, Stellungnahmen, Merkblätter, Konsultationen, Reden | Hinweis. Entwürfe werden gesondert gekennzeichnet |

Verfügungen an einzelne Unternehmen oder die Allgemeinheit werden im Einzelfall eingeordnet, weil sie für ihre Adressaten bindend sein können.

Für Aufsichtspositionen folgt eine **eigene Einordnung** mit Begründung, Person, Datum und Historie:

- **Übernahme:** Hat die BaFin eine EIOPA-Leitlinie übernommen, teilweise übernommen oder nicht? Die BaFin veröffentlicht [nicht übernommene Leitlinien](https://www.bafin.de/EN/RechtRegelungen/Leitlinien_und_Q_and_A_der_ESAs/Nicht_uebernommene_Leitlinien/nicht_uebernommene_leitlinien_node_en.html).
- **Verhältnis zum Recht:** gibt das Gesetz wieder, konkretisiert es, geht darüber hinaus oder widerspricht einem Urteil
- **Betroffenheit:** Sparten, Produkte, Prozesse und Strukturen
- **Haltung:** umsetzen, begründet abweichen, beobachten oder nicht anwendbar

Weicht ein Prozess nur von einer Aufsichtsposition ab, lautet der Befund „Abweichung von der Erwartung der Aufsicht“ und nicht „Rechtsverstoß“. Widersprüche zwischen Gesetz, Urteil und Aufsicht bleiben sichtbar und gehen an Menschen. Erscheint eine neue Fassung oder ein passendes Urteil, ist die eigene Einordnung erneut zu prüfen.

## Datenmodell und Aktualisierung

- Quellenregister mit Herausgeber, Quellenart, Rechtsraum, Abrufverfahren, Abdeckungsbereich, Nutzungsbedingungen und letztem erfolgreichen Abruf.
- Dokumente und Fassungen mit stabiler Kennung, Fundstelle, Titel, Originaladresse, Veröffentlichungsdatum, Abrufzeit, Text, Inhaltsprüfsumme und Herkunft.
- Normabschnitte mit Paragraph, Absatz und Satz sowie fachlicher Gültigkeit. Technische Gültigkeit bildet den jeweiligen Kenntnisstand ab. Offene Enden und spätere Korrekturen bleiben abfragbar.
- Entscheidungen mit Gericht, Datum, Aktenzeichen, ECLI soweit vorhanden, Entscheidungsart, Bezug zu Normen und bekannten Folgeentscheidungen. Die Einordnung von Rechtskraft und Bedeutung erfolgt nur mit belegbarer Grundlage.
- Beziehungen zwischen Fassungen, Normen, Entscheidungen, internen Kontrollen und Prozessversionen. Unsichere Zuordnungen gehen zur Redaktion.
- Abrufdienste je Quelle prüfen regelmäßig auf Änderungen. Als Startwert ist ein täglicher Lauf vorgesehen. Frequenz und Aktualitätsziele werden je Quelle festgelegt. Prüfsummen verhindern doppelte Fassungen. Fehler werden erneut versucht und bei anhaltender Störung gemeldet. Letzter erfolgreicher Stand und Lücken bleiben sichtbar.
- Neue oder geänderte Quellen lösen einen Vergleich aus. Fachlich relevante Änderungen gehen zur Prüfung. Freigegebene Fassungen werden für Bewertungen bereitgestellt. Bereits erstellte Bewertungen behalten ihre Quellenstände.
- Zieht eine Quelle eine Entscheidung zurück, etwa wegen mangelhafter Anonymisierung, wird der Text gelöscht. Kennung, Prüfsumme und Zeitpunkt bleiben als Nachweis.
- Die Rechtsdaten liegen in einer eigenen Datei `data/legal.db`. Sie enthalten keine Daten aus Verträgen und haben eigene Laufzeiten und Sicherungen. Ziel ist später ein eigenes Schema in PostgreSQL.

## Interpretationen

- Eine Interpretation besteht aus Norm, Aussage, Belegen und Status. Jeder Beleg nennt Entscheidung, Randnummer und wörtliche Textstelle sowie die Richtung: stützt, schränkt ein oder widerspricht.
- Das System prüft jeden Beleg gegen den gespeicherten Text. Steht das Zitat dort nicht wörtlich, wird die Interpretation abgelehnt. Das begrenzt erfundene Zitate einer KI.
- Den Anfang bilden amtliche Leitsätze und die im Text genannten Paragraphen. Beides lässt sich ohne KI übernehmen.
- Status: Vorschlag, freigegeben, erneut zu prüfen, abgelöst, abgelehnt. Nur freigegebene Interpretationen stützen eine Bewertung ohne Vorbehalt.
- Ändert sich die Norm oder erscheint eine neue Entscheidung dazu, wechselt eine freigegebene Interpretation auf „erneut zu prüfen“. Sie wird nie still überschrieben.

## Bewertungsgegenstand

Bewertet werden der Vorgangskatalog mit Zuständen, Fristen, Voraussetzungen und Folgen, die Prozessschritte, die Produktregeln und die Datenbankspezifikation. Alles liegt bereits maschinenlesbar und überwiegend versioniert vor. Kundendaten sind dafür nicht nötig und werden dem Agenten nicht übergeben.

Geprüft werden bestehende und angedachte Prozesse (Vorgabe vom 25. Dezember 2026):

- **Bestehend:** Vorgänge und Schritte mit dem Zustand „umgesetzt“ in ihrer aktuellen Version.
- **Angedacht:** Vorgänge und Schritte mit dem Zustand „geplant“ sowie Entwürfe, die noch nicht im Katalog stehen. Ein Entwurf wird mit Zweck, Ablauf, Entscheidungen und verwendeten Daten als eigene Version gespeichert.

Der Befund nennt, ob er einen bestehenden oder einen angedachten Prozess betrifft. Bei einem angedachten Prozess nennt er auch Vorgaben, die vor der Umsetzung zu klären sind. Wird der Prozess umgesetzt oder geändert, ist er erneut zu prüfen.

## KI-Agent und Prüfung

Die KI soll später Urteile interpretieren und damit Prozesse prüfen (Vorgabe vom 25. Dezember 2026). Das sind zwei getrennte Schritte:

- **Urteile interpretieren:** Die KI schlägt zu einer Vorschrift Aussagen mit wörtlichen Belegen vor. Sie durchlaufen dieselbe Belegprüfung und Freigabe wie Vorschläge von Menschen. Der Vorschlag nennt Modell- und Regelversion.
- **Prozesse prüfen:** Die Prüfung stützt sich auf Vorschriften und Interpretationen. Beruht ein Befund auf einer nicht freigegebenen Interpretation, trägt er einen Vorbehalt. So wird eine falsche Deutung nicht ungeprüft zum Befund.

Neue Urteile öffnen zuerst die betroffenen Interpretationen und darüber die darauf gestützten Befunde.

Ablauf einer Prüfung:


1. Einen versionierten Prozess mit Zweck, Rollen, Eingaben, Entscheidungen, Nachweisen, Rechtsraum und Prüfzeitpunkt übernehmen. Fehlende Angaben abfragen.
2. Passende Normfassungen, Entscheidungen und Aufsichtshinweise anhand von Rechtsraum, Zeitraum und Prozessbezug suchen. Fundstellen und Textstellen gemeinsam mit dem Prozesskontext bereitstellen.
3. Je Prüfpunkt einen begründeten Vorschlag mit Zitaten, Quellenfassung und Unsicherheiten erzeugen. Mögliche Ergebnisse sind erfüllt, Abweichung, unklar und nicht anwendbar.
4. Aussagen mit den zitierten Textstellen abgleichen. Fehlende Quellen, widersprüchliche Rechtsprechung und unvollständige Prozessangaben zur fachlichen Prüfung vorlegen. Der Agent trifft keine verbindliche rechtliche Freigabe.
5. Fachprüfer können Befunde bestätigen, korrigieren oder zurückweisen. Entscheidung, Begründung, Bearbeitungszeit, Modell- und Regelversion sowie verwendete Quellen werden historisiert.
6. Bei geänderten Quellen betroffene Prozesse und frühere Bewertungen ermitteln und eine erneute Prüfung anstoßen. Keine eigenständige Änderung von Unternehmensprozessen.

Prozessdaten werden nur im erforderlichen Umfang bereitgestellt. Modell und Suchverfahren bleiben austauschbar. Ein lokaler Testbetrieb ist ohne kostenpflichtigen Modelldienst möglich.

### Betrieb der Modelle

**Vorgabe vom 25. Dezember 2026:** Perspektivisch laufen offene Modelle (Open Weight) auf lokalen oder gemieteten Rechnern. Ein externer Modelldienst war für den Betrieb nicht vorgesehen. **Geändert am 29. Dezember 2026:** Externe Modelle sollen parallel nutzbar sein, aber nicht mit Kundendaten, siehe [Plan für eigene und externe Modelle](externe-modelle-plan.md). Frontier-Modelle von Anthropic und OpenAI dienen als [Maßstab im Benchmark](../ki/ki-agent.md#benchmark-mit-frontier-modellen) (Vorgabe vom selben Tag). Umgesetzt ist sie in Teil 7, Einrichtung und Grenzen stehen unter [KI-Agent](../ki/ki-agent.md):

- **Eine Schnittstelle für beide Orte:** Der Agent spricht einen Modellserver über die verbreitete OpenAI-kompatible HTTP-Schnittstelle an. [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) und [vLLM](https://docs.vllm.ai/en/latest/features/structured_outputs/) bieten sie an und können Antworten auf ein JSON-Schema festlegen (Stand der Dokumentation: 25. Dezember 2026). llama.cpp kommt für einen einzelnen Rechner in Frage, vLLM für einen Server mit Grafikkarte. Der Wechsel ändert Adresse und Modellname, nicht die Fachlogik.
- **Schema ersetzt keine Prüfung:** Es sichert nur den Aufbau der Antwort. Zitate prüft weiterhin das System, freigeben können nur Menschen.
- **Nachvollziehbarkeit:** Jeder Vorschlag nennt Modell, genaue Fassung der Gewichte mit Komprimierung und Regelversion. Ein anderes Modell oder eine andere Komprimierung gilt als neue Fassung und durchläuft die Prüffälle erneut.
- **Modellwahl nach Messung:** Kuratierte Prüffälle vergleichen die Kandidaten auf Deutsch: Anteil wörtlich richtiger Zitate, richtige Ergebnisse, erkannte unklare Fälle, Laufzeit und Speicherbedarf. Vor dem Einsatz wird die Lizenz jedes Modells geprüft, „Open Weight“ erlaubt nicht immer jede Nutzung.
- **Daten:** Der Agent erhält Rechtstexte, Interpretationen und Prozessbeschreibungen, keine Kundendaten. Auch ein gemieteter Rechner gehört einem Dritten. Entwürfe angedachter Prozesse können vertraulich sein. Vor der Miete sind Standort, Vertrag, verschlüsselter Zugang und Löschung zu klären.
- **Eigene Prüfung:** Der KI-Agent ist selbst ein Prüfgegenstand. Vor seinem Einsatz mit einem echten Modell ist der Vorgang per Prüfauftrag an KI-Verordnung und DSGVO zu prüfen. Das steht noch aus.
- **Zeitunkritisch:** Prüfungen laufen als Auftrag im Hintergrund. Ein gemieteter Rechner kann deshalb nur bei Bedarf laufen. Ist kein Modell erreichbar, arbeitet der übrige Bereich unverändert weiter.

Der jetzige Entwicklungsrechner hat 14 GB Arbeitsspeicher und keine eigene Grafikkarte. Er eignet sich für den Bau und Probeläufe mit kleinen Modellen. Ob deren Qualität für Rechtstexte reicht, ist nicht gemessen. Automatische Tests nutzen einen nachgestellten Modellserver.

## Reporting und Oberfläche

Die Webapp soll Quellenbestand, Aktualität, offene Änderungen, Prüfaufträge und Befunde anzeigen. Berichte enthalten Zeitraum, Rechtsraum, zuständige Aufsicht, Prozessversionen, Quellenstand, offene Punkte und Freigabestatus. Verbindliche Meldeformate werden je Behörde separat spezifiziert. Eine Übermittlung erfolgt erst nach fachlicher Freigabe und gesonderter Umsetzung.

## Umsetzung und Abnahme

Jeder Teil wird ein eigener Pull Request.

| Teil | Ergebnis | Abnahme |
| --- | --- | --- |
| 1. Gesetze und EU-Rechtsakte (umgesetzt) | Quellenregister mit Verbindlichkeit, Import der ersten Normen aus Deutschland und der EU, Fassungen je Paragraph oder Artikel, Ansicht im Bereich Recht | Zweiter Import ohne Änderung erzeugt keine neue Fassung. Eine geänderte Vorschrift erzeugt genau eine. Jeder frühere Kenntnisstand ist abrufbar, künftige Fassungen sind als solche erkennbar |
| 2. Urteile (umgesetzt) | Bundesgerichte und EuGH, erkannte Vorschriften, Verknüpfung mit Normen | Entscheidung nur einmal gespeichert, Zitate wie „§ 28 Abs. 2 VVG“ oder „Art. 22 DSGVO“ richtig zugeordnet, unklare Treffer gekennzeichnet |
| 3. Aufsicht (umgesetzt) | Positionen von BaFin und EIOPA, eigene Einordnung mit Historie | Wortlaut und Einordnung sind getrennt. Entwurf, geltende und aufgehobene Position sind unterscheidbar. Jede Quellenangabe ist vollständig |
| 4. Laufende Aktualisierung (umgesetzt) | Täglicher Lauf über alle Quellen, Liste neuer und geänderter Dokumente, Anzeige von Ausfällen und Lücken | Nach einem Ausfall holt der nächste Lauf den ganzen Zeitraum nach. Eine gestörte Quelle hält die anderen nicht auf |
| 5. Interpretationen (umgesetzt) | Leitsätze, eigene Interpretationen, Belegprüfung, Freigabe, Wirkung neuer Quellen | Falsches Zitat wird abgelehnt. Neue Quelle setzt betroffene Interpretationen und Einordnungen auf erneute Prüfung |
| 6. Prüfaufträge (umgesetzt) | Versionierter Prüfgegenstand aus Katalog, Regeln und Entwürfen für bestehende und angedachte Prozesse, Befunde, Freigabe, feste Schnittstelle für den Agenten | Früherer Befund lässt sich mit seinen Quellenständen reproduzieren. Geänderte Quelle oder Interpretation öffnet betroffene Befunde. Bestehende und angedachte Prozesse sind unterscheidbar |
| 7. KI-Agent (umgesetzt ohne Einordnungen, noch kein echtes Modell gemessen) | Urteile interpretieren und damit bestehende und angedachte Prozesse prüfen. Vorschläge für Interpretationen, Einordnungen und Befunde über die Schnittstelle aus Teil 6 | Kuratierte Prüffälle, jedes Zitat belegt, unklare Fälle gehen an Menschen. Befunde auf nicht freigegebenen Interpretationen tragen einen Vorbehalt |
| 8. Ausbau (umgesetzt für Nordrhein-Westfalen, EDSA und Datenschutzkonferenz) | Oberlandesgerichte, weitere Behörden wie EDSA oder Datenschutzkonferenz | Je Quelle geprüfte Bedingungen und bekannte Lücken |
| 9. Modelltest durch Urteilsvorhersage (umgesetzt, noch ohne echtes Modell) | Modelle sagen aus Gesetzeslage und Sachverhalt den Ausgang echter Urteile voraus, siehe [unten](#modelltest-durch-urteilsvorhersage) | Tenor, Leitsätze und Gründe gelangen nachweislich nicht in die Anfrage. Der Vergleichswert ohne Modell und die Trefferquote stehen nebeneinander |

Die Teile 1 bis 6 brauchen weder KI-Dienst noch kostenpflichtige Daten. Teil 7 braucht für den Einsatz einen eigenen Modellserver. Tests laufen mit kleinen gespeicherten Beispielen und ohne Internetzugriff.

Die lokale Entwicklung kann mit SQLite, einem geplanten Abrufprozess und einer austauschbaren Suchschnittstelle beginnen. Für wachsende Datenmengen ist PostgreSQL als Zielkandidat vorgesehen. Vor dem Wechsel werden Datenmigration, Wiederholbarkeit, Intervallabfragen und Ergebnisgleichheit anhand derselben Testfälle geprüft. Eine zusätzliche Suchinfrastruktur wird erst bei gemessenem Bedarf entschieden.

## Modelltest durch Urteilsvorhersage

**Vorgabe vom 25. Dezember 2026:** Modelle für die Interpretation werden daran gemessen, wie gut sie Urteile anhand der Gesetze vorhersagen. Der Test ergänzt die 16 [Prüffälle](../ki/ki-agent.md#messung) zu erfundenem Recht, die nur Texttreue messen. Er kommt vor dem Probelauf mit einem echten Modell.

**Umgesetzt**, siehe [KI-Agent](../ki/ki-agent.md#urteilsvorhersage). Abweichungen vom Plan: Rechtsmittelurteile fehlen ganz, statt getrennt ausgewiesen zu werden. Ein Wortzähler ist zweiter Vergleichswert, weil er ohne Rechtsverständnis schon 51 % erreicht. Vorschriften zu Zinsen und Schadensumfang fehlen in der Anfrage, weil sie den Ausgang verraten.

- **Aufgabe:** Das Modell erhält die genannten Vorschriften und den Sachverhalt. Es nennt den Ausgang, die tragenden Vorschriften und eine kurze Begründung oder „nicht entscheidbar“.
- **Verdeckt** bleiben Tenor, Leitsätze, Gründe, Aktenzeichen und Titelzeile. Der Sachverhalt eines Rechtsmittelurteils nennt oft die Entscheidung der Vorinstanz. Solche Fälle werden getrennt ausgewiesen.
- **Fälle:** Echte Urteile aus dem Bestand mit eigenem Tatbestand, zunächst vor allem Landgerichte aus Nordrhein-Westfalen. Die Auswahl ist fest und versioniert. Der richtige Ausgang entsteht nach festen Regeln aus dem Tenor. Knapp 1.000 Urteile aus Nordrhein-Westfalen haben einen eigenen Tatbestand. Wenige Gerichte schreiben die Begründung in den Tenor, solche Fälle scheiden aus. Unklare Tenöre scheiden aus, eine Stichprobe wird von Hand geprüft.
- **Auswendiglernen:** Urteile nach dem Trainingsstand des Modells zählen getrennt. Nur sie belegen, dass das Modell schließt und nicht erinnert.
- **Gesetzesstand:** Deutsche Gesetze liegen nur in der heute geltenden Fassung vor. Fälle mit Zweifeln am damaligen Wortlaut scheiden aus oder sind gekennzeichnet.
- **Kennzahlen:** Trefferquote je Ausgang und insgesamt mit Unsicherheitsbereich, Anteil richtiger tragender Vorschriften, Anteil „nicht entscheidbar“, dazu der Vergleichswert „immer der häufigste Ausgang“.
- **Grenze:** Ein Modell muss den Vergleichswert klar übertreffen. Die genaue Schwelle folgt aus der ersten Messung und ist fachlich freizugeben.
- **Aussage:** Eine gute Vorhersage belegt keine richtige Begründung. Veröffentlichte Urteile sind außerdem eine Auswahl. Die Freigabe durch Menschen bleibt.

## Entscheidungen

| Nr. | Frage | Vorschlag |
| --- | --- | --- |
| E10a | Umfang zum Start | Entschieden: deutsches und europäisches Recht sowie Aufsichtspositionen mit eigener Einordnung. Vorgeschlagen ist der Anfangsbestand oben |
| E10b | Wer gibt Interpretationen, Einordnungen und Befunde frei? | Eigene Rolle `legal`. Ohne juristisch qualifizierte Person bleibt alles als „nicht juristisch geprüft“ gekennzeichnet |
| E10c | Automatischer Internetabruf | Einmal täglich im Tageslauf, abschaltbar, nur zu den eingetragenen Quellen. Es werden keine eigenen Daten gesendet, nur Suchbegriffe und Kennungen |
| E10d | Rechner und Budget für offene Modelle | Entschieden am 31. Dezember 2026: Vorerst wird nichts gemietet, Obergrenze 0 €. Neu zu entscheiden, wenn echte Kundendaten verarbeitet werden sollen. Zum Betrieb siehe [Betrieb der Modelle](#betrieb-der-modelle) |
| E10e | Kennzahlen, Behörden und Formate für den Aufsichtsbericht | Entschieden am 31. Dezember 2026: interner Quartalsbericht als Tabelle und CSV, keine Behördenformate, keine Übermittlung. Umgesetzt als [Quartalsbericht](../recht/quartalsbericht.md), siehe [Schritt 16](umsetzungsplan.md#16-aufsichtsbericht-umgesetzt) |
