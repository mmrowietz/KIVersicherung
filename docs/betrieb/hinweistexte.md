# Hinweistexte hinter dem „i“

Ein „i“ neben Seitentiteln und schwierigen Begriffen öffnet eine kurze Erklärung. Es gibt sie auf der Website, im Kundenportal, in der internen Steuerung, im technischen Arbeitsplatz und in der Verwaltung.

## Regeln

- Alle Texte stehen in `webapp/shared/info.mjs`: `PAGES` je Seite, `TERMS` je Begriff. Ausnahme ist der Text zur [Sofortbearbeitung](../recht/sofortentscheidung-einwilligung.md). Er kommt vom Server, weil seine Fassung zur Einwilligung gehört.
- Der Hinweis erklärt zusätzlich. Pflichtangaben, Fristen und Folgen stehen weiter sichtbar auf der Seite.
- Zwei bis drei kurze Sätze ohne Fachsprache. Kunden werden mit „Sie“ angesprochen.
- Jede Seite eines Menüs braucht einen Eintrag in `PAGES`. Der Hinweis erscheint dann von selbst neben dem Titel.
- `info('claim.advance')` steht direkt hinter der Überschrift oder dem Titel eines aufklappbaren Bereichs, nicht in einem `label`.

## Technik

Der Knopf nutzt das native `popover` des Browsers. Er ist per Tastatur bedienbar und schließt mit Escape oder einem Klick daneben. Browser ohne Ankerpositionierung zeigen den Text in der Bildschirmmitte.

`node --test tests/info.test.mjs` prüft, dass jede Menüseite einen Hinweis hat, jeder Schlüssel vorkommt und Texte maskiert sind.
