# Eigene Klagen und Mahnbescheide

Schritt 25, dritter Teil (Anforderung A14), Umfang nach E18. Zahlt ein Kunde trotz abgeschlossener Mahnung nicht, kann der Versicherer offene Beiträge und Rückforderungen gerichtlich geltend machen. Baut auf [Mahnung](../zahlung/mahnung.md), [Schadenzahlung](schadenzahlung.md) und [Verfahren](verfahren.md) auf. Die App gibt keine Rechtsberatung und übermittelt nichts an Gerichte. Sie hält fest, was Menschen entschieden und eingereicht haben.

## Abnahmekriterien

1. Geltend gemacht werden nur offene Beiträge aus einem abgeschlossenen Mahnverfahren und offene Rückforderungen aus einem Schaden. Die Beträge ermittelt das System, niemand gibt sie ein.
2. Ausgeschlossen sind Forderungen mit offenem Einspruch oder Verfahren, mit Mahnsperre oder Todesfallmeldung und solche, die schon geltend gemacht sind.
3. Ohne Freigabe durch eine Person mit der Rolle `legal` wird nichts eingereicht. Sie darf bei einer Rückforderung nicht über den Schaden entschieden haben. Das prüft auch die Datenbank. Seit [Schritt 50](../betrieb/folgearbeiten.md) darf sie den Vorschlag selbst gemacht haben (E40).
4. Bei der Einreichung prüft das System alle Voraussetzungen erneut. Der eingereichte Betrag übersteigt nie den freigegebenen. Zwischenzeitliche Zahlungen mindern ihn.
5. Die Einreichung nennt das Gericht am Wohnsitz des Kunden (§ 215 Abs. 1 VVG). Ändert sich der Wohnsitz nach dem Öffnen der Akte, ist die Angabe neu zu prüfen.
6. Nach einem Widerspruch gegen den Mahnbescheid klagt der Versicherer nur mit einem neuen Vorschlag und einer neuen Freigabe. Betreibt der Kunde das streitige Verfahren oder legt er Einspruch gegen den Vollstreckungsbescheid ein, geht es ohne Freigabe weiter.
7. Fristen, Einträge, Kosten, Reserve und Zuständigkeit folgen denselben Regeln wie andere [Verfahren](verfahren.md). Keine Frist wird berechnet.
8. Wer einen Kunden gegen Geschädigte verteidigt, klagt nicht zugleich gegen ihn, und umgekehrt.
9. Verliert der Versicherer ganz oder teilweise, verzichtet er mit der Umsetzung auf den Rest. Danach wird dieser Betrag weder gemahnt noch erneut geltend gemacht.
10. „Bezahlt“ beendet ein Verfahren nur, wenn die Forderung im Konto ausgeglichen ist.
11. Vorschläge ohne offene Forderung verfallen im Tageslauf. Jeder Schritt bleibt mit Person und Zeitpunkt erhalten.
12. Der Kunde sieht eingereichte Verfahren mit Gericht, Betrag, Stand und Ergebnis, aber weder Vorschläge noch Begründungen, Fristen, Kosten oder Reserve.
13. Solange ein Vorschlag oder Verfahren läuft, werden die Daten nicht gelöscht.

## Ablauf

1. Unter **Forderungen** stehen alle durchsetzbaren Forderungen je Kunde und Vertrag oder Schaden. Interne Konten wählen Forderungen und den Weg und begründen den Vorschlag.
2. Mahnbescheide über Beiträge schlägt auch eine [Regel](../betrieb/folgearbeiten.md) im Tageslauf vor. Eine Person mit der Rolle `legal` gibt frei oder lehnt ab. Bis zur Einreichung lässt sich ein Vorschlag zurückziehen.
3. Der Antrag oder die Klage geht außerhalb der App an das Gericht. Danach trägt jemand mit der Rolle `legal` Gericht und Tag ein. Erst damit entsteht das Verfahren mit Zuständigkeit und Kostenreserve.
4. Fristen, Einträge, Kosten, Ergebnis, Wirksamkeit und Rechtsmittel laufen wie bei jedem [Verfahren](verfahren.md).
5. Was dem Versicherer nicht zusteht, erlässt die Umsetzung. Zum Ende erhält der Kunde ein Schreiben mit Ergebnis und noch offenem Betrag.

