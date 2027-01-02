# Rückgriff bei Dritten und Betrugshinweise

Schritt 81. Nach einer Schadenzahlung prüft eine Regel, ob ein Dritter mithaftet. Außerdem findet sie Auffälligkeiten jetzt in allen offenen Schäden und misst, wie oft sie falsch liegt. Baut auf [Schadenzahlung](schadenzahlung.md), [Eigene Klagen](eigene-klagen.md) und [Kleine Schäden](kleine-schaeden.md) auf. Die App gibt keine Rechtsberatung und versendet nichts an Dritte.

## Abnahmekriterien

**Rückgriff**

1. Weitere Beteiligte stehen strukturiert am Schaden: Art, Name, Anschrift, Beziehung zum Kunden, Mithaftung und Beobachtungen. Kunden melden sie im Portal, Mitarbeitende erfassen und berichtigen sie. Frühere Fassungen bleiben erhalten.
2. Nach jeder Zahlung, auch nach Rentenraten, Rückzahlungen und geänderten Angaben, prüft der Tageslauf den Schaden einmal. Ergebnis, Gründe, Betrag und Regelversion bleiben gespeichert.
3. Wer mit dem Kunden in einem Haushalt lebt oder mitversichert ist, wird nie in Anspruch genommen (§ 86 Abs. 3 VVG). Das sichert auch die Datenbank. Wird die Beziehung erst später bekannt, endet ein laufender Rückgriff sofort.
4. Ohne Person fordert die Regel nur Unternehmen und Versicherer auf, und nur nach Freigabe des Ablaufs, mit festgestellter Mithaftung, geklärter Beziehung, voller Anschrift und ohne Streit. Alles andere prüft eine Person mit der Rolle `legal`.
5. Trägt der Kunde einen Teil seines Schadens selbst, bestätigt eine Person vor der Forderung, dass seine Ansprüche vorgehen (§ 86 Abs. 1 Satz 2 VVG).
6. Jede Forderung nennt Anteil, Betrag, Frist und Begründung. Der Text für den Dritten enthält die Angaben nach Art. 14 DSGVO und bleibt genau so gespeichert.
7. Antwort, Zahlung und Verzicht werden erfasst. Bestrittene und überfällige Forderungen, geänderte Zahlungen und drohende Verjährung stehen im Arbeitskorb.
8. Vor Gericht gilt der vorhandene Ablauf für eigene Forderungen mit Vorschlag, Freigabe und Einreichung. Der Kunde sieht davon nichts und erhält keine Schreiben dazu.

**Betrugshinweise**

9. Der Tageslauf sucht die drei Tatsachen in allen Schäden mit offener Entscheidung, nicht nur nach einer bestätigten Forderung.
10. Ein Hinweis nennt die Tatsache und den anderen Schaden. Es gibt keinen Wert, keine KI und keine Merkmale der Person.
11. Solange ein Hinweis ungeprüft ist, lässt sich der Schaden weder ablehnen noch kürzen oder schließen. Eine volle Zusage bleibt möglich. Ein Hinweis allein begründet nie eine Ablehnung (Art. 22 DSGVO).
12. „Trifft zu“ verlangt eine festgehaltene Anhörung des Kunden. Das sichert auch die Datenbank.
13. Jeder Hinweis hat eine Frist von 14 Tagen zur Klärung und eine Löschfrist.
14. Das Ergebnis jeder Prüfung zählt ohne Bezug zu Schaden und Person dauerhaft mit. Ab 20 Prüfungen mit mindestens 90 % harmlosen Treffern entscheidet die Geschäftsleitung, ob die Tatsache abgeschaltet wird.

## Ablauf

1. Kunden nennen Beteiligte im Portal unter **Meine Schäden**, Mitarbeitende in der Schadenakte. Nur Mitarbeitende beurteilen die Mithaftung. Eine Berichtigung ist eine neue Fassung.
2. Der Lauf `recourse-demands` im [Tageslauf](../betrieb/tageslauf.md) prüft jeden Schaden, zu dem seit der letzten Prüfung eine Zahlung, Rückzahlung oder Angabe hinzukam.
3. Kommt ein Anspruch in Betracht, entsteht ein Fall mit der Nummer `RUE-Jahr-Nummer`. Hat nach dem [Schadendialog](schadendialog.md) ein anderer den Schaden verursacht und fehlt der Beteiligte, nennt ihn der Arbeitskorb als fehlend.
4. Die Regel fordert selbst oder gibt den Fall an eine Person mit der Rolle `legal`. Diese fordert, ändert oder beendet ihn unter **Rückgriff** (`/intern#/recourse`).
5. Zahlt der Dritte nicht, schlägt eine Person eine [eigene Forderungssache](eigene-klagen.md) vor. Freigeben darf sie nur, wer den Rückgriff nicht selbst gefordert hat.

