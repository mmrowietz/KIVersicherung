# KI-Beratung per Chatbot auf Website und im Kundenportal

Entwurf vom 26. Dezember 2026, Schritt 33, Eintrag `AP-28` im [Projektstand](projektstand.md).

## Ziel

1. **Öffentliche Website:** Ein Chatbot beantwortet Fragen zu Produkten, Tarifen und Ablauf, ohne Anmeldung und ohne Kundendaten.
2. **Kundenportal:** Der Chatbot hilft angemeldeten Kunden bei Fragen zum eigenen Vertrag und bei der Selbstbedienung, etwa bei Anliegen, Dokumenten und Formularen.
3. **Lokales Modell:** Das Sprachmodell läuft auf eigener Hardware oder gemieteten Rechnern. Ein externer Anbieter erhält keine Kundendaten, solange Schritt 73 im [Plan für externe Modelle](externe-modelle-plan.md) nicht abgeschlossen ist. Gibt es dafür keine Entscheidung, bleibt der Betrieb lokal.
4. **Perspektive:** Spracheingabe und Sprachausgabe, lokal betrieben.

## Grenzen

- **Keine Entscheidungen:** Der Chatbot entscheidet nichts. Abschluss, Kündigung, Widerruf, Einspruch und Auszahlung laufen über die vorhandenen Regeln und Flüsse. Der Chatbot kann diese Flüsse nur anstoßen, nicht ersetzen.
- **Keine Rechtsberatung:** Der Chatbot erklärt Produkte und Abläufe. Er gibt keine rechtliche Einschätzung zu einem Einzelfall. Solche Fragen gehen an Mitarbeitende über das [Postfach](postfach.md).
- **Keine Bestandsänderung ohne Bestätigung:** Jede Aktion, die etwas ändert, zeigt dem Kunden vorher Inhalt und Folgen und verlangt eine ausdrückliche Bestätigung im normalen Portal-Formular.
- **Keine Zusagen:** Der Chatbot darf keine Leistung, Frist oder Summe zusagen, die nicht aus den gespeicherten Bedingungen folgt.

## Rechtlicher Rahmen (zu prüfen)

Die Fragen für die Prüfung stehen in [Rechtsfragen zum Chatbot](rechtsfragen-ki-chatbot.md).

