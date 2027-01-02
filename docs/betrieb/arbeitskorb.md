# Arbeitskorb

Schritt 48 im [Umbauplan](../plaene/automatisierungsumbau.md#48-ein-arbeitskorb-für-alle-entscheidungen). Eine Liste aller Fälle, die eine Person brauchen.

## Abnahmekriterien

1. Jede Aufgabe mit verpflichtender oder ausnahmsweiser Beteiligung erscheint im Korb oder steht mit Begründung unter den Ausnahmen. Sonst schlägt ein Test fehl.
2. Die Liste ist nach Frist sortiert, Fälle ohne Frist stehen dahinter. Jede Frist nennt ihre Grundlage und ob sie gesetzlich oder selbst gesetzt ist.
3. Ein Fall verschwindet, sobald sein Grund entfällt. Der Korb speichert dafür keine eigenen Fälle.
4. Ein Fall führt auf die vorhandene Seite mit Aufbereitung, Belegen und Begründungen. Die bisherigen Fachseiten bleiben erreichbar.
5. Es gibt keine gemeinsame Freigabe mehrerer Fälle und keine vorausgewählte Entscheidung.
6. Drei Werktage vor Fristablauf hält eine Regel eine Erinnerung an die Vertretung fest, je Fall und Frist einmal.

## Arten von Fällen

| Art | Aufgaben | Seite | Zusatzrolle |
| --- | --- | --- | --- |
| Identität klären | Unklare Kundenidentität und Altanträge klären | applications |  |
| Widerruf zuordnen | Kündigungen für Kunden erfassen | applications |  |
| Schaden prüfen und entscheiden | Schäden prüfen und zuordnen, Über Schäden entscheiden | claims |  |
| Abschlag beantworten | Über Abschläge entscheiden | claims |  |
| Schadenzahlung freigeben | Schadenzahlungen vorschlagen und freigeben | claims |  |
| Klage gegen einen Kunden | Klagen gegen Kunden aufnehmen und abwehren | claims |  |
| Einspruch oder Beschwerde | Einsprüche bearbeiten und beantworten | disputes |  |
| Frist in einem Verfahren | Verfahren vor Schlichtung, Aufsicht und Gericht führen | disputes |  |
| Eigene Forderung | Offene Forderungen gerichtlich geltend machen | recoveries |  |
| Anliegen beantworten | Nachrichten der Kunden beantworten | mailbox |  |
| Sterbemeldung prüfen | [Online-Meldungen eines Todesfalls](../kunden/todesfall.md#online-meldung) prüfen und Todesfälle erfassen | death-reports |  |
| Vertragsübertragung entscheiden | [Übertragungen](../kunden/versicherungsnehmerwechsel.md#übertragung-im-portal), die eine Regel weitergibt | transfers |  |
| Kündigung prüfen | Wegen Zahlungsverzugs kündigen oder zurücktreten, Ordentlich oder nach einem Schaden kündigen | policies |  |
| Falsche Angaben oder Gefahrerhöhung | [Über falsche Angaben und Gefahrerhöhungen entscheiden](../vertrag/anzeigepflicht.md) | disclosure-cases | Letzter Tag für die Absendung |
| Rente freigeben oder prüfen | [Renten festsetzen und prüfen](../schaden/personenschaeden-renten.md) | injuries | Prüfung spätestens nach zwölf Monaten |
| Gutachten nachfragen | [Sachverständige einsetzen](../schaden/personenschaeden-renten.md#sachverständige) | injuries | Frist aus dem Auftrag |
| Gesundheitsakte ohne Zuständige | [Gesundheitsakten führen](../schaden/personenschaeden-renten.md#gesundheitsakte) | injuries | Rolle management |
| Rückgriff bei einem Dritten prüfen | [Rückgriff bei Dritten führen](../schaden/rueckgriff.md) | recourse | Rolle legal |
| Auffälligkeit klären | Schäden prüfen und zuordnen | claims | [Ungeprüfte Auffälligkeiten](../schaden/rueckgriff.md#auffälligkeiten) |
| Über eine unbrauchbare Tatsache entscheiden | Tatsachen der Regel abschalten | recourse | Rolle management |
| Beitragsanpassung beschließen | Beiträge im Bestand anpassen | premium-adjustments | Rolle management |
| Quartalsbericht freigeben | [Quartalsbericht](../recht/quartalsbericht.md) | reports | Rolle management |
| Umsatz zuordnen | [Kontoauszüge](../zahlung/zahlungsverkehr.md) einlesen und unklare Umsätze klären, Rückzahlungen zu Schäden buchen | bank |  |
| Abweichung zwischen Bank und Buchung | Abweichungen klären | bank |  |
| Guthaben ohne Konto | Guthaben auszahlen, wenn der Kunde 14 Tage lang kein Konto nennt oder verstorben ist | policies |  |
| Möglichen Sanktionstreffer klären | [Mögliche Sanktionstreffer](../zahlung/zahlungsverkehr.md#sanktionsprüfung) klären und melden | bank | Rolle legal |
| Zustellung klären | Gescheiterten Versand klären | deliveries |  |
| Unklares Vertragsereignis | Prüfliste abarbeiten | event-reviews |  |
| Begründung freigeben | Begründungskatalog pflegen | decision-reasons | Rolle legal |
| Rechtstext freigeben | Recht auslegen und Prozesse prüfen | legal | Rolle legal |
| Experiment freigeben | Experimente freigeben und auswerten | experiments |  |
| Fremde Quelle prüfen | Marktprodukte erfassen und Quellen prüfen | market | Rolle legal |
| Abgebrochenen Löschlauf prüfen | Löschersuchen und Löschlauf | Kontenverwaltung | Rolle admin |
| Automatischen Ablauf beaufsichtigen | Automatische Abläufe beaufsichtigen | oversight |  |
| Beschluss fassen | [Wesentliche Entscheidungen beschließen](schluesselfunktionen.md) | governance | Rolle management |
| Schlüsselfunktion klären oder anzeigen | [Wechsel in Schlüsselfunktionen anzeigen](schluesselfunktionen.md), unvereinbare Rollen | governance |  |
| Vorfall bearbeiten | [IT-Vorfälle und Datenpannen bearbeiten](vorfaelle.md) | incidents |  |
| IT-Betrieb klären | [Dienstleister einstufen und überwachen](it-betrieb.md), gescheiterte Sicherung oder Probe, fälliger Notfallplan | it-operations |  |
| Datenschutz-Nachweise klären | [Nachweise beraten, Lücken schließen](../recht/datenschutz-nachweise.md) | privacy_records |  |
| Produkt prüfen oder freigeben | [Fehlende, überholte oder fällige Freigabe, Abweichung einer Kennzahl](../vertrag/produktfreigabe.md) | product-approval | Jährliche Prüfung, eigene Frist |

## Ausnahmen

Diese Aufgaben erzeugen keinen offenen Fall:

| Aufgabe | Begründung |
| --- | --- |
| Geburtsdatum berichtigen | Den Normalfall erledigt eine Regel im Portal. Was sie nicht zusagt, kommt als Anliegen ins Postfach. |
| Doppelte Kunden zusammenführen | Den Normalfall erledigt der Kunde im Portal mit einem Code. Übrige Verdachtsfälle zeigt die Kundenverwaltung. |
| Datenauskunft erstellen | Das Portal erteilt sie sofort. Texte, die eine Person durchsieht, kommen als Anliegen ins Postfach. |
| Verarbeitung einschränken | Das Portal setzt sie sofort. Fälle für eine Person kommen als Anliegen ins Postfach. |
| Löschsperre setzen und aufheben | Wird von einer Person aus eigenem Anlass gesetzt. |
| Mahnsperre setzen und aufheben | Wird von einer Person aus eigenem Anlass gesetzt. |
| Konten und Rechte verwalten | Kontenverwaltung durch die Rolle admin, getrennt vom Fachbetrieb. |
| Leistungsideen und Preise auswerten | Erprobung an erzeugten Daten, ohne wartende Kunden. |

## Fristen

| Fall | Frist | Herkunft |
| --- | --- | --- |
| Schaden, mit den Gründen der [Regel für kleine Schäden](../schaden/kleine-schaeden.md) | Ein Monat nach der Meldung, danach kann ein Abschlag verlangt werden (§ 14 Abs. 2 VVG) | Gesetz |
| Widerruf ohne Vertrag | 14 Tage nach Eingang (§ 357a BGB) | Gesetz |
| Beitragsanpassung | 40 Tage vor dem Anpassungstag (§ 40 VVG) | Gesetz |
| Kündigung vor einer Verlängerung | Bis dahin muss sie zugehen (§ 11 VVG) | Gesetz |
| Frist in einem Verfahren | Aus dem Verfahren | Gericht oder Behörde |
| Umsatz im Kontoauszug | Fünf Tage nach der Auswertung, so lange ruhen Mahnungen an mögliche Zahler | eigene |
| Möglicher Sanktionstreffer | Am selben Tag | eigene |
| Notfallplan | Ein Jahr nach dem letzten Beschluss | eigene |
| Auffälligkeit | 14 Tage nach der Entstehung | eigene |
| Einspruch, Anliegen | Regeln der [Einsprüche](../schaden/einsprueche.md) und des [Postfachs](postfach.md) | eigene |

Fälle ohne gesetzliche oder eigene Frist stehen am Ende. Der Korb erfindet keine Fristen.

## Umsetzung

- `backend/modules/worklist/register.py`: Arten, abgedeckte Aufgaben, Ausnahmen, Regel `arbeitskorb-demo-v11`.
- `backend/database/worklist_store.py`: Fälle aus den Fachbeständen, Vertretung und Erinnerung. Migration v049 mit `worklist_deputies` und `worklist_reminders`.
- `GET /api/internal/worklist`, `POST /api/internal/worklist/kinds/{art}/deputy` mit `deputy` (nur Rolle `management`).
- Ein Ablauf, der ohne Freigabe gewollt nur mitrechnet ([kleine Schäden](../schaden/kleine-schaeden.md), [Rückgriff](../schaden/rueckgriff.md)), ist kein Fall. Angehalten ist er einer.
- Tageslauf `worklist-reminders`, ein [automatischer Ablauf](aufsicht-automatik.md). Er wird angehalten und freigegeben wie die übrigen. In einem bestehenden Bestand beginnen die Erinnerungen erst, wenn die Rolle `legal` die Gutachten B33 freigegeben hat und jemand die Regel freigibt. Nur ein neu angelegter Bestand übernimmt sie beim Einrichten.
- `webapp/internal-workspace/worklist.mjs`: Liste und, über den Fachseiten, Grund und Frist des gewählten Falls.

Vorgänge: `worklist_deputy_assignment` und `worklist_reminder` im [Vorgangskatalog](vorgangskatalog.md).

## Grenzen

- Eine Erinnerung steht nur im Arbeitskorb, eine Nachricht an Mitarbeitende wird nicht verschickt.
- Schäden, Einsprüche, Anliegen und Forderungen öffnen den einzelnen Fall, die übrigen Arten die Seite ihres Bereichs.
- Der Korb liest bei jedem Aufruf alle Bestände. Zielsystem bei großem Bestand ist eine vorberechnete Liste, Auslöser eine spürbar langsame Seite. Schnittstelle bleibt `worklist_store.overview`.