| Zustand der Forderungssache | Bedeutung |
| --- | --- |
| `open`, `approved` | wartet auf Freigabe, wartet auf Einreichung |
| `filed`, `completed` | ein Verfahren läuft, alle Verfahren sind beendet |
| `rejected`, `withdrawn`, `lapsed` | abgelehnt, zurückgezogen, vor der Einreichung ausgeglichen |

| Ergebnis | Mahnbescheid | Klage |
| --- | --- | --- |
| `objected` Widerspruch | bleibt offen, bis geklagt oder das Verfahren beendet wird | – |
| `upheld` zugesprochen | Vollstreckungsbescheid, endet mit Rechtskraft ohne Umsetzung | endet mit Rechtskraft ohne Umsetzung |
| `acknowledged` anerkannt | – | endet mit Annahme oder Rechtskraft ohne Umsetzung |
| `partly_upheld`, `settled` Teilerfolg, Vergleich | – | Betrag nötig, der Rest wird erlassen |
| `repelled` abgewiesen | – | alles noch Offene wird erlassen |
| `satisfied` bezahlt | sofort beendet, nur bei ausgeglichenem Konto | ebenso |
| `withdrawn`, `dismissed` zurückgenommen, ohne Entscheidung beendet | sofort beendet, die Forderung bleibt offen | ebenso |

## Regeln `recovery-demo-v1`

- **Beiträge:** Das [Mahnverfahren](../zahlung/mahnung.md) ist abgeschlossen, also ist die letzte Mahnung zugestellt und jede Frist abgelaufen. Nach einem beendeten Einspruch läuft die Mindestfrist erneut. Auch frühere Versicherungsnehmer schulden ihren Teil.
- **Rückgriff:** Auch eine unbezahlte Forderung an einen Dritten läuft hier vor Gericht, siehe [Rückgriff bei Dritten](rueckgriff.md). Der Kunde sieht sie nicht. Freigeben darf nur, wer sie nicht selbst gefordert hat.
- **Rückforderungen:** Sie sind 30 Tage nach der letzten Entscheidung über den Teilschaden durchsetzbar (Demowert). Solange eine Klage gegen den Kunden zu diesem Teilschaden läuft, ruhen sie.
- **Betrag:** Vorgeschlagen wird der heute offene Betrag, eingereicht der kleinere aus offenem und freigegebenem. Ein Titel verhindert, dass dieselbe Forderung erneut geltend gemacht wird. Nach Rücknahme, Ablehnung oder Verfall geht das.
- **Gericht:** Einen Mahnbescheid erlässt das zentrale Mahngericht am Sitz des Antragstellers (§ 689 ZPO). Der Antrag nennt das Gericht für den Streitfall (§ 690 ZPO), hier das am Wohnsitz des Kunden. Eine Klage geht unmittelbar dorthin. Die App zeigt den Wohnsitz und bestimmt kein Gericht.
- **Nach dem Widerspruch:** Klagt der Versicherer, reicht die zuständige Person die Klage mit neuer Freigabe ein. Damit endet der Mahnbescheid. Verlangt der Kunde das streitige Verfahren oder legt er Einspruch gegen den Vollstreckungsbescheid ein (§§ 696, 700 ZPO), wird es als Rechtsmittel des Kunden eingetragen.
- **Zuständigkeit:** Wer den Kunden in irgendeinem laufenden Verfahren verteidigt, kann weder freigeben noch einreichen oder zuständig sein. Umgekehrt übernimmt die Verteidigung niemand, der gerade gegen ihn klagt.
- **Reserve:** 150 EUR je Mahnbescheid, 3.000 EUR je Klage und Instanz, beides Demowerte in `proceeding-demo-v3`.
- **Verzicht:** Bei Beiträgen entsteht eine Buchung `goodwill`, die seit `allocation-demo-v3` die ältesten Raten ausgleicht, siehe [Zahlungen](../zahlung/zahlungen.md). Bei Schäden mindert ein Eintrag `waiver` die Rückforderung. Hat der Kunde mehr gezahlt, als dem Versicherer zusteht, nennt das Schreiben den Betrag. Die Erstattung veranlasst ein Mensch.
- **Einschränkung der Verarbeitung:** Sie hindert die Geltendmachung nicht (Art. 18 Abs. 2 DSGVO).

