# Rechtsfragen zur KI-Beratung im Chatbot

Stand 26. Dezember 2026. Fragenliste für die rechtliche Prüfung des Entwurfs [KI-Beratung per Chatbot](ki-beratung-chatbot.md) (AP-28). Die Fragen sind offen, die Antworten gehören in die Spalte „Antwort“ und dann in die Entscheidungen des Entwurfs. Bis dahin gilt der Entwurf als nicht freigegeben.

Die Spalte „Speist“ zeigt, welche Entscheidung die Antwort vorbereitet. Gesetzesbezüge sind Ausgangspunkte für die Prüfung, keine Ergebnisse.

## A. Einordnung der Tätigkeit

| Nr | Frage | Bezug | Warum wichtig | Speist |
| --- | --- | --- | --- | --- |
| A1 | Ist eine Antwort des Chatbots zu Tarifen und Eignung „Information“ oder „Beratung“ im Sinne der Versicherungsvertriebsrichtlinie (IDD)? | IDD, § 6 VVG | Entscheidet, ob Beratungs- und Dokumentationspflichten gelten | Umfang v1 |
| A2 | Welche Beratungsdokumentation ist nötig, wenn der Chat Empfehlungen ausspricht? Reicht die Speicherung des Verlaufs? | § 6 VVG für Versicherer. § 61 VVG gilt für Vermittler und dürfte hier nicht greifen | Ohne Dokumentation kein zulässiger Beratungsweg | Protokoll |
| A3 | Braucht der Betrieb eine Erlaubnis oder Registrierung, wenn er als Versicherer über eigene Produkte informiert, oder greift das nicht? | GewO § 34d, IDD | Ob eine Erlaubnis nötig ist, bestimmt den Start | Umfang v1 |
| A4 | Wo liegt die Grenze zur Rechtsberatung, wenn der Chat Fristen, Widerrufsrechte oder Einspruchsrechte erklärt? | RDG §§ 2, 3 | Erklären vs. besorgen; Verweis an Mitarbeitende | Grenzen Chat |
| A5 | Bindet eine falsche Auskunft des Chats den Versicherer, etwa über eine Frist, eine Leistung oder einen Preis? Wirkt ein Haftungsausschluss im Chat? | § 311 Abs. 2 BGB, Rechtsscheinhaftung, AGB-Recht (§§ 305 ff. BGB) | Bestimmt, wie streng die Quellenpflicht sein muss | Akzeptanzkriterien |
| A6 | Ist die Antwort des Chats eine Willenserklärung, oder bloß eine Auskunft ohne Bindung? | BGB Allgemeiner Teil | Bestimmt, ob Zusagen überhaupt möglich sind | Grenzen Chat |

## B. Informationspflichten und Form

| Nr | Frage | Bezug | Warum wichtig | Speist |
| --- | --- | --- | --- | --- |
| B1 | Gilt der Chatverlauf als dauerhafter Datenträger, wenn Kunden vorvertragliche Informationen darin erhalten? | § 7 VVG, VVG-InfoV, § 126b BGB | Vorvertragliche Information muss in Textform vorliegen | Website-Umfang |
| B2 | Darf der Chat Produktinformationen wiedergeben, die vom Produktinformationsblatt oder den Bedingungen abweichen? | § 7 VVG, IDD-Informationspflichten | Abweichungen wären Pflichtverletzungen | Quellen des Wissens |
| B3 | Müssen Antworten zu Tarifen mit einer festen Produktversion übereinstimmen, und wer prüft das? | Produktversionierung, Vorgangskatalog | Wissen muss versioniert und datiert sein | Architektur Wissen |
| B4 | Ist die KI-Kennzeichnung im Chat ausreichend, oder braucht es einen Hinweis bei jeder Antwort? | Art. 50 KI-Verordnung | Ob die Pflicht einmalig oder laufend gilt | Akzeptanzkriterien |

## C. KI-Verordnung

| Nr | Frage | Bezug | Warum wichtig | Speist |
| --- | --- | --- | --- | --- |
| C1 | Fällt der Chatbot unter die Hochrisiko-Kategorien, etwa wegen Preisbildung oder Risikobewertung? | Art. 6, Anhang III KI-Verordnung | Bei Hochrisiko gelten weitere Pflichten für Anbieter und Betreiber | Umfang v1 |
| C2 | Welche Pflichten gelten als Betreiber eines KI-Systems, und welche Schulung (KI-Kompetenz) ist für Mitarbeitende nötig? | Art. 4, Art. 26 KI-Verordnung | Betrieb und Personal müssen das erfüllen | Betrieb |
| C3 | Gilt für die lokale Nutzung eines offenen Modells eine Ausnahme für freie Modelle, und welche Dokumentation ist trotzdem nötig? | Art. 2 und Art. 53 KI-Verordnung | Bestimmt die Pflichten bei der Modellwahl | Modellwahl |
| C4 | Wie wirkt die gestaffelte Geltung der Pflichten (Art. 113) auf den Starttermin? | Art. 113 KI-Verordnung | Der Starttermin hängt davon ab | Zeitplan |
| C5 | Welche Anforderungen gelten für Sprachfunktionen (Perspektive), etwa Erkennung von Stimmen? | Art. 5 und Art. 50 KI-Verordnung, Art. 9 DSGVO | Stimmen können als biometrische Daten gelten | Voice (später) |

## D. Datenschutz