## Regel `rueckgriff-demo-v1`

| Punkt | Festlegung |
| --- | --- |
| Betrag | Alle Zahlungen und Rentenraten abzüglich Rückzahlungen, mal Anteil, auf Cent abgerundet |
| Anteil | Nach Köpfen zwischen dem Kunden und allen möglichen Mithaftenden (§ 426 BGB), bei Forderungsausfall 100 %. Eine Person kann ihn ändern. |
| Untergrenze | 50 € |
| Zahlungsfrist | 30 Tage |
| Ausschluss | Haushalt oder mitversichert (§ 86 Abs. 3 VVG), nach der Akte keine Mithaftung |
| Nur eine Person | Privatperson, ungeklärte Mithaftung oder Beziehung, fehlende Anschrift, eigener Anteil des Kunden, Einspruch oder Verfahren, mögliche Verjährung |
| Verjährung | Vorsichtig ab dem Schadentag gerechnet, drei Jahre ab Jahresende (§§ 195, 199 BGB) |

Untergrenze, Zahlungsfrist und Anteil nach Köpfen sind eigene Startwerte der Demo. Sie brauchen vor einem echten Betrieb eine fachliche und rechtliche Prüfung.

Ohne Freigabe des Ablaufs unter **Automatische Abläufe** legt die Regel nur Fälle an und fordert nichts. Nach der Freigabe prüft eine Person Stichproben ihrer Forderungen und Beendigungen.

## Auffälligkeiten

