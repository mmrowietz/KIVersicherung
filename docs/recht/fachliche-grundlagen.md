# Fachliche Grundlagen

## Fachmodell als Entwurf

| Objekt | Bedeutung | Beziehungen |
|---|---|---|
| Kunde | Person oder Organisation im Kundenbestand | Hat Angebote und Policen |
| Produkt | Versicherbares Produkt | Enthält Tarifversionen |
| Tarifversion | Zeitlich gültige Konditionen eines Produkts | Grundlage für Angebot und Police |
| Angebot | Vorgeschlagene Konditionen | Gehört zu einer Tarifversion. Der Kunde steht erst mit dem Antrag fest, siehe [Angebote](../vertrag/angebote.md) |
| Police | Dokumentierter Versicherungsvertrag | Gehört zu einem Kunden, verweist optional auf ein Angebot |
| Schaden | Gemeldetes Ereignis, siehe [Schadenmeldung](../schaden/schadenmeldung.md) | Gehört zu einem Kunden, ist einer Police zugeordnet und enthält Teilschäden |
| Schadenreserve | Voraussichtlich noch zu zahlender Betrag, siehe [Schadenreserven](../schaden/schadenreserven.md) | Gehört zu einem Teilschaden |
| Schadenzahlung | Freigegebene Auszahlung an Kunden oder Geschädigte, siehe [Schadenzahlung](../schaden/schadenzahlung.md) | Beruht auf der Entscheidung über einen Teilschaden |
| Teilschaden | Einzelne Folge des Ereignisses mit Schadenart, Höhe und Geschädigten | Gehört zu einem Schaden |

Die Begriffe und Beziehungen sind Vorschläge zur fachlichen Abstimmung. Vertragskonditionen sollen als versionierte Stände erhalten bleiben.

Produkte werden je Sparte versioniert. Produktinhalte und Beitragsmodelle gehören zur jeweiligen Produktversion. Angebote und Policen referenzieren den verwendeten Stand.

## Rollen als Entwurf

| Rolle | Verantwortung |
|---|---|
| Sachbearbeitung | Angaben erfassen und Vorgänge bearbeiten |
| Fachprüfung | Prüfbedarf beurteilen und Entscheidungen dokumentieren |
| Bestandsverwaltung | Vertragsstände pflegen |
| Abrechnung | Beitragspläne und Abrechnungen bearbeiten |

## Status als Entwurf

| Objekt | Zustände | Beispielübergang |
|---|---|---|
| Angebot | Offen, angenommen, abgelaufen | Offen → angenommen |
| Police | In Vorbereitung, aktiv, beendet | In Vorbereitung → aktiv |
| Schaden | Gemeldet, in Prüfung, entschieden, abgeschlossen | Gemeldet → in Prüfung |

## Prozessvorlage

Für jeden Prozess Auslöser, Eingaben, Rollen, Voraussetzungen, Schritte, Entscheidungen, Ausnahmen, Ergebnisse und Testfälle festhalten. Fachliche Regeln erhalten eine eindeutige Referenz und eine verantwortliche Rolle.

## Offene Entscheidungen

- Welche Produkte und Kundentypen gehören zum ersten Abschlussprozess?
- Welche Prüfungen und Freigaben sind für diesen Umfang erforderlich?
- Welche Übergänge dürfen automatisch erfolgen und welche benötigen eine Entscheidung?

Die Vorschläge sind noch fachlich zu bestätigen.

Der erste Produktentwurf behandelt die [Privathaftpflichtversicherung](../produkte/privathaftpflicht.md).