## Zinsen, Gerichtsgebühr und Verjährung

Regel `ancillary-demo-v1` in `backend/modules/disputes/ancillary.py`. Die Akte zeigt die Aufstellung für heute, die Einreichung speichert sie zu ihrem Tag. Sie warnt vor einer verjährten Forderung und hält die Einreichung nicht auf, denn Verjährung wirkt nur, wenn der Kunde sich darauf beruft (§ 214 BGB).

- **Verzugszinsen:** fünf Prozentpunkte über dem Basiszinssatz (§ 288 Abs. 1 BGB), taggenau und nach jeder Zahlung neu. Bei Beiträgen beginnen sie am Tag nach dem Zugang der ersten Mahnung, vier Tage nach dem Versand. Bei Rückforderungen beginnen sie erst mit der Zustellung durch das Gericht (§ 291 BGB), deren Tag die App nicht kennt.
- **Gerichtsgebühr:** nach § 34 GKG in der Fassung ab 1. Juni 2025. Mahnbescheid 0,5 Gebühr, mindestens 38 EUR (Nr. 1100 KV GKG), Klage 3,0 Gebühren (Nr. 1210). Die Gebühr des Mahnbescheids wird angerechnet. Zinsen erhöhen den Streitwert nicht.
- **Verjährung:** drei Jahre ab dem Ende des Jahres, in dem die Forderung entstand (§§ 195, 199 BGB). Bei Rückforderungen zählt vorsichtig die erste Auszahlung. Ein Verfahren hemmt ab der Einreichung bis sechs Monate nach seinem Ende (§ 204 BGB). Ein rechtskräftiger Titel verjährt in 30 Jahren (§ 197 BGB). Ab 180 Tagen vor dem Ablauf erscheint ein Hinweis.
- **Reihenfolge:** Zahlungen gleichen Kosten, dann Zinsen, dann die Hauptforderung aus (§ 367 BGB). Das Beitragskonto kennt nur die Hauptforderung.