Die drei Tatsachen stehen unter [Kleine Schäden](kleine-schaeden.md#auffälligkeiten). Der Lauf `small-claims` sucht sie seit `kleinschaden-demo-v2` in jedem Schaden mit offener Entscheidung. Ausgenommen sind Kunden mit eingeschränkter Verarbeitung, gelöschte Kunden und Todesfälle.

- Ungeprüfte Hinweise stehen mit 14 Tagen Frist im [Arbeitskorb](../betrieb/arbeitskorb.md). Die Frist ist eine eigene Festlegung.
- Gelöscht wird nach 180 Tagen, bei zutreffenden Hinweisen ein Jahr nach der Prüfung. Die Zählung je Tatsache bleibt ohne Personenbezug.
- Die Geschäftsleitung schaltet eine Tatsache ab, wieder ein oder behält sie bewusst bei. Jeder Beschluss speichert Begründung und Zahlen. Die Regel ändert sich nie selbst.
- Der Kunde erfährt im Portal, dass verglichen wird, aber nicht von einem einzelnen Hinweis. Davon erfährt er in der Anhörung.

## Wo ein Mensch nötig ist

Die Herleitung steht in den Gutachten [B44 und B16](../recht/automatisierungsgutachten.md).

| Schritt | Mensch | Grund |
| --- | --- | --- |
| Beteiligte speichern, prüfen, Fall anlegen | nein | Keine Entscheidung gegen eine Person |
| Klare Forderung an Unternehmen oder Versicherer | nein | Art. 22 DSGVO schützt nur natürliche Personen, der Empfänger kann widersprechen |
| Forderung an eine Privatperson, Zweifel, Verzicht | ja, Rolle `legal` | Art. 22 DSGVO und rechtliche Bewertung der Haftung |
| Klage oder Mahnbescheid | ja, zweite Person | Gutachten B14 |
| Hinweis klären, ablehnen oder kürzen | ja | Art. 22 DSGVO |
| Tatsache abschalten | ja, Rolle `management` | § 23 VAG |

## Umsetzung

- `backend/modules/claims/recourse.py`: reine Regel und Text der Forderung. `recourse_journal.py`: Einträge und abgeleiteter Stand.
- `backend/database/recourse_store.py`: Abläufe in Transaktionen. `recourse_view.py`: Ansichten. `small_claim_store.py`: Suche, Prüfung und Messung der Hinweise.
- Migration v065: `claim_third_parties`, `recourse_checks`, `recourse_cases`, `recourse_decisions`, `recourse_answers`, `recourse_receipts`, `claim_hint_tallies`, `claim_hint_switches`, dazu `recoveries.recourse_id` und `claim_hint_reviews.hearing`. Einträge sind endgültig.
- Vorgänge `claim_party_report`, `recourse_check`, `recourse_demand`, `recourse_drop`, `recourse_answer`, `recourse_receipt`, `claim_hint_scan` und `claim_hint_switch` im [Vorgangskatalog](../betrieb/vorgangskatalog.md).
- Oberfläche: `webapp/internal-workspace/recourse.mjs`, `webapp/customer-portal/claim-parties.mjs`.

| Methode | Pfad | Inhalt |
| --- | --- | --- |
| POST | `/api/customer/claims/{id}/parties` | `kind`, `name`, `street`, `postal_code`, `city`, `relation`, `facts` |
| POST | `/api/internal/claims/{id}/parties` | wie oben, dazu `liable`, bei einer Berichtigung `party_id` |
| GET | `/api/internal/recourse` | Fälle, fehlende Beteiligte, Treffsicherheit der Tatsachen |
| GET | `/api/internal/recourse/{id}` | Ein Fall |
| POST | `/api/internal/recourse/{id}/demand` | `share`, `customer_first`, `reason`, Rolle `legal` |
| POST | `/api/internal/recourse/{id}/drop` | `reason`, Rolle `legal` |
| POST | `/api/internal/recourse/{id}/answer` | `outcome` (`accepted`, `disputed`), `content`, `received_on` |
| POST | `/api/internal/recourse/{id}/receipts` | `kind` (`payment`, `waiver`), `amount`, `reason`, Verzicht nur Rolle `legal` |
| POST | `/api/internal/recourse/hints/{tatsache}` | `active`, `reason`, Rolle `management` |
| POST | `/api/internal/claims/{id}/hints/{hinweis}/review` | `outcome`, `reason`, `hearing` (Pflicht bei `confirmed`) |
| POST | `/api/internal/recoveries` | zusätzlich `recourse_id` |

## Übergang zum Zielsystem

| Heute | Zielsystem | Auslöser | Schnittstelle | Datenübernahme | Abnahme |
| --- | --- | --- | --- | --- | --- |
| Das Schreiben wird gespeichert und von Hand versandt | Versand über den [Dokumentenversand](../betrieb/dokumentenversand.md) an Empfänger ohne Kundenkonto | Erster echter Rückgriff | `recourse_decisions.letter` liefert den Wortlaut | Keine, versandte Schreiben bleiben stehen | Der Dritte erhält genau den gespeicherten Text, der Zugang ist belegt |
| Zahlungen erfasst eine Person | Zuordnung über den [Kontoauszug](../zahlung/zahlungsverkehr.md) anhand der Nummer `RUE-…` | Anbindung eines echten Kontos | `recourse_store.receive` | Erfasste Zahlungen einmalig mit Umsätzen abgleichen | Jeder Umsatz zählt genau einmal, Überzahlungen gehen an eine Person |
| Versicherer erhalten dasselbe Schreiben wie Unternehmen | Elektronischer Austausch zwischen Versicherern | Nennenswerte Zahl solcher Fälle | `recourse_store.demand` und `answer` | Offene Fälle laufen auf dem alten Weg aus | Forderung und Antwort stimmen auf beiden Seiten überein |

## Grenzen

- Die App erkennt die Mithaftung nicht selbst. Ohne erfassten Beteiligten gibt es keinen Rückgriff, nur den Hinweis nach dem Schadendialog.
- Ausnahmen bei Vorsatz im Haushalt (§ 86 Abs. 3 VVG) nutzt sie nicht.
- Verzugszinsen entstehen erst in der Forderungssache. Ratenzahlung und Vergleich fehlen.
- Zahlungen des Dritten mindern weder die Reserve noch das Konto des Kunden.
- Der Dritte hat keinen Zugang. Seine Rechte nach Art. 15 bis 21 DSGVO bearbeitet eine Person.
- Ob der Kunde auf Verlangen von einem Hinweis erfährt, entscheidet die Rolle `legal`.
- Das Schreiben und die Verteilung nach Köpfen sind juristisch nicht geprüft.
- Die Schwelle für unbrauchbare Tatsachen ist geschätzt und hat keine Daten als Grundlage.

## Tests

`tests/test_rueckgriff.py`, `tests/test_kleine_schaeden.py`, `RecourseProcessTests` in `tests/test_vorgangspfade_allgemein.py`, `tests/recourse.test.mjs` und `tests/claims.test.mjs`.
