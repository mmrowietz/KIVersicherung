# Fensterstruktur und Navigation

Die Webapp verwendet einen Arbeitsplatz mit Seitenleiste, Kopfzeile und wechselndem Inhaltsbereich. Die Übersicht zeigt alle Fachmodule als Kacheln. Jede Kachel und jeder Eintrag in der Seitenleiste öffnet die zugehörige Modulansicht.

## Akzeptanzkriterien

- Die Übersicht zeigt die vom Backend gelieferten Module mit Namen, Beschreibung und Kategorie.
- Suche und Kategorien schränken die Kacheln ein. Ohne Treffer erscheint ein Hinweis.
- Modulansichten zeigen Aufgaben und Links zu verbundenen Modulen.
- Direkte URLs sowie Vorwärts- und Zurücknavigation funktionieren.
- Auf kleinen Bildschirmen lässt sich die Seitenleiste über eine Schaltfläche öffnen und schließen.
- Bei einem API-Fehler erscheint ein Hinweis mit der Möglichkeit, erneut zu laden.

Die Modulansichten beschreiben den geplanten Funktionsumfang. Formulare zur Bearbeitung fachlicher Daten werden in späteren Schritten ergänzt.

Die Navigation enthält außerdem die lokale Neuantragsstrecke unter `#/applications`. Siehe [neuantragsstrecke.md](neuantragsstrecke.md).

Der Eintrag **Datenbank-Explorer** öffnet die lesende Tabellenansicht unter `#/database`.

Die Aufteilung in öffentlichen Auftritt, Kundenportal, interne Steuerung und technischen Arbeitsplatz ist in [Webapp-Bereiche](webapp-bereiche.md) beschrieben.