- **KI-Kennzeichnung:** Kunden müssen erkennen, dass sie mit einer KI sprechen. Die Pflicht zur Transparenz nach Art. 50 KI-Verordnung ist im Prüfkatalog der [Rechtsdatenbank](rechtsdatenbank.md) genannt.
- **Beratung oder Information:** Ob eine Antwort im Chat als Beratung im Sinne der Versicherungsvertriebsrichtlinie (IDD) und von § 6 VVG gilt, ist offen. Davon hängt ab, welche Dokumentations- und Erlaubnispflichten gelten. Das gehört zu [AP-21](projektstand.md#ideen-und-vorgaben) und braucht eine rechtliche Einschätzung, bevor v1 startet.
- **Rechtsdienstleistung:** Der Chatbot darf keine fremden Rechtsangelegenheiten besorgen. Die Grenze ist rechtlich zu bestätigen.
- **Gesundheits- und Schadendaten:** Kunden schreiben im Chat möglicherweise über Verletzungen, Todesfälle oder Schäden. Solche Angaben sind besonders schützenswert (Art. 9 DSGVO). Der Chatbot erfasst sie nicht als Fachdaten, sondern verweist auf den vorgesehenen Weg.
- **Datenschutz:** Chatverläufe sind personenbezogen. Speicherdauer, Auskunft und Löschung werden wie bei Postfach und Anliegen geregelt. Eine Datenschutz-Folgenabschätzung ist vor dem Start nötig.
- **Barrierefreiheit:** Chat und später Sprache müssen den Anforderungen für Websites und digitale Dienste entsprechen.

## Architektur

- **Modul** `backend/modules/assistant/` mit klarer Trennung:
  - **Modellschnittstelle:** Der vorhandene Zugang des [KI-Agenten](ki-agent.md) (`backend/jobs/legal_model.py`) spricht lokale Modelle bereits an. Schritt 64 löst ihn aus dem Rechtsmodul und macht daraus den [gemeinsamen Modellzugang](externe-modelle-plan.md). Für den Dialog fehlen ihm laufende Ausgabe, Verlauf und gleichzeitige Anfragen. Ein späterer Wechsel auf einen anderen Betrieb ist nur eine neue Implementierung dieser Schnittstelle, wie im Projektrahmen für Übergangslösungen vorgesehen.
  - **Wissen:** Auszüge aus Produktbedingungen, Tarifen und Ablaufbeschreibungen, versioniert nach Produktversion. Für das Portal zusätzlich nur die Angaben des angemeldeten Kunden.
  - **Werkzeuge:** Nur lesend für Vertrag, Konto und Dokumente des angemeldeten Kunden. Schreibende Aktionen laufen als Vorschlag, den der Kunde selbst im Portal bestätigt.
  - **Protokoll:** Jede Frage, Antwort, verwendete Quelle, Modellversion und Regelversion wird historisiert gespeichert.
- **Website ohne Anmeldung:** Eigener Endpunkt, nur Produktwissen, keine Kundendaten, Begrenzung der Anfragen je Sitzung. Kein Speichern über die Sitzung hinaus, außer dem Protokoll ohne Personenbezug.
- **Portal mit Anmeldung:** Gleiche Modelllogik, aber Zugriff nur auf die Daten des angemeldeten Kunden. Die Berechtigung prüft das Backend, nicht das Modell.
- **Schutz vor Missbrauch:** Eingaben werden wie unsichere Daten behandelt. Anweisungen in Texten, die der Kunde hochlädt oder eingibt, ändern das Verhalten des Chatbots nicht.

## Selbstbedienung im Portal mit lokalen Modellen

Das Modell unterstützt bei:
- Anliegen formulieren und an die richtige Stelle leiten,
- Dokumente und Formulare erklären,
- Felder in Formularen vorschlagen, die der Kunde prüft und absendet,
- Fragen zu Fristen und Abläufen beantworten, mit Verweis auf die Quelle.

Es schreibt keine rechtsverbindlichen Erklärungen, die der Kunde ungeprüft abschickt. Vorgeschlagene Texte, etwa für einen Einspruch, werden als Entwurf angezeigt, bis der Kunde sie übernimmt.

## Lokaler Betrieb

- **Offen:** Hardware, Budget und Nutzerzahl sind nicht entschieden ([E12](projektstand.md#wartet-auf-dich), [E10d](compliance-entwicklungsplan.md)). Ohne diese Angaben gibt es keine Modellwahl.
- **Modellwahl:** Offene Modelle mit prüfbarer Lizenz. Für Auswahl und Betrieb sind aktuelle Herstellerangaben heranzuziehen, nicht Erinnerungswerte.
- **Messung:** Die vorhandenen Benchmarks für KI-Anwendungen werden genutzt. Jedes Modell wird gegen einen festen Fragenkatalog geprüft, bevor es in den Chat kommt. Der Katalog enthält auch Versuche, Rechtsberatung zu erzwingen, und Versuche, Bestandsänderungen einzuschleusen.
- **Kosten und Ausfall:** Fällt das lokale Modell aus, zeigt der Chat einen klaren Hinweis und verweist im Portal auf das Postfach. Einen Kontaktweg ohne Anmeldung gibt es heute nicht, er ist für die Website zu ergänzen. Er rät nicht ins Blaue.

## Akzeptanzkriterien (Entwurf)

- Der Chat kennzeichnet sich als KI-gestützt, bevor der Kunde eine Frage stellt.
- Auf der Website sind keine Kundendaten abrufbar.
- Im Portal sieht der Chatbot nur Daten des angemeldeten Kunden. Ein Test mit fremder Vertragsnummer scheitert.
- Eine Antwort nennt ihre Quelle oder sagt, dass sie keine findet.
- Eine Rechtsfrage wird nicht beantwortet, sondern an Mitarbeitende verwiesen.
- Jede Bestandsänderung braucht eine Bestätigung im Portal, der Chat allein genügt nicht.
- Jede Frage und Antwort ist historisiert. Auskunft und Löschung erfassen den Verlauf.
- Der Fragenkatalog besteht vor jedem Modellwechsel vollständig.

## Voice (Perspektive)

- Spracheingabe und Sprachausgabe nur lokal, ohne Übertragung der Aufnahme an Dritte.
- Aufnahmen werden nicht gespeichert, es sei denn, eine Entscheidung legt es fest. Dann gelten dieselben Fristen wie für Chatverläufe.
- Eigener Plan, sobald der Chat für Text steht.

## Offene Entscheidungen

1. **Rechtliche Einordnung:** Information oder Beratung im Sinne der IDD und § 6 VVG? Welche Pflichten folgen daraus? ([AP-21](projektstand.md#ideen-und-vorgaben))
2. **Hosting:** Hardware, Budget und Nutzerzahl ([E12](projektstand.md#wartet-auf-dich)), Modell- und Laufzeitwahl ([E10d](compliance-entwicklungsplan.md)).
3. **Umfang v1:** Nur Fragen beantworten, oder auch Formulare vorschlagen und Anliegen anlegen? Vorschlag: v1 nur Antworten und Weiterleitung ans Postfach. Das ist weniger als die Vorgabe „KI-Beratung“. Eine echte Beratung mit Bedarfsermittlung und Dokumentation nach § 6 VVG folgt nach der Rechtsprüfung.
4. **Speicherdauer** der Chatverläufe.
5. **Website oder Portal zuerst?** Vorschlag: Website, weil sie ohne Kundendaten auskommt.
6. **Sprache:** Nur Deutsch, oder auch Englisch? Vorschlag: zunächst Deutsch.

## Nicht im Umfang

- Einsatz eines fremden Modells mit Kundendaten.
- Automatische Entscheidungen durch den Chatbot.
- Rechtsberatung für einzelne Fälle.
- Sprachfunktion vor dem Textchat.