| Nr | Frage | Bezug | Warum wichtig | Speist |
| --- | --- | --- | --- | --- |
| D1 | Auf welcher Rechtsgrundlage dürfen Chatinhalte verarbeitet werden: Vertrag, berechtigtes Interesse oder Einwilligung? | Art. 6 DSGVO | Bestimmt Widerspruchs- und Löschrechte | Rechtsgrundlage |
| D2 | Wie gehen Gesundheits- und Schadenangaben im Chat zu? Muss der Chat sie ablehnen oder umleiten? | Art. 9 DSGVO | Besondere Kategorien brauchen eigene Erlaubnis | Grenzen Chat |
| D3 | Ist eine Datenschutz-Folgenabschätzung nötig, und welche Risiken sind zu bewerten? | Art. 35 DSGVO | Vor dem Start verpflichtend, wenn Risiko hoch | Zeitplan |
| D4 | Wie lange darf der Chatverlauf gespeichert werden, und gilt das Löschkonzept auch für Protokolle und Logs? | Art. 5 Abs. 1 lit. e, Art. 17 DSGVO | Speicherdauer ist eine offene Entscheidung | Speicherdauer |
| D5 | Ist der lokale Betrieb auf gemieteten Rechnern eine Auftragsverarbeitung? Welche Verträge sind nötig? | Art. 28 DSGVO | Gilt schon bei Vermietung der Hardware | Hosting |
| D6 | Dürfen Chatdaten zum Verbessern eines Modells genutzt werden? Vorschlag: nein, rechtlich zu bestätigen. | Zweckbindung, Art. 5 Abs. 1 lit. b DSGVO | Modelltraining ist ein eigener Zweck | Betrieb |
| D7 | Greift § 25 TDDDG, wenn die Website eine Chat-Sitzung im Gerät speichert? | § 25 TDDDG | Einwilligung nötig für nicht notwendige Speicherung | Website |
| D8 | Sind Verlaufsdaten bei Auskunft und Löschung dem Kunden herauszugeben, auch wenn sie Antworten des Modells enthalten? | Art. 15, Art. 17 DSGVO | Modellantworten sind personenbezogen, wenn sie den Kunden betreffen | Auskunft |

## E. Aufsicht, IT und Auslagerung

| Nr | Frage | Bezug | Warum wichtig | Speist |
| --- | --- | --- | --- | --- |
| E1 | Gelten die Anforderungen an Auslagerung und IT-Risiken für gemietete Rechner oder lokale Modelle? | DORA (Art. 28 ff.), BaFin-Vorgaben zur IT, MaGo | Auslagerung braucht Risikoprüfung und Kontrolle | Hosting |
| E2 | Wie sind Ausfälle des lokalen Modells zu behandeln? Muss ein menschlicher Weg immer erreichbar sein? | Verfügbarkeit, Aufsicht | Fehlende Erreichbarkeit kann Kundenrechte gefährden | Betrieb |
| E3 | Welche Aufsichtsposition der BaFin zu KI in der Versicherung ist zu beachten? | [Aufsicht in der Rechtsdatenbank](../recht/rechtsdatenbank.md#aufsicht) | Verwaltungspraxis bindet | Richtlinien |

## F. Barrierefreiheit und Verbraucherschutz

| Nr | Frage | Bezug | Warum wichtig | Speist |
| --- | --- | --- | --- | --- |
| F1 | Welche Anforderungen des Barrierefreiheitsstärkungsgesetzes gelten für den Chat auf der Website und im Portal? | BFSG | Muss vor dem Start erfüllt sein | Akzeptanzkriterien |
| F2 | Ist ein Chat, der Kunden zu bestimmten Handlungen drängt, unzulässig, etwa zu einer Kündigung oder zum Verzicht auf einen Einspruch? | UWG, Verbraucherrecht, Abschnitt „Grundsatz“ im Entwurf für Kundenelemente | Darf Rechte nicht erschweren | Grenzen Chat |
| F3 | Wie sind Hinweise auf Einspruch, Schlichtung und Gericht im Chat zu geben, wenn der Kunde danach fragt? | Projektrahmen der [Einsprüche](../schaden/einsprueche.md) (Hinweis in jedem belastenden Schreiben), Prüfung der Rechtsbehelfsbelehrung | Hinweis darf nicht unterbleiben | Grenzen Chat |

## G. Offene Ergänzungen

| Nr | Frage | Bezug | Warum wichtig | Speist |
| --- | --- | --- | --- | --- |
| G1 | Wer übernimmt die Verantwortung für die Antworten des Modells, wenn es ein offenes Modell ist, das wir selbst betreiben? | Haftungsrecht, Produkthaftung | Bestimmt Vertragsgestaltung und Versicherung | Betrieb |
| G2 | Sind Trainingsdaten des offenen Modells lizenzrechtlich nutzbar, und welche Pflichten folgen aus der Lizenz? | Urheberrecht, Modell-Lizenz | Bestimmt die Modellwahl | Modellwahl |
| G3 | Welche Angaben sind der Aufsicht vor dem Start zu melden? | Aufsichtspflichten | Meldung kann Vorlauf brauchen | Zeitplan |

## Entscheidungen, die von der Prüfung abhängen

- Umfang v1 (A1, A3, C1)
- Speicherdauer der Chatverläufe (D4)
- Rechtsgrundlage (D1)
- Hosting und Auftragsverarbeitung (D5, E1)
- Start der Website oder des Portals zuerst (B1, D7)
- Akzeptanzkriterien (B4, F1)
