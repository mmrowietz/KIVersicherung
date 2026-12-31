# Eigene Fristen je Produkt und gesetzliche Mindestanforderungen

Vorgabe vom 25. Dezember 2026: Jede Produktversion darf eigene Regeln zu Widerruf und Kündigung festlegen. Sie muss dabei mindestens die gesetzlichen Mindestanforderungen einhalten.

## Abnahmekriterien

1. Eine Produktversion legt Widerrufsfrist, längste Widerrufsdauer, Kündigungsfristen beider Seiten, Kündigungstermin, Sonderkündigung und Verlängerung selbst fest.
2. Eine Produktversion, die Kunden schlechter stellt als das Gesetz, lässt sich nicht laden. Die Meldung nennt jede verletzte Vorschrift mit Soll und Ist.
3. Günstigere Regeln für Kunden sind zulässig und werden ausgeführt, nicht nur angezeigt.
4. Eine Sparte ohne hinterlegte Mindestanforderungen lässt kein Produkt zu.
5. Grenzwerte sind geprüft: genau das Minimum ist zulässig, ein Tag oder Monat darunter nicht.
6. Der technische Produktkatalog zeigt je Produktversion Regel, gesetzliche Grenze und Vorschrift.

## Was ein Produkt festlegt

| Regel | Ort in der Produktversion |
| --- | --- |
| Widerrufsfrist, längste Widerrufsdauer, Kündigungsfrist und Rückdatierung des Kunden, Dauer des Kündigungsrechts nach einem Schaden | `termination_terms` |
| Kündigungstermin des Kunden: jeder Tag oder nur das Ende eines Versicherungsjahres | Vorgang `customer_cancellation`, `effective_rule` |
| Fristen und Termine des Versicherers | Vorgänge `insurer_ordinary`, `insurer_after_claim`, `payment_default`, `first_premium_rescission` |
| Sonderkündigung und Vorlauf bei Beitragserhöhungen | `adjustment_rules` |
| Automatische Verlängerung | `renewal_rules` |

Abweichende Vorgänge trägt das Produkt als `overrides` im [Vorgangskatalog](../betrieb/vorgangskatalog.md) ein. Belehrung, Schreiben, Prüfung und der vorgeschlagene Kündigungstag im Portal folgen den Werten des Produkts. Beim Kündigungstermin gilt der Tarif am Tag der Kündigung, beim Widerruf der Tarif des Antrags.

Die Demotarife behalten ihre Werte. Sie halten alle Grenzen ein.

## Grenzen für die Privathaftpflicht `phv-gesetz-v3`

| Regel | Das Produkt darf | Vorschrift |
| --- | --- | --- |
| Widerrufsfrist | nicht unter 14 Tage | § 8 Abs. 1 VVG |
| Längste Widerrufsdauer bei fehlenden Unterlagen | nicht unter 12 Monate und 14 Tage | § 8 Abs. 4 VVG |
| Widerruf | keine Begründung verlangen, Erstattung nicht ausschließen | §§ 8, 9 VVG |
| Kündigung durch den Kunden | nicht ausschließen, an keine Bedingung knüpfen, spätestens zum Ende jedes Versicherungsjahres zulassen | § 11 Abs. 2 VVG |
| Kündigungsfrist des Kunden | nicht über drei Monate und nicht länger als die des Versicherers | §§ 11 Abs. 3, 18 VVG |
| Ordentliche Kündigung des Versicherers | nur zum Ende eines Versicherungsjahres, nicht unter einem Monat ab Zugang | § 11 Abs. 2 und 3 VVG |
| Kündigung des Versicherers nach einem Schaden | nicht unter einem Monat ab Zugang, nur innerhalb eines Monats nach der Entscheidung | §§ 92, 111 VVG |
| [Kündigung durch den Kunden nach einem Schaden](../kunden/kundenkuendigung.md) | nicht fehlen, wenn das Produkt Schäden reguliert, nicht unter einem Monat nach der Entscheidung, mit sofortiger Wirkung möglich | §§ 92, 111 VVG |
| Kündigung wegen Zahlungsverzugs | nur nach Mahnung, unwirksam bei Zahlung innerhalb eines Monats | § 38 VVG |
| Nicht gezahlter Erstbeitrag | nur zum Rücktritt führen, nicht zur Kündigung, ohne Anspruch auf den Beitrag | §§ 37, 39 VVG |
| Sonderkündigung nach Beitragserhöhung | nicht unter einem Monat ab Zugang der Mitteilung | § 40 Abs. 1 VVG |
| Mitteilung einer Beitragserhöhung | nicht weniger als einen Monat vorher zugehen | § 40 Abs. 1 VVG |
| Automatische Verlängerung | nicht über ein Jahr | § 11 Abs. 1 VVG |

- Kunden kürzer zu binden oder Rechte des Versicherers wegzulassen ist immer zulässig.
- Eine Frist in Tagen muss die Monatsfrist an jedem Tag des Jahres einhalten. Deshalb zählen für den Kunden höchstens 89 Tage als drei Monate und für den Versicherer mindestens 31 Tage als ein Monat.
- § 11 Abs. 3 VVG verlangt gleiche Fristen für beide. Eine kürzere Frist für Kunden ist nach § 18 VVG als günstigere Abweichung zugelassen (E15).
- Die §§ 92 und 111 VVG sind nach §§ 87 und 112 VVG nicht ausdrücklich zwingend. Sie gelten hier trotzdem als Untergrenze.

## Umsetzung

`backend/modules/products/legal_minimum.py` enthält Grenzen und Vergleich. `ProductVersion` ruft `require()` beim Anlegen auf. Ein Verstoß verhindert damit schon den Serverstart, es kann kein Vertrag dazu entstehen. Die Prüfung liest und schreibt keine Datenbank.

Der technische Produktkatalog zeigt je Version die Tabelle **Gesetzliche Mindestanforderungen**. Sie ist auch Teil des Prüfgegenstands für [Prüfaufträge](rechtsdatenbank.md#prüfaufträge). Bestehende Prüfaufträge zu Produkten gelten deshalb einmalig als veraltet.

**Wenn sich das Gesetz ändert:** Grenze mit neuer Version und neuem Stand eintragen. Tarife darunter laden dann nicht mehr und brauchen einen neuen Wert. Gilt die Änderung nur für neue Verträge, müssen die Grenzen vorher nach Vertragsschluss unterschieden werden. Die [Rechtsdatenbank](rechtsdatenbank.md) meldet geänderte Vorschriften, ändert aber keine Grenze selbst.

**Neue Sparte:** Eigene Grenzen in `LINES` eintragen. Eine Lebensversicherung braucht zum Beispiel 30 Tage Widerrufsfrist und 24 Monate (§ 152 VVG).

## Grenzen der Prüfung

- Die Werte folgen den gespeicherten Gesetzestexten in der Lesart von Claude und sind **nicht juristisch geprüft**.
- Mahnfristen und die Erstattung innerhalb von 30 Tagen gelten einheitlich für alle Produkte und sind hier nicht wählbar.
- Mehr als „jeder Tag“ oder „Ende des Versicherungsjahres“ kann ein Produkt als Kündigungstermin nicht festlegen.
