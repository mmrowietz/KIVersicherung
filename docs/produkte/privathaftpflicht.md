# Privathaftpflichtversicherung

## Arbeitsstand

Erster Produktentwurf für KIVersicherung. Als Ausgangspunkt dient eine private Haftpflichtversicherung für natürliche Personen. Konkrete Deckung, Ausschlüsse, Beiträge und Prüfregeln sind noch festzulegen.

## Festgelegter Personenkreis

Wir bilden Einzelpersonen, Paare und deren Kinder ab. Der Familienstand wird für dieses Produkt in den Kategorien **Single** und **Couple** erfasst. Kinder werden über ihre Anzahl berücksichtigt.

## Produktparameter

| Parameter | Vorgesehene Erfassung |
|---|---|
| Postleitzahl | Postleitzahl des maßgeblichen Wohnorts |
| Alter | Alter der versicherten Person oder Personen |
| Familienstand | Single oder Couple |
| Anzahl der Kinder | Ganze Zahl ab 0 |

Die Parameter sind für die Produktmodellierung vorgesehen. Ihre konkrete Verwendung in der Beitragsberechnung und die fachliche Zulässigkeit sind noch zu prüfen. Für Paare ist noch festzulegen, wie die beiden Altersangaben einfließen. Ebenso offen bleiben die Definition mitversicherter Kinder und der maßgebliche Wohnort bei unterschiedlichen Adressen.

## Beitragsmodell

Der Beitrag entsteht durch Addition zweier multiplikativer Stränge.

```text
Beitrag = Schadenbedarf × Produkt der Schadenbedarfsfaktoren
        + Fixkosten      × Produkt der Fixkostenfaktoren
```

Jeder Strang besitzt einen Ausgangswert und die für ihn festgelegten Faktoren. Ein Faktor von 1 verändert den Ausgangswert nicht. Die Stränge werden getrennt berechnet und anschließend addiert.

### Mathematische Funktion

Für jede Produktversion \(v\) wird eine eigene Funktion definiert. Mit \(x\) als Eingabe gilt

\[
P_v(x) = S_v \prod_{j=1}^{m} s_{v,j}(x_j)
       + K_v \prod_{j=1}^{m} k_{v,j}(x_j).
\]

\(S_v\) bezeichnet den Grundwert des Schadenbedarfs und \(K_v\) den Grundwert der Fixkosten. Die Funktionen \(s_{v,j}\) und \(k_{v,j}\) liefern die jeweiligen Faktoren. Ein nicht berücksichtigter Parameter kann den Faktor 1 erhalten. Die konkrete Zuordnung und mögliche Wechselwirkungen sind noch festzulegen.

Die Eingaben sind diskret. Postleitzahlen werden als Zeichenfolgen behandelt, Alter in ganzen Jahren, Familienstand als Kategorie Single oder Couple und Kinderzahl als nichtnegative ganze Zahl. Für Paare ist die Darstellung des Alters noch offen. Faktorwerte können je Version in Tabellen hinterlegt werden. Für unbekannte Eingaben ist eine ausdrückliche Behandlung festzulegen.

Noch festzulegen sind die Zuordnung der Parameter zu den Strängen, die Ausgangswerte, Faktorentabellen, Bezugsperiode und Rundung. Das Modell enthält bisher keine konkreten Beitragswerte.

## Produktversionen je Sparte

Jede Sparte führt eigene Produktversionen. Eine Produktversion enthält die zugehörigen Produktinhalte, das Beitragsmodell einschließlich der Faktoren und Berechnungsregeln sowie Annahme- und Ablehnungsregeln.

| Ebene | Verantwortung |
|---|---|
| Sparte | Fachliche Zuordnung, etwa Privathaftpflicht |
| Produkt | Produktidentität innerhalb der Sparte |
| Produktversion | Versionskennung, Gültigkeit, Produktinhalte, Beitragsmodell und Prüfregeln |
| Angebot | Referenziert die verwendete Produktversion |
| Police | Bewahrt den vereinbarten Vertragsstand und die zugehörige Produktversion |