**Pflege:** Die Bundesbank gibt den [Basiszinssatz](https://www.bundesbank.de/de/bundesbank/organisation/agb-und-regelungen/basiszinssatz-607820) zum 1. Januar und 1. Juli bekannt. Hinterlegt ist er bis 30. Juni 2027. Danach rechnet die App mit dem letzten Wert und sagt das. Quellen der Gebühren: [§ 34 GKG](https://www.gesetze-im-internet.de/gkg_2004/__34.html), [Kostenverzeichnis](https://www.gesetze-im-internet.de/gkg_2004/anlage_1.html).

## Schnittstellen

| Route unter `/api/internal/` | Inhalt |
| --- | --- |
| `GET recoveries` | `receivables`, `running`, `finished`, `total`, `routes` |
| `POST recoveries` | `policy_id`, `customer_id`, `route` (`payment_order`, `recovery`), `reason`, `items`, optional `claim_id`, `previous_id` |
| `GET recoveries/{id}` | Akte mit Forderungen, Freigabe, Verfahren und `continuation` nach einem Widerspruch |
| `POST recoveries/{id}/approval` | ohne Angaben |
| `POST recoveries/{id}/rejection`, `/withdrawal` | `reason` |
| `POST recoveries/{id}/filing` | `body`, `residence`, `filed_on`, beim Mahnbescheid `venue`, optional `reference` |
| `POST proceedings/{id}/implementation` | `amounts` je Forderung bei Teilerfolg oder Vergleich |

Die Routen unter `proceedings/` und `proceeding-deadlines/` gelten unverändert und liefern hier die Forderungssache (`recovery`). Im Kundenbereich nennt das Beitragskonto eingereichte Verfahren unter `recoveries`, auch die zu Schäden desselben Vertrags.

## Daten und Module

Migration v043 ergänzt `recovery_statements` und `recovery_statement_items`. Migration v040 legt `recoveries`, `recovery_items`, `recovery_decisions` und `proceeding_recovery_items` an. `proceedings` erhält Forderungssache, Gericht am Wohnsitz und Wohnsitz, `claim_repayments` die Art der Buchung. Wie bei v039 baut SQLite dafür zwei Tabellen neu auf.

- `backend/modules/disputes/recoveries.py`: Regeln, Zustand und Einträge der Forderungssache
- `backend/modules/disputes/ancillary.py`, `backend/database/recovery_statement.py`: Zinsen, Gebühr und Verjährung
- `backend/modules/disputes/proceedings.py`: Ergebnisse und Trennung der Zuständigkeit
- `backend/database/receivables.py`: durchsetzbare Forderungen und offene Beträge
- `backend/database/recovery_store.py`, `recovery_result.py`, `recovery_view.py`: Ablauf, Umsetzung und Ansichten
- `backend/modules/documents/recoveries.py`: Schreiben an den Kunden
- `webapp/internal-workspace/recoveries.mjs`: Seite **Forderungen**

Vorgänge `recovery_*` und `claim_reclaim_waiver` im [Vorgangskatalog](../betrieb/vorgangskatalog.md). Der Tageslauf `disputes` lässt ausgeglichene Vorschläge verfallen. Tests: `tests/test_eigene_klagen.py`, Pfade in `tests/test_vorgangspfade.py` und `tests/test_vorgangspfade_allgemein.py`, Anzeige in `tests/recoveries.test.mjs`.

## Architekturentscheidungen

- Die Forderungssache ist ein eigener Gegenstand vor dem Verfahren. So gibt es ohne Freigabe kein Verfahren, und Fristen und Kosten bleiben an einer Stelle.
- Nichts übermittelt Daten an ein Gericht. **Zielsystem:** elektronischer Antrag über das Mahnverfahren der Länder und das besondere elektronische Postfach. **Auslöser:** echter Betrieb mit regelmäßigen Anträgen. **Schnittstelle:** `recovery_store.file_recovery`. **Datenmigration:** keine. **Abnahme:** jede Freigabe führt zu höchstens einem Antrag, eine Störung bleibt sichtbar.

## Grenzen

- Texte, Fristen und Regeln sind nicht juristisch geprüft, die Beträge der Reserve Demowerte.
- Der eingereichte Betrag bleibt die reine Forderung. Zinsen und Kosten sind nur berechnet, nicht gebucht. Mahn-, Anwalts- und Auslagenkosten fehlen. Die Verjährung bestätigt eine Person bei der Einreichung.
- Verhandlungen, Anerkenntnis und andere Gründe, die die Verjährung hinausschieben (etwa §§ 203, 212 BGB), kennt die Berechnung nicht. Sie nennt deshalb eher ein zu frühes Datum. Bei einem Teilerfolg zeigt sie die Titelfrist für die ganze Forderung.
- Vollstreckung, Ratenzahlung, Inkasso, Insolvenz und Erben fehlen. Nach einem Todesfall ist keine neue Geltendmachung möglich.
- Zu viel ausgezahlte Guthaben im Beitragskonto sind ausgeschlossen, weil es dafür keinen Verzicht gibt.
- Einen Auslandswohnsitz und eine Gerichtsstandsvereinbarung erkennt die App nicht.
- Eine neue Schadenentscheidung während einer Klage ändert die Rückforderung, nicht aber die eingereichte Forderung. Das prüft die zuständige Person.
- Gründe für Vorschlag und Ablehnung fehlen in der Datenauskunft. Ob das zulässig ist, ist rechtlich zu prüfen.