Neue Produktinhalte oder ein geändertes Beitragsmodell erhalten eine neue Produktversion. Bereits verwendete Versionen bleiben nachvollziehbar. Bestehende Policen wechseln bei Veröffentlichung einer neuen Version nicht automatisch. Einen Versionswechsel im Bestand regelt der [Tarifwechsel](../vertrag/tarifwechsel.md).

## Technisches Fachmodell

`backend/modules/products/models.py` enthält `Product`, `ProductVersion`, `Coverage` und `PremiumModel`. Eine Produktversion bündelt Leistungsinhalte und Beitragsmodell. Die beiden Beitragsstränge verwenden versionierte Faktorentabellen und Decimal-Werte. Unbekannte Eingaben führen zu einem Fehler.

Das Modell ist im Speicher nutzbar. Speicherung, Rundungsregeln, konkrete Deckungen und freigegebene Faktorwerte sind noch offen. Die Tests verwenden ausschließlich fiktive Werte.

## Beispieltarif für die Antragsstrecke

Der voreingestellte Tarif `demo-2`, der umfangreichere `demo-3` und `demo-4` mit [gegliederten Leistungen](../vertrag/leistungen-bedingungen.md) in `backend/modules/products/demo_tariff.py` verwenden ausschließlich fiktive Faktoren. Die Webapp bietet die Berechnung unter **Produkte & Tarife** an. `POST /api/products/demo/premium` erwartet `postal_code` als fünfstelligen Text, `age` als ganze Zahl von 18 bis 100, `family` als Single oder Couple und `children` als ganze Zahl von 0 bis 10.

Für die Demo bestimmt die erste Postleitziffer die Faktorgruppe. Bei Paaren gilt das Alter der zuerst erfassten Person. Die Ausgabe enthält die beiden Strangwerte und den auf Cent gerundeten Jahresbeitrag. Diese Annahmen dienen der Entwicklung und sind keine freigegebenen Tarifregeln.

Jeder erfolgreiche Aufruf der Berechnungsroute speichert die Eingaben und Ergebnisse als neuen Historieneintrag. Die Antwort enthält die `calculation_id`. Die Antragsstrecke speichert ihre Berechnung direkt beim Antrag.

## Beteiligte und Objekte

| Objekt | Aufgabe im Entwurf |
|---|---|
| Versicherungsnehmer | Schließt den Vertrag ab |
| Mitversicherte Person | Wird nach den vereinbarten Bedingungen berücksichtigt |
| Produkt | Beschreibt die Privathaftpflicht als Produkt |
| Tarifversion | Hält die zum Angebot gehörenden Konditionen fest |
| Angebot | Enthält vorgeschlagene Konditionen und Gültigkeit |
| Police | Hält vereinbarte Konditionen und Vertragszeitraum fest |
| Schaden | Dokumentiert eine Meldung und deren Bearbeitung |

## Erster Abschlussprozess

1. Versicherungsnehmer und gewünschten Personenkreis erfassen.
2. Verfügbare Tarifversion auswählen.
3. Antrag mit Angaben und Beitragsberechnung einreichen.
4. Produktregeln und Vertragsgrenzen prüfen und Entscheidung speichern.
5. Bei Annahme und erforderlicher Freigabe den Vertragsstand anlegen.
6. Beitragsplan und Vertragsunterlagen vorbereiten.

## Offene Produktentscheidungen

- Welche Kinder gelten nach den Produktbedingungen als mitversichert?
- Welche Deckungssummen, Selbstbehalte und Erweiterungen sollen angeboten werden?
- Wie wirken sich Postleitzahl, Alter, Familienstand und Kinderzahl auf die Beitragsberechnung aus?
- Welche Fälle brauchen eine fachliche Prüfung?
- Für welchen Markt und Rechtsraum soll das Produkt gelten?

## Beispiel für die Ausarbeitung

Eine fiktive Einzelperson fragt ein Angebot an. Die Sachbearbeitung erfasst die Angaben und wählt eine Tarifversion. Nach Annahme und erforderlicher Freigabe werden Police und Beitragsplan vorbereitet. Fehlen Angaben, bleibt der Vorgang zur Ergänzung offen.

Die Pflichtregeln der Produktversion sind in [antragspruefung.md](../vertrag/antragspruefung.md) beschrieben. Die Demo-Regeln sind fiktiv.
